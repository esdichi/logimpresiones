import os
import time
import shutil
import pymysql
import pypdf
import subprocess
import time
import win32print
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from datetime import datetime, timedelta


# ==========================================
# CONFIGURACIÓN (Ajusta estos valores)
# ==========================================
DIRECTORIO_SERVIDOR = "D:\Compartir\imprimir"     # Carpeta que recibe los PDFs del primer script
DIRECTORIO_HISTORICO = r"D:\Compartir\backup"   # Carpeta local final donde se archivarán
POLLING_INTERVAL = 0.5                      # Tiempo de espera para estabilización de archivo

# Configuración de la Base de Datos MySQL
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': 'root',
    'database': 'sgi',
    'charset': 'utf8mb4'
}

# Mapeo de impresoras según el nombre del fichero (Key: subcadena, Value: Nombre exacto en el sistema)
# Si no coincide con ninguna, irá a la impresora por defecto.
MAPEO_IMPRESORAS = {
    "dcp115c": "Nueva Impresora PDF",
}

class ServerPDFHandler(FileSystemEventHandler):
    def on_created(self, event):
        if not event.is_directory and event.src_path.lower().endswith('.pdf'):
            ruta_archivo = event.src_path
            nombre_fichero = os.path.basename(ruta_archivo)
            print(f"\n[+] Servidor detectó nuevo PDF: {nombre_fichero}")
            
            # 1. Asegurar que el archivo se ha transferido por completo
            if not self.esperar_escritura_completa(ruta_archivo):
                return

            # 2. Leer los metadatos inyectados previamente
            metadatos = self.extraer_metadatos(ruta_archivo)
            
            # 3. Guardar metadatos en MySQL (Inserta inicialmente como 'pendiente')
            codigo_generado = self.guardar_en_mysql(metadatos)
            
            # ---------------------------------------------------------
            # NUEVO: COMPROBACIÓN DE RESTRICCIONES Y LÍMITES
            # ---------------------------------------------------------
            bloqueado, motivo = self.comprobar_restricciones(
                impresora=metadatos.get('impresora'),
                ip=metadatos.get('ip'),
                hostname=metadatos.get('hostname'),
                usuario=metadatos.get('usuario'),
                paginas_actuales=int(metadatos.get('paginas', 1))
            )
            
            if bloqueado:
                print(f"\n[!] TRÁFICO BLOQUEADO: {motivo}")
                
                # Actualizamos el estado del registro a 'bloqueado' en la base de datos
                # Como guardar_en_mysql hace un INSERT, podemos usar una pequeña query local 
                # o simplemente cambiar el estado y volver a llamar/actualizar. 
                # Para no complicarlo, ejecutamos la actualización del registro que acabamos de crear:
                try:
                    con_act = pymysql.connect(**DB_CONFIG)
                    with con_act.cursor() as cursor_act:
                        cursor_act.execute("UPDATE impresiones_log SET estado = 'bloqueado' WHERE codigo = %s", (codigo_generado,))
                    con_act.commit()
                    con_act.close()
                except Exception as e:
                    print(f"[-] Error actualizando estado a bloqueado: {e}")
                
                # Eliminamos o movemos el PDF para que no se quede procesando en bucle
                self.archivar_y_borrar(ruta_archivo, nombre_fichero)
                return  # Frenamos la ejecución aquí, NO SE IMPRIME
                
            # Si pasa el filtro, actualizamos el estado a 'impreso'
            try:
                con_act = pymysql.connect(**DB_CONFIG)
                with con_act.cursor() as cursor_act:
                    cursor_act.execute("UPDATE impresiones_log SET estado = 'impreso' WHERE codigo = %s", (codigo_generado,))
                con_act.commit()
                con_act.close()
            except Exception as e:
                print(f"[-] Error actualizando estado a impreso: {e}")
            # ---------------------------------------------------------
            
            # 4. Enviar a la impresora correspondiente
            self.enviar_a_impresora(ruta_archivo, metadatos['impresora'])
            
            # 5. Mover a histórico y limpiar origen
            self.archivar_y_borrar(ruta_archivo, nombre_fichero)
        

    def comprobar_restricciones(self, impresora, ip, hostname, usuario, paginas_actuales):
        """
        Comprueba si el intento de impresión actual supera los límites establecidos
        en la tabla de restricciones, comparándolo con el histórico de impresiones_log.
        Restricción semanal calculada desde el lunes actual a las 00:00:00.
        """
        conexion = None
        cursor = None
        ahora = datetime.now()
        
        try:
            # Creamos la conexión local usando tus credenciales globales
            conexion = pymysql.connect(**DB_CONFIG)
            cursor = conexion.cursor(pymysql.cursors.DictCursor)
            
            # 1. Obtener todas las restricciones que aplican a este contexto
            query_restricciones = """
                SELECT tipo_restriccion, tipo_elemento, elemento, cantidad 
                FROM impresiones_restricciones
                WHERE impresora = %s 
                AND (
                    (tipo_elemento = 'ip' AND elemento = %s) OR
                    (tipo_elemento = 'hostname' AND elemento = %s) OR
                    (tipo_elemento = 'usuario' AND elemento = %s)
                )
            """
            
            cursor.execute(query_restricciones, (impresora, ip, hostname, usuario))
            restricciones = cursor.fetchall()
            
            if not restricciones:
                cursor.close()
                conexion.close()
                return False, None
                
            # 2. Evaluar cada restricción encontrada
            for res in restricciones:
                tipo_res = res['tipo_restriccion']   
                tipo_ele = res['tipo_elemento']      
                cantidad_maxima = res['cantidad']    
                
                if tipo_ele == 'ip':
                    valor_elemento = ip
                elif tipo_ele == 'hostname':
                    valor_elemento = hostname
                else:
                    valor_elemento = usuario

                # --- CÁLCULO DE FECHAS DE INICIO DE PERÍODO ---
                if tipo_res == 'diaria':
                    fecha_inicio = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
                    
                elif tipo_res == 'semanal':
                    lunes_actual = ahora - timedelta(days=ahora.weekday())
                    fecha_inicio = lunes_actual.replace(hour=0, minute=0, second=0, microsecond=0)
                    
                elif tipo_res == 'mensual':
                    fecha_inicio = ahora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
                    
                elif tipo_res == 'anual':
                    fecha_inicio = ahora.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
                else:
                    continue

                # 3. Contar páginas impresas desde la 'fecha_inicio' calculada
                query_log = f"""
                    SELECT SUM(paginas) as total_impreso 
                    FROM impresiones_log 
                    WHERE impresora = %s 
                    AND {tipo_ele} = %s 
                    AND fecha >= %s 
                    AND estado = 'impreso'
                """
                
                cursor.execute(query_log, (impresora, valor_elemento, fecha_inicio))
                resultado_log = cursor.fetchone()
                
                paginas_impresas = resultado_log['total_impreso'] if resultado_log['total_impreso'] else 0
                
                # 4. Verificar si supera el límite
                if (paginas_impresas + paginas_actuales) > cantidad_maxima:
                    cursor.close()
                    conexion.close()
                    motivo = (f"Restricción {tipo_res} superada para {tipo_ele} '{valor_elemento}' "
                              f"en {impresora}. Límite: {cantidad_maxima}, "
                              f"Lleva: {paginas_impresas}, Intenta imprimir: {paginas_actuales}")
                    return True, motivo 
                    
            cursor.close()
            conexion.close()
            return False, None 
            
        except Exception as e:
            print(f"[-] Error en la comprobación de límites: {e}")
            if cursor:
                cursor.close()
            if conexion:
                conexion.close()
            return False, None

    def esperar_escritura_completa(self, ruta):
        intentos = 0
        tamano_anterior = -1
        while intentos < 15:
            try:
                tamano_actual = os.path.getsize(ruta)
                if tamano_actual > 0 and tamano_actual == tamano_anterior:
                    return True
                tamano_anterior = tamano_actual
            except OSError:
                pass
            time.sleep(POLLING_INTERVAL)
            intentos += 1
        print(f"[-] Error: El archivo {ruta} no se copió completamente a tiempo.")
        return False

    def extraer_metadatos(self, ruta_pdf):
        """Extrae los metadatos y mapea la impresora usando solo la ruta del PDF."""
        metadatos_limpios = {
            'ip': None, 
            'hostname': None, 
            'usuario': None, 
            'titulo': None,
            'impresora': None
        }
        try:
            # 1. Leer los metadatos del PDF
            reader = pypdf.PdfReader(ruta_pdf)
            
            if reader.pages:
                metadatos_limpios['paginas'] = len(reader.pages)
                
            meta = reader.metadata
            if meta:
                metadatos_limpios['ip'] = meta.get('/IP_Equipo')
                metadatos_limpios['hostname'] = meta.get('/Hostname_Equipo')
                metadatos_limpios['usuario'] = meta.get('/Usuario_Equipo')
                
                if meta.title:
                    metadatos_limpios['titulo'] = meta.title
                else:
                    metadatos_limpios['titulo'] = meta.get('/Title') or meta.get('title') or meta.get('/title')
             
            
            # 2. Sacar el nombre del fichero de la ruta y buscar la impresora
            nombre_fichero = os.path.basename(ruta_pdf).lower()
            impresora_encontrada = None
            
            for clave, impresora in MAPEO_IMPRESORAS.items():
                if clave in nombre_fichero:
                    impresora_encontrada = impresora
                    break
            
            if not impresora_encontrada:
                impresora_encontrada = win32print.GetDefaultPrinter()
                
            metadatos_limpios['impresora'] = impresora_encontrada

        except Exception as e:
            print(f"[-] Error leyendo metadatos del PDF: {e}")
            
        return metadatos_limpios

    def guardar_en_mysql(self, meta):
        """Inserta los registros en la tabla correspondiente y devuelve el código generado."""
        codigo_generado = None
        conexion = None
        try:
            conexion = pymysql.connect(**DB_CONFIG)
            with conexion.cursor() as cursor:
                sql = """
                    INSERT INTO impresiones_log 
                    (fecha, impresora, ip, hostname, usuario, titulo, paginas, estado) 
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s, "pendiente")
                """
                valores = (
                    meta['impresora'],
                    meta['ip'], 
                    meta['hostname'], 
                    meta['usuario'],
                    meta['titulo'],
                    meta['paginas']
                )
                cursor.execute(sql, valores)
                
                codigo_generado = cursor.lastrowid
                print(f"[v] Registro insertado en MySQL con ID: {codigo_generado}")
                
            conexion.commit()
            print(f"[v] Metadatos guardados con éxito. Código generado: {codigo_generado}")
            
        except Exception as e:
            print(f"[-] Error de conexión o inserción en MySQL: {e}")
            if conexion:
                conexion.rollback() # Revierte cambios si algo falla
                
        finally:
            if conexion:
                conexion.close()
                
        return codigo_generado

    def enviar_a_impresora(self, ruta_pdf, impresora_destino):
        """Envía el PDF de forma real y directa usando el binario PDFtoPrinter."""
        print(f"[*] Lanzando impresión directa a: {impresora_destino}")
        try:
            # Comando directo: PDFtoPrinter.exe "ruta_al_archivo.pdf" "Nombre de la Impresora"
            comando = ["PDFtoPrinter.exe", ruta_pdf, impresora_destino]
            
            # Se ejecuta de forma totalmente oculta, sin levantar ventanas negras
            subprocess.run(comando, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            print("[v] PDF enviado al driver de la impresora correctamente.")
            
            # Espera de 1.5 segundos para que el archivo se libere antes del archivado/borrado
            time.sleep(1.5)
            
        except Exception as e:
            print(f"[-] Falló la impresión por comando: {e}")

    def archivar_y_borrar(self, ruta_origen, nombre_fichero):
        nombre_base, extension = os.path.splitext(nombre_fichero)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nuevo_nombre = f"{nombre_base}_{timestamp}{extension}"
        ruta_destino = os.path.join(DIRECTORIO_HISTORICO, nuevo_nombre)

        try:
            # Asegurar que el directorio destino existe
            if not os.path.exists(DIRECTORIO_HISTORICO):
                os.makedirs(DIRECTORIO_HISTORICO)
            
            # Copiar el archivo al histórico
            shutil.copy2(ruta_origen, ruta_destino)
            print(f"[*] Archivo copiado al histórico local: {ruta_destino}")
            
            # Eliminar del directorio de entrada (limpieza del recurso SMB)
            if os.path.exists(ruta_origen):
                os.remove(ruta_origen)
                print("[v] Archivo original eliminado de la carpeta de entrada.")
        except Exception as e:
            print(f"[-] Error en el proceso de archivado/borrado: {e}")

if __name__ == "__main__":
    if not os.path.exists(DIRECTORIO_SERVIDOR):
        os.makedirs(DIRECTORIO_SERVIDOR)

    event_handler = ServerPDFHandler()
    observer = Observer()
    observer.schedule(event_handler, path=DIRECTORIO_SERVIDOR, recursive=False)
    
    print(f"--- Servidor listo. Monitorizando entrada: '{DIRECTORIO_SERVIDOR}' ---")
    observer.start()

    try:
        while observer.is_alive():
            observer.join(1)
    except KeyboardInterrupt:
        print("\n[-] Apagando el servicio del servidor...")
        observer.stop()
    
    observer.join()