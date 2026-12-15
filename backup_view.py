import os
import shutil
import threading
import customtkinter as ctk
from tkinter import filedialog, messagebox
from backup_manager import (
    DEFAULT_CREDENTIALS_PATH,
    cargar_config_backup,
    guardar_config_backup,
    obtener_nombre_archivo_backup,
    tiene_sesion_gdrive,
    librerias_google_disponibles,
    conectar_google_drive,
    desconectar_google_drive,
    ejecutar_backup_completo,
    leer_ultimos_logs,
)


class BackupView(ctk.CTkFrame):
    """Pantalla de configuración, login de Google Drive y ejecución de backups diarios."""

    def __init__(self, master, db_connection=None):
        super().__init__(master, fg_color="white", corner_radius=0)
        self.db = db_connection
        self.pack(fill="both", expand=True)

        self.horas_validas = [f"{i:02d}" for i in range(24)]
        self.minutos_validas = [f"{i:02d}" for i in range(0, 60, 5)]
        self.en_proceso = False

        # Contenedor desplazable para adaptarse a cualquier resolución
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="white")
        self.scroll.pack(fill="both", expand=True, padx=16, pady=12)

        self._construir_ui()
        self._cargar_valores_ui()

    def _construir_ui(self):
        # --- ENCABEZADO ---
        frame_header = ctk.CTkFrame(self.scroll, fg_color="#4d5433", corner_radius=8)
        frame_header.pack(fill="x", pady=(0, 12))

        ctk.CTkLabel(
            frame_header,
            text="☁️  BACKUP AUTOMÁTICO DE BASE DE DATOS",
            font=("Arial", 18, "bold"),
            text_color="white",
        ).pack(anchor="w", padx=16, pady=(12, 2))

        nombre_hoy = obtener_nombre_archivo_backup()
        ctk.CTkLabel(
            frame_header,
            text=f"Respaldo diario rotativo por día de la semana (Lunes.zip a Domingo.zip)  •  Archivo de hoy: {nombre_hoy}",
            font=("Arial", 12),
            text_color="#e8f5e9",
        ).pack(anchor="w", padx=16, pady=(0, 12))

        # --- CARD 1: ACTIVACIÓN Y MODO ---
        card_modo = ctk.CTkFrame(self.scroll, fg_color="#f8f9fa", corner_radius=8, border_width=1, border_color="#dce3ea")
        card_modo.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(card_modo, text="1. Activación y Destino del Respaldo", font=("Arial", 14, "bold"), text_color="#1a5276").pack(anchor="w", padx=14, pady=(10, 6))

        self.var_activo = ctk.BooleanVar(value=False)
        self.chk_activo = ctk.CTkCheckBox(
            card_modo,
            text="Activar respaldo automático diario",
            variable=self.var_activo,
            font=("Arial", 13, "bold"),
            text_color="black",
        )
        self.chk_activo.pack(anchor="w", padx=16, pady=(2, 8))

        frame_radios = ctk.CTkFrame(card_modo, fg_color="transparent")
        frame_radios.pack(fill="x", padx=16, pady=(0, 10))

        self.var_modo = ctk.StringVar(value="gdrive")
        ctk.CTkRadioButton(
            frame_radios, text="Google Drive (Login OAuth directo)", variable=self.var_modo, value="gdrive",
            font=("Arial", 12, "bold"), text_color="black"
        ).pack(side="left", padx=(0, 18))

        ctk.CTkRadioButton(
            frame_radios, text="Carpeta Local / Drive de Escritorio", variable=self.var_modo, value="local",
            font=("Arial", 12, "bold"), text_color="black"
        ).pack(side="left", padx=(0, 18))

        ctk.CTkRadioButton(
            frame_radios, text="Ambos (Google Drive + Carpeta Local)", variable=self.var_modo, value="ambos",
            font=("Arial", 12, "bold"), text_color="black"
        ).pack(side="left")

        # --- CARD 2: LOGIN GOOGLE DRIVE (OAUTH) ---
        card_gdrive = ctk.CTkFrame(self.scroll, fg_color="#f8f9fa", corner_radius=8, border_width=1, border_color="#dce3ea")
        card_gdrive.pack(fill="x", pady=(0, 10))

        row_gtit = ctk.CTkFrame(card_gdrive, fg_color="transparent")
        row_gtit.pack(fill="x", padx=14, pady=(10, 4))

        ctk.CTkLabel(row_gtit, text="2. Cuenta de Google Drive (OAuth 2.0)", font=("Arial", 14, "bold"), text_color="#1a5276").pack(side="left")

        ctk.CTkButton(
            row_gtit, text="❓ Guía credentials.json", width=155, height=26,
            fg_color="#6c757d", hover_color="#5a6268", text_color="white",
            font=("Arial", 11, "bold"), command=self._mostrar_guia_google_cloud
        ).pack(side="right")

        # Estado de conexión + botones Login / Logout
        row_gstatus = ctk.CTkFrame(card_gdrive, fg_color="transparent")
        row_gstatus.pack(fill="x", padx=14, pady=6)

        self.lbl_estado_drive = ctk.CTkLabel(
            row_gstatus, text="🔴 No conectado", font=("Arial", 13, "bold"), text_color="#b03a2e"
        )
        self.lbl_estado_drive.pack(side="left", padx=(0, 14))

        self.btn_conectar_drive = ctk.CTkButton(
            row_gstatus, text="🔐 Conectar con Google Drive", fg_color="#2b5c8f", hover_color="#1f4268",
            text_color="white", font=("Arial", 12, "bold"), height=32, width=215,
            command=self._iniciar_login_drive
        )
        self.btn_conectar_drive.pack(side="left", padx=4)

        self.btn_desconectar_drive = ctk.CTkButton(
            row_gstatus, text="🔌 Desconectar", fg_color="#d9534f", hover_color="#c9302c",
            text_color="white", font=("Arial", 12, "bold"), height=32, width=120,
            command=self._desconectar_drive
        )
        self.btn_desconectar_drive.pack(side="left", padx=4)

        # Ruta credentials_gdrive.json
        row_cred = ctk.CTkFrame(card_gdrive, fg_color="transparent")
        row_cred.pack(fill="x", padx=14, pady=4)

        ctk.CTkLabel(row_cred, text="Archivo credentials.json:", font=("Arial", 12, "bold"), text_color="black", width=165, anchor="w").pack(side="left")
        self.ent_cred_path = ctk.CTkEntry(row_cred, height=30, placeholder_text="Ruta a credentials_gdrive.json")
        self.ent_cred_path.pack(side="left", fill="x", expand=True, padx=(4, 8))

        ctk.CTkButton(
            row_cred, text="📂 Cargar JSON", width=120, height=30,
            fg_color="#8cb04e", hover_color="#769641", text_color="black",
            font=("Arial", 12, "bold"), command=self._seleccionar_credentials_json
        ).pack(side="right")

        # Nombre de carpeta en Google Drive
        row_gfolder = ctk.CTkFrame(card_gdrive, fg_color="transparent")
        row_gfolder.pack(fill="x", padx=14, pady=(4, 10))

        ctk.CTkLabel(row_gfolder, text="Carpeta en Google Drive:", font=("Arial", 12, "bold"), text_color="black", width=165, anchor="w").pack(side="left")
        self.ent_carpeta_drive = ctk.CTkEntry(row_gfolder, width=280, height=30, placeholder_text="Ej: FlowTrack_Backups")
        self.ent_carpeta_drive.pack(side="left", padx=4)

        ctk.CTkLabel(
            row_gfolder, text="(Se crea automáticamente si no existe y sobrescribe el archivo del día)",
            font=("Arial", 11), text_color="#555"
        ).pack(side="left", padx=8)

        # --- CARD 3: CARPETA LOCAL / DRIVE DE ESCRITORIO ---
        card_local = ctk.CTkFrame(self.scroll, fg_color="#f8f9fa", corner_radius=8, border_width=1, border_color="#dce3ea")
        card_local.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(card_local, text="3. Carpeta Local o Google Drive para Escritorio", font=("Arial", 14, "bold"), text_color="#1a5276").pack(anchor="w", padx=14, pady=(10, 4))

        row_loc = ctk.CTkFrame(card_local, fg_color="transparent")
        row_loc.pack(fill="x", padx=14, pady=(4, 4))

        ctk.CTkLabel(row_loc, text="Carpeta de Destino:", font=("Arial", 12, "bold"), text_color="black", width=165, anchor="w").pack(side="left")
        self.ent_carpeta_local = ctk.CTkEntry(row_loc, height=30, placeholder_text=r"Ej: G:\Mi unidad\FlowTrack_Backups  o  D:\Backups_FlowTrack")
        self.ent_carpeta_local.pack(side="left", fill="x", expand=True, padx=(4, 8))

        ctk.CTkButton(
            row_loc, text="📂 Examinar", width=105, height=30,
            fg_color="#8cb04e", hover_color="#769641", text_color="black",
            font=("Arial", 12, "bold"), command=self._seleccionar_carpeta_local
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            row_loc, text="Abrir", width=65, height=30,
            fg_color="#e2e6ea", hover_color="#dae0e5", text_color="black",
            font=("Arial", 12, "bold"), command=self._abrir_carpeta_local
        ).pack(side="right")

        ctk.CTkLabel(
            card_local,
            text="Ideal si ya usa Google Drive para Escritorio (unidad G:\\Mi unidad), OneDrive o un disco/pendrive externo sin configurar Google Cloud.",
            font=("Arial", 11), text_color="#555"
        ).pack(anchor="w", padx=16, pady=(0, 10))

        # --- CARD 4: PROGRAMACIÓN Y ACCIONES ---
        card_prog = ctk.CTkFrame(self.scroll, fg_color="#f8f9fa", corner_radius=8, border_width=1, border_color="#dce3ea")
        card_prog.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(card_prog, text="4. Programación Diaria y Ejecución", font=("Arial", 14, "bold"), text_color="#1a5276").pack(anchor="w", padx=14, pady=(10, 6))

        self.var_al_iniciar = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_prog,
            text="Ejecutar automáticamente al iniciar sesión (si todavía no se hizo el respaldo de hoy)",
            variable=self.var_al_iniciar,
            font=("Arial", 12), text_color="black"
        ).pack(anchor="w", padx=16, pady=3)

        row_hora = ctk.CTkFrame(card_prog, fg_color="transparent")
        row_hora.pack(fill="x", padx=16, pady=(4, 8))

        self.var_usar_hora = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            row_hora,
            text="También ejecutar automáticamente mientras el sistema esté abierto a partir de las:",
            variable=self.var_usar_hora,
            font=("Arial", 12), text_color="black"
        ).pack(side="left")

        self.cmb_hora_prog = ctk.CTkComboBox(row_hora, values=self.horas_validas, width=62, state="readonly")
        self.cmb_hora_prog.pack(side="left", padx=(8, 2))
        ctk.CTkLabel(row_hora, text=":", font=("Arial", 13, "bold"), text_color="black").pack(side="left")
        self.cmb_min_prog = ctk.CTkComboBox(row_hora, values=self.minutos_validas, width=62, state="readonly")
        self.cmb_min_prog.pack(side="left", padx=2)
        ctk.CTkLabel(row_hora, text="hs", font=("Arial", 12), text_color="#555").pack(side="left", padx=4)

        # Barra de acciones y estado
        row_acc = ctk.CTkFrame(card_prog, fg_color="#d6e4f0", corner_radius=6)
        row_acc.pack(fill="x", padx=14, pady=(4, 10))

        self.lbl_ultimo_backup = ctk.CTkLabel(
            row_acc, text="Último backup: Sin backups registrados", font=("Arial", 12, "bold"), text_color="#1a5276"
        )
        self.lbl_ultimo_backup.pack(side="left", padx=12, pady=10)

        self.btn_backup_ahora = ctk.CTkButton(
            row_acc, text="☁️ Hacer Backup Ahora", fg_color="#27ae60", hover_color="#1e8449",
            text_color="white", font=("Arial", 13, "bold"), height=36, width=185,
            command=self._ejecutar_backup_manual
        )
        self.btn_backup_ahora.pack(side="right", padx=(6, 10), pady=8)

        self.btn_guardar_cfg = ctk.CTkButton(
            row_acc, text="💾 Guardar Configuración", fg_color="#4d5433", hover_color="#393e26",
            text_color="white", font=("Arial", 13, "bold"), height=36, width=185,
            command=self._guardar_config_desde_ui
        )
        self.btn_guardar_cfg.pack(side="right", padx=6, pady=8)

        self.lbl_progreso = ctk.CTkLabel(card_prog, text="", font=("Arial", 12, "italic"), text_color="#2b5c8f")
        self.lbl_progreso.pack(anchor="w", padx=16, pady=(0, 8))

        # --- CARD 5: HISTORIAL ---
        card_log = ctk.CTkFrame(self.scroll, fg_color="#f8f9fa", corner_radius=8, border_width=1, border_color="#dce3ea")
        card_log.pack(fill="x", pady=(0, 6))

        row_ltit = ctk.CTkFrame(card_log, fg_color="transparent")
        row_ltit.pack(fill="x", padx=14, pady=(8, 4))

        ctk.CTkLabel(row_ltit, text="5. Historial Reciente de Respaldos", font=("Arial", 13, "bold"), text_color="#1a5276").pack(side="left")
        ctk.CTkButton(
            row_ltit, text="🔄 Actualizar", width=95, height=26,
            fg_color="#e2e6ea", hover_color="#dae0e5", text_color="black",
            font=("Arial", 11, "bold"), command=self._cargar_historial
        ).pack(side="right")

        self.txt_log = ctk.CTkTextbox(card_log, height=110, font=("Consolas", 11), fg_color="white", text_color="#222")
        self.txt_log.pack(fill="x", padx=14, pady=(0, 10))
        self.txt_log.configure(state="disabled")

    # =========================================================================
    # CARGA Y GUARDADO DE CONFIGURACIÓN
    # =========================================================================
    def _cargar_valores_ui(self):
        cfg = cargar_config_backup()
        self.var_activo.set(cfg["activo"])
        self.var_modo.set(cfg["modo"] if cfg["modo"] in ("gdrive", "local", "ambos") else "gdrive")
        self.var_al_iniciar.set(cfg["al_iniciar"])
        self.var_usar_hora.set(cfg["usar_hora_programada"])

        self.ent_cred_path.delete(0, "end")
        self.ent_cred_path.insert(0, cfg["credentials_path"])

        self.ent_carpeta_drive.delete(0, "end")
        self.ent_carpeta_drive.insert(0, cfg["carpeta_drive"])

        self.ent_carpeta_local.delete(0, "end")
        self.ent_carpeta_local.insert(0, cfg["carpeta_local"])

        partes_h = cfg["hora_programada"].split(":")
        h_val = partes_h[0] if len(partes_h) == 2 and partes_h[0] in self.horas_validas else "18"
        m_val = partes_h[1] if len(partes_h) == 2 and partes_h[1] in self.minutos_validas else "00"
        self.cmb_hora_prog.set(h_val)
        self.cmb_min_prog.set(m_val)

        self.lbl_ultimo_backup.configure(text=f"Último backup: {cfg['ultimo_backup_detalle']}")
        self._refrescar_estado_drive(cfg)
        self._cargar_historial()

    def _refrescar_estado_drive(self, cfg=None):
        cfg = cfg or cargar_config_backup()
        if tiene_sesion_gdrive():
            cuenta = cfg.get("cuenta_drive") or "Cuenta conectada"
            self.lbl_estado_drive.configure(text=f"🟢 Conectado: {cuenta}", text_color="#1e8449")
            self.btn_desconectar_drive.configure(state="normal")
        else:
            if not librerias_google_disponibles():
                self.lbl_estado_drive.configure(text="🟠 Faltan librerías Google (use Carpeta Local o instale dependencias)", text_color="#b9770e")
            else:
                self.lbl_estado_drive.configure(text="🔴 No conectado a Google Drive", text_color="#b03a2e")
            self.btn_desconectar_drive.configure(state="disabled")

    def _cargar_historial(self):
        lineas = leer_ultimos_logs(30)
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        if lineas:
            self.txt_log.insert("1.0", "\n".join(reversed(lineas)))
        else:
            self.txt_log.insert("1.0", "Aún no hay registros de respaldo.")
        self.txt_log.configure(state="disabled")

    def _recopilar_config_ui(self):
        return {
            "activo": self.var_activo.get(),
            "modo": self.var_modo.get(),
            "carpeta_local": self.ent_carpeta_local.get().strip(),
            "carpeta_drive": self.ent_carpeta_drive.get().strip() or "FlowTrack_Backups",
            "al_iniciar": self.var_al_iniciar.get(),
            "usar_hora_programada": self.var_usar_hora.get(),
            "hora_programada": f"{self.cmb_hora_prog.get()}:{self.cmb_min_prog.get()}",
            "credentials_path": self.ent_cred_path.get().strip() or DEFAULT_CREDENTIALS_PATH,
        }

    def _guardar_config_desde_ui(self, silencioso=False):
        datos = self._recopilar_config_ui()
        if datos["activo"]:
            if datos["modo"] in ("local", "ambos") and not datos["carpeta_local"]:
                messagebox.showwarning("Atención", "Seleccione una carpeta local de destino para activar el respaldo.")
                return False
            if datos["modo"] in ("gdrive", "ambos") and not tiene_sesion_gdrive():
                messagebox.showwarning("Atención", "Conecte primero su cuenta de Google Drive o cambie el modo a Carpeta Local.")
                return False

        guardar_config_backup(datos)
        if not silencioso:
            messagebox.showinfo("Configuración Guardada", "Los parámetros de backup automático se guardaron correctamente.")
        return True

    # =========================================================================
    # INTERACCIÓN GOOGLE DRIVE Y CARPETA LOCAL
    # =========================================================================
    def _seleccionar_credentials_json(self):
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo credentials.json de Google Cloud",
            filetypes=[("Archivos JSON", "*.json"), ("Todos los archivos", "*.*")],
        )
        if not ruta:
            return
        try:
            # Copiamos el archivo a credentials_gdrive.json en la carpeta del sistema para portabilidad
            if os.path.abspath(ruta) != os.path.abspath(DEFAULT_CREDENTIALS_PATH):
                shutil.copy2(ruta, DEFAULT_CREDENTIALS_PATH)
            self.ent_cred_path.delete(0, "end")
            self.ent_cred_path.insert(0, DEFAULT_CREDENTIALS_PATH)
            guardar_config_backup({"credentials_path": DEFAULT_CREDENTIALS_PATH})
            messagebox.showinfo("Listo", "Credenciales cargadas correctamente. Ahora puede presionar 'Conectar con Google Drive'.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo copiar el archivo de credenciales:\n{e}")

    def _iniciar_login_drive(self):
        if self.en_proceso:
            return
        cred_path = self.ent_cred_path.get().strip() or DEFAULT_CREDENTIALS_PATH
        if not os.path.exists(cred_path):
            messagebox.showwarning(
                "Falta credentials.json",
                "Primero debe cargar el archivo credentials.json descargado de Google Cloud Console.\n\n"
                "Presione '❓ Guía credentials.json' para ver los pasos (demora 3 minutos y es gratis)."
            )
            return

        self.en_proceso = True
        self.btn_conectar_drive.configure(state="disabled", text="⏳ Esperando navegador...")
        self.lbl_progreso.configure(text="Se abrirá el navegador para iniciar sesión con su cuenta de Google...")

        def worker():
            try:
                email, nombre = conectar_google_drive(cred_path)
                self.after(0, lambda: self._fin_login_drive(True, f"{nombre} ({email})" if nombre else email))
            except Exception as e:
                err = str(e)
                self.after(0, lambda: self._fin_login_drive(False, err))

        threading.Thread(target=worker, daemon=True).start()

    def _fin_login_drive(self, ok, detalle):
        self.en_proceso = False
        if not self.winfo_exists():
            return
        self.btn_conectar_drive.configure(state="normal", text="🔐 Conectar con Google Drive")
        self.lbl_progreso.configure(text="")
        self._refrescar_estado_drive()
        self._cargar_historial()
        if ok:
            messagebox.showinfo("Google Drive Conectado", f"Sesión iniciada correctamente:\n{detalle}")
        else:
            messagebox.showerror("Error de Conexión", f"No se pudo conectar con Google Drive:\n{detalle}")

    def _desconectar_drive(self):
        if not messagebox.askyesno("Desconectar", "¿Desea cerrar la sesión vinculada de Google Drive?"):
            return
        desconectar_google_drive()
        self._refrescar_estado_drive()
        self._cargar_historial()

    def _seleccionar_carpeta_local(self):
        carpeta = filedialog.askdirectory(title="Seleccionar carpeta de destino para los backups")
        if carpeta:
            self.ent_carpeta_local.delete(0, "end")
            self.ent_carpeta_local.insert(0, carpeta)

    def _abrir_carpeta_local(self):
        carpeta = self.ent_carpeta_local.get().strip()
        if not carpeta or not os.path.exists(carpeta):
            messagebox.showwarning("Atención", "La carpeta configurada no existe todavía.")
            return
        try:
            os.startfile(carpeta)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la carpeta:\n{e}")

    # =========================================================================
    # EJECUCIÓN MANUAL DEL BACKUP
    # =========================================================================
    def _ejecutar_backup_manual(self):
        if self.en_proceso:
            return

        # Guardamos la configuración actual antes de correr
        guardar_config_backup(self._recopilar_config_ui())

        self.en_proceso = True
        self.btn_backup_ahora.configure(state="disabled", text="⏳ Respaldando...")
        self.btn_guardar_cfg.configure(state="disabled")
        self.lbl_progreso.configure(text="Iniciando respaldo de la base de datos...")

        def on_progress(msg):
            if self.winfo_exists():
                self.after(0, lambda m=msg: self.lbl_progreso.configure(text=m) if self.winfo_exists() else None)

        def worker():
            ok, msg = ejecutar_backup_completo(origen="Manual", callback_progreso=on_progress)
            if self.winfo_exists():
                self.after(0, lambda: self._fin_backup_manual(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _fin_backup_manual(self, ok, msg):
        self.en_proceso = False
        if not self.winfo_exists():
            return
        self.btn_backup_ahora.configure(state="normal", text="☁️ Hacer Backup Ahora")
        self.btn_guardar_cfg.configure(state="normal")
        self.lbl_progreso.configure(text="")
        self._cargar_valores_ui()
        if ok:
            messagebox.showinfo("Backup Exitoso", msg)
        else:
            messagebox.showerror("Error de Backup", f"No se pudo completar el respaldo:\n{msg}")

    def _mostrar_guia_google_cloud(self):
        win = ctk.CTkToplevel(self)
        win.title("Cómo obtener credentials.json para Google Drive")
        win.geometry("620x420")
        win.configure(fg_color="white")
        win.grab_set()

        ctk.CTkLabel(
            win, text="Configuración única en Google Cloud Console (Gratis)",
            font=("Arial", 15, "bold"), text_color="#1a5276"
        ).pack(pady=(14, 6), padx=16, anchor="w")

        pasos = (
            "1. Ingrese a https://console.cloud.google.com con su cuenta de Google.\n\n"
            "2. Cree un proyecto nuevo (ej. 'FlowTrack Backups').\n\n"
            "3. En el menú lateral vaya a 'API y servicios' -> 'Biblioteca', busque\n"
            "   'Google Drive API' y presione 'Habilitar'.\n\n"
            "4. Vaya a 'API y servicios' -> 'Pantalla de consentimiento de OAuth':\n"
            "   • Tipo: Externo (ponga nombre 'FlowTrack' y su email).\n"
            "   • En 'Usuarios de prueba', agregue el email de Google que usará el cliente.\n\n"
            "5. Vaya a 'Credenciales' -> '+ Crear credenciales' -> 'ID de cliente de OAuth':\n"
            "   • Tipo de aplicación: 'App de escritorio' (Desktop app).\n"
            "   • Descargue el archivo JSON y cárguelo con el botón '📂 Cargar JSON'.\n\n"
            "Alternativa sin Google Cloud:\n"
            "Si la PC ya tiene instalado 'Google Drive para Escritorio' (unidad G:\\Mi unidad),\n"
            "elija el modo 'Carpeta Local / Drive de Escritorio' y seleccione una carpeta allí."
        )

        txt = ctk.CTkTextbox(win, font=("Arial", 12), fg_color="#f8f9fa", text_color="#222")
        txt.pack(fill="both", expand=True, padx=16, pady=8)
        txt.insert("1.0", pasos)
        txt.configure(state="disabled")

        ctk.CTkButton(win, text="Entendido", width=120, fg_color="#4d5433", command=win.destroy).pack(pady=(4, 14))
