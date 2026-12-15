import os
import io
import shutil
import zipfile
import tempfile
import threading
import datetime
import configparser
from decimal import Decimal
import mysql.connector
from config import DB_CONFIG

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_INI_PATH = os.path.join(BASE_DIR, "config.ini")
DEFAULT_CREDENTIALS_PATH = os.path.join(BASE_DIR, "credentials_gdrive.json")
TOKEN_GDRIVE_PATH = os.path.join(BASE_DIR, "token_gdrive.json")
BACKUP_LOG_PATH = os.path.join(BASE_DIR, "backup_log.txt")

SCOPES = ["https://www.googleapis.com/auth/drive.file"]

DIAS_SEMANA = [
    "Lunes",
    "Martes",
    "Miercoles",
    "Jueves",
    "Viernes",
    "Sabado",
    "Domingo",
]

_BACKUP_LOCK = threading.Lock()


def obtener_nombre_dia(fecha=None):
    fecha = fecha or datetime.datetime.now()
    return DIAS_SEMANA[fecha.weekday()]


def obtener_nombre_archivo_backup(fecha=None):
    return f"{obtener_nombre_dia(fecha)}.zip"


def registrar_log_backup(mensaje):
    ahora = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S")
    try:
        with open(BACKUP_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{ahora}] {mensaje}\n")
    except Exception:
        pass


def leer_ultimos_logs(max_lineas=25):
    if not os.path.exists(BACKUP_LOG_PATH):
        return []
    try:
        with open(BACKUP_LOG_PATH, "r", encoding="utf-8") as f:
            lineas = f.readlines()
        return [l.strip() for l in lineas[-max_lineas:] if l.strip()]
    except Exception:
        return []


# =============================================================================
# CONFIGURACIÓN EN config.ini ([BACKUP])
# =============================================================================
def cargar_config_backup():
    cfg = configparser.ConfigParser()
    if os.path.exists(CONFIG_INI_PATH):
        try:
            cfg.read(CONFIG_INI_PATH, encoding="utf-8")
        except Exception:
            pass

    sec = cfg["BACKUP"] if "BACKUP" in cfg else {}
    return {
        "activo": sec.get("activo", "0") == "1",
        "modo": sec.get("modo", "gdrive"),  # gdrive | local | ambos
        "carpeta_local": sec.get("carpeta_local", ""),
        "carpeta_drive": sec.get("carpeta_drive", "FlowTrack_Backups") or "FlowTrack_Backups",
        "al_iniciar": sec.get("al_iniciar", "1") == "1",
        "usar_hora_programada": sec.get("usar_hora_programada", "0") == "1",
        "hora_programada": sec.get("hora_programada", "18:00") or "18:00",
        "ultimo_backup_fecha": sec.get("ultimo_backup_fecha", ""),
        "ultimo_backup_detalle": sec.get("ultimo_backup_detalle", "Sin backups registrados"),
        "cuenta_drive": sec.get("cuenta_drive", ""),
        "credentials_path": sec.get("credentials_path", DEFAULT_CREDENTIALS_PATH) or DEFAULT_CREDENTIALS_PATH,
    }


def guardar_config_backup(datos):
    cfg = configparser.ConfigParser()
    if os.path.exists(CONFIG_INI_PATH):
        try:
            cfg.read(CONFIG_INI_PATH, encoding="utf-8")
        except Exception:
            pass

    if not cfg.has_section("BACKUP"):
        cfg.add_section("BACKUP")

    actual = cargar_config_backup()
    actual.update(datos)

    cfg.set("BACKUP", "activo", "1" if actual["activo"] else "0")
    cfg.set("BACKUP", "modo", str(actual["modo"]))
    cfg.set("BACKUP", "carpeta_local", str(actual["carpeta_local"]))
    cfg.set("BACKUP", "carpeta_drive", str(actual["carpeta_drive"]))
    cfg.set("BACKUP", "al_iniciar", "1" if actual["al_iniciar"] else "0")
    cfg.set("BACKUP", "usar_hora_programada", "1" if actual["usar_hora_programada"] else "0")
    cfg.set("BACKUP", "hora_programada", str(actual["hora_programada"]))
    cfg.set("BACKUP", "ultimo_backup_fecha", str(actual["ultimo_backup_fecha"]))
    cfg.set("BACKUP", "ultimo_backup_detalle", str(actual["ultimo_backup_detalle"]))
    cfg.set("BACKUP", "cuenta_drive", str(actual["cuenta_drive"]))
    cfg.set("BACKUP", "credentials_path", str(actual["credentials_path"]))

    with open(CONFIG_INI_PATH, "w", encoding="utf-8") as f:
        cfg.write(f)


# =============================================================================
# MOTOR DE DUMP MYSQL EN PYTHON PURO (SIN DEPENDER DE mysqldump.exe)
# =============================================================================
def _escapar_valor_sql(val):
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float, Decimal)):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return "0x" + bytes(val).hex()
    if isinstance(val, datetime.datetime):
        return f"'{val.strftime('%Y-%m-%d %H:%M:%S')}'"
    if isinstance(val, datetime.date):
        return f"'{val.strftime('%Y-%m-%d')}'"
    if isinstance(val, datetime.timedelta):
        total_secs = int(val.total_seconds())
        signo = "-" if total_secs < 0 else ""
        total_secs = abs(total_secs)
        h, rem = divmod(total_secs, 3600)
        m, s = divmod(rem, 60)
        return f"'{signo}{h:02d}:{m:02d}:{s:02d}'"

    s = str(val)
    s = (
        s.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace("\0", "\\0")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\x1a", "\\Z")
    )
    return f"'{s}'"


def generar_backup_zip(ruta_destino_zip=None, fecha=None, callback_progreso=None):
    """
    Genera un respaldo completo (.sql comprimido en .zip) de la base de datos configurada en DB_CONFIG.
    Usa una conexión propia para ser seguro desde hilos en segundo plano.
    """
    fecha = fecha or datetime.datetime.now()
    dia_nombre = obtener_nombre_dia(fecha)
    nombre_zip = f"{dia_nombre}.zip"
    nombre_sql = f"{dia_nombre}.sql"

    if not ruta_destino_zip:
        ruta_destino_zip = os.path.join(tempfile.gettempdir(), f"flowtrack_backup_{nombre_zip}")

    tmp_sql_path = os.path.join(tempfile.gettempdir(), f"flowtrack_dump_{os.getpid()}_{threading.get_ident()}.sql")
    conn = None
    try:
        if callback_progreso:
            callback_progreso("Conectando a la base de datos...")

        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        db_name = DB_CONFIG.get("database", "trazabilidad")

        cursor.execute("SHOW FULL TABLES")
        objetos = cursor.fetchall()
        tablas = [r[0] for r in objetos if len(r) > 1 and str(r[1]).upper() == "BASE TABLE"]
        vistas = [r[0] for r in objetos if len(r) > 1 and str(r[1]).upper() == "VIEW"]

        with open(tmp_sql_path, "w", encoding="utf-8", newline="\n") as sql_file:
            sql_file.write(f"-- FlowTrack Backup Automático ({dia_nombre})\n")
            sql_file.write(f"-- Base de datos: {db_name}\n")
            sql_file.write(f"-- Fecha de generación: {fecha.strftime('%d-%m-%Y %H:%M:%S')}\n\n")
            sql_file.write("SET NAMES utf8mb4;\n")
            sql_file.write("SET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n")
            sql_file.write("SET FOREIGN_KEY_CHECKS=0;\n\n")

            total_tablas = len(tablas)
            for idx, tabla in enumerate(tablas, start=1):
                if callback_progreso:
                    callback_progreso(f"Respaldando tabla {idx}/{total_tablas}: {tabla}...")

                sql_file.write(f"-- -----------------------------------------------------\n")
                sql_file.write(f"-- Estructura y datos de tabla `{tabla}`\n")
                sql_file.write(f"-- -----------------------------------------------------\n")
                sql_file.write(f"DROP TABLE IF EXISTS `{tabla}`;\n")

                cursor.execute(f"SHOW CREATE TABLE `{tabla}`")
                create_row = cursor.fetchone()
                if create_row and len(create_row) >= 2:
                    sql_file.write(f"{create_row[1]};\n\n")

                cursor.execute(f"SELECT * FROM `{tabla}`")
                columnas = [desc[0] for desc in cursor.description]
                cols_sql = ", ".join(f"`{c}`" for c in columnas)

                while True:
                    lote = cursor.fetchmany(400)
                    if not lote:
                        break
                    valores_lote = []
                    for fila in lote:
                        vals_str = ", ".join(_escapar_valor_sql(v) for v in fila)
                        valores_lote.append(f"({vals_str})")
                    sql_file.write(f"INSERT INTO `{tabla}` ({cols_sql}) VALUES\n")
                    sql_file.write(",\n".join(valores_lote))
                    sql_file.write(";\n")
                sql_file.write("\n")

            for vista in vistas:
                sql_file.write(f"DROP VIEW IF EXISTS `{vista}`;\n")
                cursor.execute(f"SHOW CREATE VIEW `{vista}`")
                create_view = cursor.fetchone()
                if create_view and len(create_view) >= 2:
                    sql_file.write(f"{create_view[1]};\n\n")

            sql_file.write("SET FOREIGN_KEY_CHECKS=1;\n")

        cursor.close()

        if callback_progreso:
            callback_progreso(f"Comprimiendo respaldo en {nombre_zip}...")

        tmp_zip_path = ruta_destino_zip + ".tmp"
        with zipfile.ZipFile(tmp_zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            zf.write(tmp_sql_path, arcname=nombre_sql)

        os.replace(tmp_zip_path, ruta_destino_zip)
        return ruta_destino_zip, len(tablas), os.path.getsize(ruta_destino_zip)
    finally:
        if conn and conn.is_connected():
            conn.close()
        if os.path.exists(tmp_sql_path):
            try:
                os.remove(tmp_sql_path)
            except Exception:
                pass


# =============================================================================
# INTEGRACIÓN GOOGLE DRIVE (OAUTH 2.0)
# =============================================================================
def _importar_librerias_google():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        return Request, Credentials, InstalledAppFlow, build, MediaFileUpload
    except ImportError as e:
        raise RuntimeError(
            "Faltan librerías de Google Drive en Python.\n"
            "Ejecute: pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib"
        ) from e


def librerias_google_disponibles():
    try:
        _importar_librerias_google()
        return True
    except RuntimeError:
        return False


def obtener_credenciales_gdrive():
    """Devuelve credenciales OAuth válidas si el usuario ya inició sesión (refrescando si expiraron)."""
    Request, Credentials, _, _, _ = _importar_librerias_google()
    if not os.path.exists(TOKEN_GDRIVE_PATH):
        return None

    creds = Credentials.from_authorized_user_file(TOKEN_GDRIVE_PATH, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(TOKEN_GDRIVE_PATH, "w", encoding="utf-8") as token_file:
            token_file.write(creds.to_json())

    if creds and creds.valid:
        return creds
    return None


def tiene_sesion_gdrive():
    return os.path.exists(TOKEN_GDRIVE_PATH)


def conectar_google_drive(credentials_path=None):
    """Abre el navegador para el login oficial de Google Drive y guarda el token local."""
    _, _, InstalledAppFlow, build, _ = _importar_librerias_google()
    cfg = cargar_config_backup()
    cred_file = credentials_path or cfg.get("credentials_path") or DEFAULT_CREDENTIALS_PATH

    if not os.path.exists(cred_file):
        raise FileNotFoundError(
            f"No se encontró el archivo de credenciales de Google Cloud:\n{cred_file}\n\n"
            "Cargue primero el archivo credentials_gdrive.json descargado desde Google Cloud Console."
        )

    flow = InstalledAppFlow.from_client_secrets_file(cred_file, SCOPES)
    creds = flow.run_local_server(
        port=0,
        prompt="select_account",
        access_type="offline",
        success_message="¡Conexión con FlowTrack exitosa! Ya puede cerrar esta pestaña y volver al sistema.",
    )

    with open(TOKEN_GDRIVE_PATH, "w", encoding="utf-8") as token_file:
        token_file.write(creds.to_json())

    service = build("drive", "v3", credentials=creds)
    about = service.about().get(fields="user(emailAddress,displayName)").execute()
    user_info = about.get("user", {})
    email = user_info.get("emailAddress", "Cuenta conectada")
    nombre = user_info.get("displayName", "")

    guardar_config_backup({"cuenta_drive": email, "credentials_path": cred_file})
    registrar_log_backup(f"Google Drive conectado: {email}")
    return email, nombre


def desconectar_google_drive():
    if os.path.exists(TOKEN_GDRIVE_PATH):
        try:
            os.remove(TOKEN_GDRIVE_PATH)
        except Exception:
            pass
    guardar_config_backup({"cuenta_drive": ""})
    registrar_log_backup("Sesión de Google Drive desconectada.")


def _obtener_o_crear_carpeta_drive(service, nombre_carpeta):
    nombre_limpio = (nombre_carpeta or "FlowTrack_Backups").strip().replace("'", "\\'")
    q = (
        f"name = '{nombre_limpio}' and "
        f"mimeType = 'application/vnd.google-apps.folder' and "
        f"trashed = false"
    )
    res = service.files().list(q=q, spaces="drive", fields="files(id, name)", pageSize=5).execute()
    archivos = res.get("files", [])
    if archivos:
        return archivos[0]["id"]

    metadata = {
        "name": nombre_carpeta.strip() or "FlowTrack_Backups",
        "mimeType": "application/vnd.google-apps.folder",
    }
    carpeta = service.files().create(body=metadata, fields="id").execute()
    return carpeta["id"]


def subir_backup_a_drive(ruta_zip, nombre_archivo_drive, nombre_carpeta="FlowTrack_Backups", callback_progreso=None):
    """Sube o sobrescribe el archivo <Dia>.zip dentro de la carpeta configurada en Google Drive."""
    _, _, _, build, MediaFileUpload = _importar_librerias_google()
    creds = obtener_credenciales_gdrive()
    if not creds:
        raise RuntimeError("No hay una sesión activa de Google Drive. Presione 'Conectar con Google Drive' primero.")

    service = build("drive", "v3", credentials=creds)
    if callback_progreso:
        callback_progreso(f"Buscando carpeta '{nombre_carpeta}' en Google Drive...")

    folder_id = _obtener_o_crear_carpeta_drive(service, nombre_carpeta)

    nombre_esc = nombre_archivo_drive.replace("'", "\\'")
    q = f"name = '{nombre_esc}' and '{folder_id}' in parents and trashed = false"
    res = service.files().list(q=q, spaces="drive", fields="files(id, name)", pageSize=5).execute()
    existentes = res.get("files", [])

    media = MediaFileUpload(ruta_zip, mimetype="application/zip", resumable=True)

    if callback_progreso:
        accion = "Actualizando" if existentes else "Subiendo"
        callback_progreso(f"{accion} {nombre_archivo_drive} en Google Drive...")

    if existentes:
        file_id = existentes[0]["id"]
        service.files().update(fileId=file_id, media_body=media).execute()
        return "actualizado"

    metadata = {"name": nombre_archivo_drive, "parents": [folder_id]}
    service.files().create(body=metadata, media_body=media, fields="id").execute()
    return "subido"


# =============================================================================
# ORQUESTACIÓN DE BACKUP (MANUAL Y AUTOMÁTICO DIARIO)
# =============================================================================
def copiar_backup_a_carpeta_local(ruta_zip, carpeta_local, nombre_archivo):
    if not carpeta_local:
        raise RuntimeError("No se configuró una carpeta local de destino.")
    os.makedirs(carpeta_local, exist_ok=True)
    destino = os.path.join(carpeta_local, nombre_archivo)
    destino_tmp = destino + ".tmp"
    shutil.copy2(ruta_zip, destino_tmp)
    os.replace(destino_tmp, destino)
    return destino


def debe_ejecutar_backup_automatico(por_inicio=False):
    """Evalúa si corresponde lanzar el backup diario en este momento."""
    cfg = cargar_config_backup()
    if not cfg["activo"]:
        return False

    hoy_str = datetime.date.today().strftime("%Y-%m-%d")
    if cfg["ultimo_backup_fecha"] == hoy_str:
        return False

    modo = cfg["modo"]
    if modo == "gdrive" and not tiene_sesion_gdrive():
        return False
    if modo == "local" and not cfg["carpeta_local"]:
        return False
    if modo == "ambos" and (not tiene_sesion_gdrive() and not cfg["carpeta_local"]):
        return False

    if por_inicio:
        return cfg["al_iniciar"]

    if not cfg["usar_hora_programada"]:
        return False

    try:
        ahora_hm = datetime.datetime.now().strftime("%H:%M")
        return ahora_hm >= cfg["hora_programada"]
    except Exception:
        return False


def ejecutar_backup_completo(origen="Manual", callback_progreso=None):
    """
    Genera el backup diario (<Dia>.zip) y lo guarda en Google Drive y/o Carpeta Local según config.ini.
    Devuelve (ok: bool, mensaje: str).
    """
    if not _BACKUP_LOCK.acquire(blocking=False):
        return False, "Ya hay un backup en curso."

    ruta_tmp_zip = None
    try:
        cfg = cargar_config_backup()
        modo = cfg["modo"]
        ahora = datetime.datetime.now()
        nombre_archivo = obtener_nombre_archivo_backup(ahora)

        if modo == "local" and not cfg["carpeta_local"]:
            return False, "Configure una carpeta local de destino antes de ejecutar el backup."
        if modo == "gdrive" and not tiene_sesion_gdrive():
            return False, "Conecte su cuenta de Google Drive antes de ejecutar el backup."
        if modo == "ambos" and (not cfg["carpeta_local"] or not tiene_sesion_gdrive()):
            return False, "Para el modo 'Ambos', configure la carpeta local y conecte su cuenta de Google Drive."

        ruta_tmp_zip = os.path.join(tempfile.gettempdir(), f"flowtrack_{os.getpid()}_{nombre_archivo}")
        ruta_zip, cant_tablas, tam_bytes = generar_backup_zip(
            ruta_destino_zip=ruta_tmp_zip,
            fecha=ahora,
            callback_progreso=callback_progreso,
        )
        tam_kb = tam_bytes / 1024.0

        destinos_ok = []
        if modo in ("local", "ambos"):
            if callback_progreso:
                callback_progreso(f"Copiando {nombre_archivo} a carpeta local...")
            destino_local = copiar_backup_a_carpeta_local(ruta_zip, cfg["carpeta_local"], nombre_archivo)
            destinos_ok.append(f"Local ({destino_local})")

        if modo in ("gdrive", "ambos"):
            accion = subir_backup_a_drive(
                ruta_zip,
                nombre_archivo,
                nombre_carpeta=cfg["carpeta_drive"],
                callback_progreso=callback_progreso,
            )
            destinos_ok.append(f"Google Drive ({cfg['carpeta_drive']}/{nombre_archivo} - {accion})")

        hoy_str = ahora.strftime("%Y-%m-%d")
        detalle_ok = f"{ahora.strftime('%d-%m-%Y %H:%M')} - {nombre_archivo} ({tam_kb:.1f} KB, {cant_tablas} tablas) [{origen}]"
        guardar_config_backup({
            "ultimo_backup_fecha": hoy_str,
            "ultimo_backup_detalle": detalle_ok,
        })
        msg_final = f"Backup {nombre_archivo} completado ({tam_kb:.1f} KB, {cant_tablas} tablas) -> " + " + ".join(destinos_ok)
        registrar_log_backup(f"[{origen}] OK: {msg_final}")
        return True, msg_final
    except Exception as e:
        err_msg = f"Error en backup [{origen}]: {e}"
        registrar_log_backup(err_msg)
        return False, str(e)
    finally:
        if ruta_tmp_zip and os.path.exists(ruta_tmp_zip):
            try:
                os.remove(ruta_tmp_zip)
            except Exception:
                pass
        _BACKUP_LOCK.release()
