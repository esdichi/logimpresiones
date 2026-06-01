import schedule
import time
import pandas as pd
import pymysql
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import os

db_servidor = "localhost"
db_usuario = "root"
db_password = "root"
db_nombre = "sgi"


def consulta_a_excel(consulta, nombre_fichero):
    try:
        connection = pymysql.connect(
            host=db_servidor,
            user=db_usuario,
            password=db_password,
            database=db_nombre,
            charset="utf8"
        )
        
        cursor = connection.cursor()
        cursor.execute(consulta)
        result = cursor.fetchall()
        
        if not result:
            print(f"La consulta no devolvió datos para: {nombre_fichero}")
            return False

        # Obtener nombres de columnas y crear el DataFrame de Pandas
        columns = [i[0] for i in cursor.description]
        df = pd.DataFrame(result, columns=columns)
        
        # Exportar a Excel sin el índice
        df.to_excel(nombre_fichero, index=False)
        print(f"Exportado correctamente a {nombre_fichero}")
        return True

    except Exception as e:
        print(f"Error al exportar a Excel ({nombre_fichero}): {e}")
        return False
    
    finally:
        if 'cursor' in locals(): cursor.close()
        if 'connection' in locals(): connection.close()


def enviar_excel_por_correo(nombre_fichero, destinatarios):
    """
    Envía un archivo Excel existente por correo electrónico.
    Recibe exactamente 2 parámetros: la ruta del fichero y la lista de correos.
    """
    if not destinatarios:
        print(f"No hay destinatarios configurados. No se puede enviar el archivo {nombre_fichero}")
        return False

    if not os.path.exists(nombre_fichero):
        print(f"El archivo {nombre_fichero} no existe. Abortando envío.")
        return False

    try:
        sender_email = "facturacion@pronorsl.es"
        sender_password = "F.064259131414ar"

        # Estructura del mensaje
        msg = MIMEMultipart()
        msg['From'] = sender_email
        msg['Subject'] = f"Informe Automático: {os.path.basename(nombre_fichero)}"
        
        cuerpo = "Adjunto encontrará el informe exportado automáticamente por el sistema."
        msg.attach(MIMEText(cuerpo, 'plain'))

        # Adjuntar el archivo Excel en binario
        with open(nombre_fichero, "rb") as attachment:
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(attachment.read())
            encoders.encode_base64(part)
            part.add_header('Content-Disposition', f"attachment; filename={os.path.basename(nombre_fichero)}")
            msg.attach(part)

        # Conexión al servidor SMTP de Office 365
        server = smtplib.SMTP('smtp.office365.com', 587)
        server.starttls()
        server.login(sender_email, sender_password)

        # Enviar de forma individual a cada destinatario de la lista
        for recipient in destinatarios:
            msg['To'] = recipient
            server.sendmail(sender_email, recipient, msg.as_string())

        server.quit()
        print(f"Correo enviado correctamente a: {', '.join(destinatarios)}")
        return True

    except Exception as e:
        print(f"Error al enviar el correo con {nombre_fichero}: {e}")
        return False



def informe_inventado():
    print("Generando informe inventado...")
    consulta = "SELECT * FROM impresiones_log"
    nombre_fichero = "informe_inventado.xlsx"
    
    if consulta_a_excel(consulta, nombre_fichero):
        destinatarios = ["hola@gmail.com"]
        
        enviar_excel_por_correo(nombre_fichero, destinatarios)



if __name__ == "__main__":
    print("Iniciando el proceso de planificación de informes...")
    
    schedule.every().day.at("23:00").do(informe_inventado)
    
    
    while True:
        schedule.run_pending()
        time.sleep(1)
    
    