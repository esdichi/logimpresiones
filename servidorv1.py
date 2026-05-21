import os
import time
import shutil
import pymysql
import pypdf
import subprocess
import time
import datetime
import win32print
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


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
            
            # 3. Guardar metadatos en MySQL
            self.guardar_en_mysql(metadatos)
            
            # 4. Enviar a la impresora correspondiente
            self.enviar_a_impresora(ruta_archivo, metadatos['impresora'])
            
            # 5. Mover a histórico y limpiar origen
            self.archivar_y_borrar(ruta_archivo, nombre_fichero)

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
        """Inserta los registros en la tabla correspondiente."""
        try:
            conexion = pymysql.connect(**DB_CONFIG)
            with conexion.cursor() as cursor:
                sql = """
                    INSERT INTO impresiones_log 
                    (fecha, impresora, ip, hostname, usuario, titulo, paginas) 
                    VALUES (NOW(), %s, %s, %s, %s, %s, %s)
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
            conexion.commit()
            conexion.close()
            print("[v] Metadatos guardados con éxito en la base de datos MySQL.")
        except Exception as e:
            print(f"[-] Error de conexión o inserción en MySQL: {e}")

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
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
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