import os
import socket
import datetime
import getpass
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
import pypdf
import smbclient
import time
import tkinter as tk
from tkinter import simpledialog

# ==========================================
# CONFIGURACIÓN (Ajusta estos valores)
# ==========================================
DIRECTORIO_A_MONITORIZAR = "C:\\Users\\esdic\\Desktop\\PDF" 
SMB_SERVIDOR = "localhost"         
SMB_USUARIO = "Invitado"
SMB_PASSWORD = ""
SMB_RECURSO = "Compartir"    

class PDFHandler(FileSystemEventHandler):
    def on_created(self, event):
        if not event.is_directory and event.src_path.lower().endswith('.pdf'):
            ruta_original = event.src_path
            print(f"\n[+] Nuevo PDF detectado: {ruta_original}")
            
            # Esperar a que el archivo termine de escribirse en disco
            intentos = 0
            tamano_anterior = -1
            while intentos < 10:
                try:
                    tamano_actual = os.path.getsize(ruta_original)
                    if tamano_actual > 0 and tamano_actual == tamano_anterior:
                        break
                    tamano_anterior = tamano_actual
                except OSError:
                    pass
                time.sleep(0.5)
                max_intentos = 10
                intentos += 1
            
            if os.path.getsize(ruta_original) == 0:
                print(f"[-] Cancelado: El archivo {ruta_original} sigue vacío.")
                return

            # 1. Recopilar datos (incluyendo el nuevo PIN)
            datos_sistema = self.obtener_datos_sistema(ruta_original)
            
            # 2. Inyectar metadatos
            ruta_modificado = self.inyectar_metadatos(ruta_original, datos_sistema)
            
            if ruta_modificado:
                # 3. Subir el archivo modificado a SMB
                subida_exitosa = self.subir_a_smb(ruta_modificado)
                
                # 4. SI Y SOLO SI se subió con éxito, borramos los locales
                if subida_exitosa:
                    print("[*] Iniciando limpieza de archivos locales...")
                    try:
                        # Borrar el PDF original/modificado (en tu código original compartían la misma ruta)
                        if os.path.exists(ruta_original):
                            os.remove(ruta_original)
                            
                        print("[v] Limpieza completada. Directorio local limpio.")
                    except Exception as e:
                        print(f"[-] Error al intentar borrar los archivos locales: {e}")

    def pedir_pin_interfaz(self):
        """Crea una ventana emergente oculta para pedir el PIN de forma segura."""
        root = tk.Tk()
        root.withdraw() 
        root.attributes("-topmost", True)
        
        # Lanza el input box
        pin = simpledialog.askstring(
            "Introducir PIN", 
            f"Introduce el PIN para la impresión", 
            parent=root
        )
        
        root.destroy() 
        
        return pin if pin is not None else ""

    def obtener_datos_sistema(self, ruta_archivo):
        hostname = socket.gethostname()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip_local = s.getsockname()[0]
            s.close()
        except Exception:
            ip_local = socket.gethostbyname(hostname)

        fecha_hora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        usuario = getpass.getuser()
        
        nombre_archivo = os.path.basename(ruta_archivo).lower()
        
        if "pined" in nombre_archivo:
            pin_final = "SINPIN"
            print("[*] Palabra 'pined' detectada en el nombre. PIN establecido automáticamente como 'SINPIN'.")
        else:
            print("[*] Abriendo ventana para solicitar PIN...")
            pin_final = self.pedir_pin_interfaz()
            print(f"[v] PIN capturado con éxito.")

        return {
            '/IP_Equipo': ip_local,
            '/Hostname_Equipo': hostname,
            '/Fecha_Hora': fecha_hora,
            '/Usuario_Equipo': usuario,
            '/PIN': pin_final 
        }

    def inyectar_metadatos(self, ruta_pdf, metadatos):
        # Generamos un nombre temporal para evitar conflictos de lectura/escritura simultánea
        ruta_temporal = ruta_pdf + ".tmp"
        try:
            reader = pypdf.PdfReader(ruta_pdf)
            writer = pypdf.PdfWriter()

            for page in reader.pages:
                writer.add_page(page)

            metadatos_existentes = reader.metadata or {}
            nuevos_metadatos = {**metadatos_existentes, **metadatos}
            writer.add_metadata(nuevos_metadatos)

            # Escribimos primero en el archivo temporal
            with open(ruta_temporal, "wb") as f:
                writer.write(f)
            
            # Reemplazamos el original de manera segura
            if os.path.exists(ruta_pdf):
                os.remove(ruta_pdf)
            os.rename(ruta_temporal, ruta_pdf)
                
            return ruta_pdf
        except Exception as e:
            print(f"[-] Error al escribir metadatos en el PDF: {e}")
            if os.path.exists(ruta_temporal):
                os.remove(ruta_temporal)
            return None

    def subir_a_smb(self, ruta_local_archivo):
        """Transfiere el archivo con un timestamp en el nombre y devuelve True si fue exitoso."""
        nombre_original = os.path.basename(ruta_local_archivo)
        
        # Asegurarnos de separar la extensión para colocar bien el timestamp
        nombre_base, ext = os.path.splitext(nombre_original)
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_limpio = f"{nombre_base}_{timestamp}{ext}"
        
        ruta_destino_smb = f"\\\\{SMB_SERVIDOR}\\{SMB_RECURSO}\\{nombre_limpio}"
        
        try:
            print(f"[*] Conectando a SMB e iniciando transferencia de: {nombre_limpio}...")
            smbclient.register_session(SMB_SERVIDOR, username=SMB_USUARIO, password=SMB_PASSWORD)
            
            with open(ruta_local_archivo, "rb") as f_local:
                with smbclient.open_file(ruta_destino_smb, mode="wb") as f_remoto:
                    f_remoto.write(f_local.read())
                    
            print(f"[v] Archivo subido con éxito a: {ruta_destino_smb}")
            return True
        except Exception as e:
            print(f"[-] Error durante la transferencia SMB: {e}")
            return False

if __name__ == "__main__":
    if not os.path.exists(DIRECTORIO_A_MONITORIZAR):
        os.makedirs(DIRECTORIO_A_MONITORIZAR)

    event_handler = PDFHandler()
    observer = Observer()
    observer.schedule(event_handler, path=DIRECTORIO_A_MONITORIZAR, recursive=False)
    
    print(f"--- Monitorizando la carpeta '{DIRECTORIO_A_MONITORIZAR}' (Auto-borrado activo) ---")
    observer.start()

    try:
        while observer.is_alive():
            observer.join(1)
    except KeyboardInterrupt:
        print("\n[-] Deteniendo el monitor de directorios...")
        observer.stop()
    
    observer.join()