import customtkinter as ctk
from tkinter import ttk, messagebox
from datetime import datetime

class LotesView(ctk.CTkFrame):
    def __init__(self, master, db_connection):
        super().__init__(master, fg_color="white", corner_radius=0)
        self.db = db_connection
        self.pack(fill="both", expand=True)

        self.lista_id_origenes = []
        self.mapa_origenes = {}
        self.origenes_seleccionados = []
        self.lista_envases = []  # Para guardar mapeos (id, nombre, capacidad) de la BD
        self.lote_seleccionado_fecha_inicio = None
        self.lote_seleccionado_pesajes_str = ""

        # TÍTULO DEL MÓDULO Y BOTONES SUPERIORES
        frame_top = ctk.CTkFrame(self, fg_color="transparent")
        frame_top.pack(side="top", fill="x", padx=20, pady=(10, 4))
        
        self.titulo = ctk.CTkLabel(frame_top, text="GESTIÓN Y TRAZABILIDAD DE LOTES", font=("Arial", 20, "bold"), text_color="black")
        self.titulo.pack(side="left")

        self.btn_exportar_excel = ctk.CTkButton(
            frame_top, text="📊 Excel (Últimos 10)", font=("Arial", 12, "bold"), 
            fg_color="#2b5c8f", hover_color="#1f4268", text_color="white", 
            command=self._exportar_excel_ultimos_lotes
        )
        self.btn_exportar_excel.pack(side="right", padx=(6, 0))

        self.btn_exportar_lote_sel = ctk.CTkButton(
            frame_top, text="📊 Excel (Lote Seleccionado)", font=("Arial", 12, "bold"), 
            fg_color="#107c41", hover_color="#0b582e", text_color="white", 
            command=self._exportar_excel_lote_seleccionado
        )
        self.btn_exportar_lote_sel.pack(side="right", padx=(0, 6))

        # --- SECCIÓN INFERIOR: PANEL DE PESTAÑAS (TABS) ---
        # Empaquetamos tabs abajo primero para reservar su espacio sin aplastar ni ocultar controles en pantallas chicas
        self.tabs = ctk.CTkTabview(self, height=275, command=self._on_tab_change)
        self.tabs.pack(side="bottom", fill="x", padx=20, pady=(4, 10))

        # --- SECCIÓN SUPERIOR: PANEL MAESTRO-DETALLE ---
        self.tabla_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.tabla_frame.pack(side="top", fill="both", expand=True, padx=20, pady=(4, 4))
        
        # Configuramos el peso de las columnas: la grilla izquierda (0) se estira/encoge, la derecha (1) mantiene ancho fijo visible
        self.tabla_frame.columnconfigure(0, weight=1, minsize=300)
        self.tabla_frame.columnconfigure(1, weight=0, minsize=320)
        self.tabla_frame.rowconfigure(0, weight=1)

        # Sub-Contenedor IZQUIERDO: Tabla de Lotes (grid_propagate=False evita empujar el panel derecho fuera de pantalla)
        frame_maestro = ctk.CTkFrame(self.tabla_frame, width=400, height=180, fg_color="transparent")
        frame_maestro.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        frame_maestro.grid_propagate(False)
        frame_maestro.rowconfigure(0, weight=1)
        frame_maestro.columnconfigure(0, weight=1)

        columnas = ("id", "fechainicio", "lote", "kgsingreso", "procesado", "tiempo_proc", "kgsprocesado", "envasado", "tiempo_env", "kgsenv")
        self.tree = ttk.Treeview(frame_maestro, columns=columnas, show="headings", height=6)
        
        # Encabezados y anchos de columnas
        self.tree.heading("id", text="ID")
        self.tree.heading("fechainicio", text="Fecha Inicio")
        self.tree.heading("lote", text="Nº Lote")
        self.tree.heading("kgsingreso", text="Kgs Verde")
        self.tree.heading("procesado", text="¿Proc?")
        self.tree.heading("tiempo_proc", text="Tiempo Proc.")
        self.tree.heading("kgsprocesado", text="Kgs Proc.")
        self.tree.heading("envasado", text="¿Env?")
        self.tree.heading("tiempo_env", text="Tiempo Env.")
        self.tree.heading("kgsenv", text="Kgs Env.")

        self.tree.column("id", width=35, anchor="center", stretch=False)
        self.tree.column("fechainicio", width=118, anchor="center", stretch=False)
        self.tree.column("lote", width=85, anchor="center", stretch=False)
        self.tree.column("kgsingreso", width=80, anchor="e", stretch=False)
        self.tree.column("procesado", width=55, anchor="center", stretch=False)
        self.tree.column("tiempo_proc", width=95, anchor="center", stretch=False)
        self.tree.column("kgsprocesado", width=80, anchor="e", stretch=False)
        self.tree.column("envasado", width=55, anchor="center", stretch=False)
        self.tree.column("tiempo_env", width=95, anchor="center", stretch=False)
        self.tree.column("kgsenv", width=80, anchor="e", stretch=True)

        scrollbar = ttk.Scrollbar(frame_maestro, orient="vertical", command=self.tree.yview)
        scrollbar_x = ttk.Scrollbar(frame_maestro, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scrollbar.set, xscrollcommand=scrollbar_x.set)
        
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        scrollbar_x.grid(row=1, column=0, sticky="ew")

        self.tree.bind("<<TreeviewSelect>>", self._on_lote_seleccionado)

        # Sub-Contenedor DERECHO: Detalle de Pesajes (Ancho compacto de 320px siempre visible)
        frame_detalle = ctk.CTkFrame(self.tabla_frame, width=320, fg_color="#f5f5f5", corner_radius=8, border_width=1, border_color="#dbdbdb")
        frame_detalle.grid(row=0, column=1, sticky="nsew")
        frame_detalle.pack_propagate(False)

        lbl_det_titulo = ctk.CTkLabel(frame_detalle, text="PESAJES INCLUIDOS EN EL LOTE", font=("Arial", 11, "bold"), text_color="#4d5433")
        lbl_det_titulo.pack(side="top", pady=(8, 4), padx=10, anchor="w")

        # Botonera operativa inferior: se empaqueta ANTES de la tabla para que nunca quede escondida en pantallas chicas
        frame_botones_det = ctk.CTkFrame(frame_detalle, fg_color="transparent")
        frame_botones_det.pack(side="bottom", fill="x", padx=10, pady=(4, 8))

        self.btn_add_pesaje = ctk.CTkButton(frame_botones_det, text="➕ Asociar", font=("Arial", 12, "bold"), fg_color="#8cb04e", hover_color="#769641", text_color="black", height=32, command=self._abrir_selector_pesajes)
        self.btn_add_pesaje.pack(side="left", fill="x", expand=True, padx=(0, 5))

        self.btn_del_pesaje = ctk.CTkButton(frame_botones_det, text="➖ Quitar", font=("Arial", 12, "bold"), fg_color="#d9534f", hover_color="#c9302c", text_color="white", height=32, command=self._quitar_pesaje_lote)
        self.btn_del_pesaje.pack(side="right", fill="x", expand=True, padx=(5, 0))

        # Contenedor intermedio para tabla auxiliar + scrollbar
        frame_tree_det = ctk.CTkFrame(frame_detalle, fg_color="transparent")
        frame_tree_det.pack(side="top", fill="both", expand=True, padx=10, pady=2)

        columnas_det = ("iddetalle", "idpesaje", "kgs", "origen")
        self.tree_detalle = ttk.Treeview(frame_tree_det, columns=columnas_det, show="headings", height=4)
        self.tree_detalle.heading("iddetalle", text="ID Det.")
        self.tree_detalle.heading("idpesaje", text="ID Pes.")
        self.tree_detalle.heading("kgs", text="Kgs")
        self.tree_detalle.heading("origen", text="Origen")

        self.tree_detalle.column("iddetalle", width=48, anchor="center", stretch=False)
        self.tree_detalle.column("idpesaje", width=52, anchor="center", stretch=False)
        self.tree_detalle.column("kgs", width=65, anchor="e", stretch=False)
        self.tree_detalle.column("origen", width=115, anchor="w", stretch=True)

        scrollbar_det = ttk.Scrollbar(frame_tree_det, orient="vertical", command=self.tree_detalle.yview)
        self.tree_detalle.configure(yscrollcommand=scrollbar_det.set)
        
        scrollbar_det.pack(side="right", fill="y")
        self.tree_detalle.pack(side="left", fill="both", expand=True)

        self.tab_ingreso = self.tabs.add("1. Cultivo / Ingreso")
        self.tab_procesado = self.tabs.add("2. Procesamiento")
        self.tab_envasado = self.tabs.add("3. Envasado")

        self.horas_validas = [f"{i:02d}" for i in range(24)]
        self.minutos_validas = [f"{i:02d}" for i in range(60)]

        self._crear_formulario_ingreso()
        self._crear_formulario_procesado()
        self._crear_formulario_envasado()

        self.after(100, self._inicializar_datos_db)

    def _inicializar_datos_db(self):
        self._asegurar_tabla_origenes()
        self.cargar_lotes_db()
        self._cargar_combo_envases()
        self._cargar_combo_productos()
        self._cargar_combo_origenes()
        self._setear_tiempos_actuales()

    def _asegurar_tabla_origenes(self):
        """Asegura la tabla puente lotes_origenes y migra orígenes existentes si faltan."""
        try:
            self.db.execute_non_query("""
                CREATE TABLE IF NOT EXISTS lotes_origenes (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    idlote INT(11) NOT NULL,
                    idorigen INT(11) NOT NULL,
                    PRIMARY KEY (id),
                    UNIQUE KEY uk_lotes_origenes (idlote, idorigen),
                    KEY idx_lo_idlote (idlote),
                    KEY idx_lo_idorigen (idorigen)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
            """)
            self.db.execute_non_query("""
                INSERT IGNORE INTO lotes_origenes (idlote, idorigen)
                SELECT id, idorigen FROM lotes
                WHERE idorigen IS NOT NULL AND idorigen > 0
            """)
        except Exception as e:
            print(f"Error al asegurar tabla lotes_origenes: {e}")

    def _setear_defaults_envasado(self):
        """Precarga fechas, horas y tiempo en conservadora por defecto en la solapa 3. Envasado."""
        ahora = datetime.now()
        fecha_hoy_ar = ahora.strftime('%d-%m-%Y')
        hora_actual = ahora.strftime('%H')
        minuto_actual = ahora.strftime('%M')

        if hasattr(self, 'ent_fecha_env'):
            self.ent_fecha_env.delete(0, "end")
            self.ent_fecha_env.insert(0, fecha_hoy_ar)
            self.cmb_hora_env.set(hora_actual)
            self.cmb_min_env.set(minuto_actual)

        f_pesaje_dt = self.lote_seleccionado_fecha_inicio if isinstance(self.lote_seleccionado_fecha_inicio, datetime) else ahora
        if hasattr(self, 'ent_fecha_pesaje'):
            self.ent_fecha_pesaje.delete(0, "end")
            self.ent_fecha_pesaje.insert(0, f_pesaje_dt.strftime('%d-%m-%Y'))
            self.cmb_hora_pesaje.set(f_pesaje_dt.strftime('%H'))
            self.cmb_min_pesaje.set(f_pesaje_dt.strftime('%M'))

        if hasattr(self, 'ent_fecha_marchitado'):
            self.ent_fecha_marchitado.delete(0, "end")
            self.ent_fecha_marchitado.insert(0, fecha_hoy_ar)
            self.cmb_hora_marchitado.set(hora_actual)
            self.cmb_min_marchitado.set(minuto_actual)

        if hasattr(self, 'ent_tiempo_conserva'):
            tiempo_cons = self._formatear_delta_tiempo(f_pesaje_dt, ahora)
            self.ent_tiempo_conserva.delete(0, "end")
            self.ent_tiempo_conserva.insert(0, tiempo_cons)

        if hasattr(self, 'ent_pesajes_bolson'):
            self.ent_pesajes_bolson.delete(0, "end")
            self.ent_pesajes_bolson.insert(0, self.lote_seleccionado_pesajes_str)

    def _limpiar_formulario_envasado(self):
        """Limpia las entradas del formulario de envasado dejando los valores por defecto."""
        self.ent_num_bolson.delete(0, "end")
        self.ent_kg_bolson.delete(0, "end")
        self.ent_conservadora.delete(0, "end")
        self.ent_responsable.delete(0, "end")
        if hasattr(self, 'ent_remito'):
            self.ent_remito.delete(0, "end")
        if hasattr(self, 'ent_observaciones'):
            self.ent_observaciones.delete(0, "end")

        self._setear_defaults_envasado()

    def _setear_tiempos_actuales(self):
        ahora = datetime.now()
        fecha_hoy_ar = ahora.strftime('%d-%m-%Y')
        hora_actual = ahora.strftime('%H')
        minuto_actual = ahora.strftime('%M')

        self.ent_fecha_ingreso.delete(0, "end")
        self.ent_fecha_ingreso.insert(0, fecha_hoy_ar)
        self.cmb_hora_ingreso.set(hora_actual)
        self.cmb_min_ingreso.set(minuto_actual)
        
        self.ent_fecha_proc.delete(0, "end")
        self.ent_fecha_proc.insert(0, fecha_hoy_ar)
        self.cmb_hora_proc.set(hora_actual)
        self.cmb_min_proc.set(minuto_actual)

        self._setear_defaults_envasado()

    def _convertir_a_sql(self, fecha_ar, hora, minuto):
        try:
            dt = datetime.strptime(f"{fecha_ar} {hora}:{minuto}:00", '%d-%m-%Y %H:%M:%S')
            return dt.strftime('%Y-%m-%d %H:%M:%S')
        except ValueError:
            return None

    def _formatear_delta_tiempo(self, inicio, fin):
        if not inicio or not fin or not isinstance(inicio, datetime) or not isinstance(fin, datetime):
            return "-"
        diff = fin - inicio
        if diff.total_seconds() < 0:
            return "0m"
        dias = diff.days
        horas, residuo = divmod(diff.seconds, 3600)
        minutos, _ = divmod(residuo, 60)
        
        if dias > 0:
            return f"{dias}d {horas}h {minutos}m"
        elif horas > 0:
            return f"{horas}h {minutos}m"
        else:
            return f"{minutos}m"

    def _crear_formulario_ingreso(self):
        # Fila 0: Código, Kgs y Fecha/Hora
        row0 = ctk.CTkFrame(self.tab_ingreso, fg_color="transparent")
        row0.pack(side="top", fill="x", padx=12, pady=(4, 2))

        ctk.CTkLabel(row0, text="Código / Nombre Lote:", font=("Arial", 13, "bold")).pack(side="left", padx=(2, 4))
        self.ent_lote = ctk.CTkEntry(row0, width=115, height=28, font=("Arial", 13))
        self.ent_lote.pack(side="left", padx=(2, 12))

        ctk.CTkLabel(row0, text="Kgs Ingreso:", font=("Arial", 13, "bold")).pack(side="left", padx=(2, 4))
        self.ent_kgs_ingreso = ctk.CTkEntry(row0, width=80, height=28, font=("Arial", 13))
        self.ent_kgs_ingreso.pack(side="left", padx=(2, 14))

        ctk.CTkLabel(row0, text="Fecha:", font=("Arial", 12, "bold")).pack(side="left", padx=2)
        self.ent_fecha_ingreso = ctk.CTkEntry(row0, width=90, height=28, font=("Arial", 12), placeholder_text="DD-MM-YYYY")
        self.ent_fecha_ingreso.pack(side="left", padx=3)

        ctk.CTkLabel(row0, text="Hora:", font=("Arial", 12, "bold")).pack(side="left", padx=(6, 2))
        self.cmb_hora_ingreso = ctk.CTkComboBox(row0, values=self.horas_validas, width=60, height=28, state="readonly")
        self.cmb_hora_ingreso.pack(side="left", padx=2)

        ctk.CTkLabel(row0, text="Min:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_min_ingreso = ctk.CTkComboBox(row0, values=self.minutos_validas, width=60, height=28, state="readonly")
        self.cmb_min_ingreso.pack(side="left", padx=2)

        # Fila 1: Selector múltiple de Orígenes Agrarios (Lotes Agrarios)
        row1 = ctk.CTkFrame(self.tab_ingreso, fg_color="transparent")
        row1.pack(side="top", fill="x", padx=12, pady=(2, 2))

        ctk.CTkLabel(row1, text="Orígenes Agrarios:", font=("Arial", 13, "bold")).pack(side="left", padx=(2, 4))
        self.cmb_origen = ctk.CTkComboBox(row1, width=230, height=28, font=("Arial", 12), state="readonly")
        self.cmb_origen.pack(side="left", padx=(2, 6))

        self.btn_add_origen = ctk.CTkButton(
            row1, text="➕ Agregar", fg_color="#8cb04e", hover_color="#769641", text_color="black",
            font=("Arial", 12, "bold"), height=28, width=88, command=self._agregar_origen_lista
        )
        self.btn_add_origen.pack(side="left", padx=3)

        self.btn_del_origen = ctk.CTkButton(
            row1, text="➖ Quitar", fg_color="#d9534f", hover_color="#c9302c", text_color="white",
            font=("Arial", 12, "bold"), height=28, width=80, command=self._quitar_origen_lista
        )
        self.btn_del_origen.pack(side="left", padx=3)

        self.btn_limpiar_origenes = ctk.CTkButton(
            row1, text="🧹 Limpiar", fg_color="#e2e6ea", hover_color="#dae0e5", text_color="black",
            font=("Arial", 12, "bold"), height=28, width=82, command=self._limpiar_origenes_lista
        )
        self.btn_limpiar_origenes.pack(side="left", padx=3)

        self.btn_guardar_origenes = ctk.CTkButton(
            row1, text="💾 Guardar Orígenes", fg_color="#4d5433", hover_color="#393e26", text_color="white",
            font=("Arial", 12, "bold"), height=28, width=148, command=self._guardar_origenes_lote_seleccionado
        )
        self.btn_guardar_origenes.pack(side="left", padx=(8, 2))

        # Fila inferior de botones de acción (se empaqueta antes de la lista para que nunca quede oculta)
        frame_acciones = ctk.CTkFrame(self.tab_ingreso, fg_color="transparent")
        frame_acciones.pack(side="bottom", fill="x", padx=12, pady=(4, 4))

        frame_acciones.columnconfigure(0, weight=1)
        frame_acciones.columnconfigure(1, weight=1)
        frame_acciones.columnconfigure(2, weight=1)
        frame_acciones.columnconfigure(3, weight=1)

        self.btn_guardar_lote = ctk.CTkButton(frame_acciones, text="CREAR LOTE", font=("Arial", 12, "bold"), height=34, command=self._guardar_nuevo_lote)
        self.btn_guardar_lote.grid(row=0, column=0, padx=4, sticky="ew")

        self.btn_eliminar_lote = ctk.CTkButton(frame_acciones, text="🗑️ ELIMINAR", fg_color="#d9534f", hover_color="#c9302c", font=("Arial", 12, "bold"), height=34, command=self._eliminar_lote)
        self.btn_eliminar_lote.grid(row=0, column=1, padx=4, sticky="ew")

        self.btn_imprimir_lote = ctk.CTkButton(frame_acciones, text="🖨️ IMPRIMIR", fg_color="#2b5c8f", hover_color="#1f4268", font=("Arial", 12, "bold"), height=34, command=self._imprimir_detalle_lote)
        self.btn_imprimir_lote.grid(row=0, column=2, padx=4, sticky="ew")

        self.btn_excel_lote = ctk.CTkButton(frame_acciones, text="📊 EXCEL", fg_color="#107c41", hover_color="#0b582e", font=("Arial", 12, "bold"), height=34, command=self._exportar_excel_lote_seleccionado)
        self.btn_excel_lote.grid(row=0, column=3, padx=4, sticky="ew")

        # Fila 2: Grilla compacta con los orígenes agrarios seleccionados para el lote
        frame_lista_orig = ctk.CTkFrame(self.tab_ingreso, fg_color="transparent")
        frame_lista_orig.pack(side="top", fill="both", expand=True, padx=12, pady=(2, 2))

        cols_orig = ("id", "loteagrario", "chacra")
        self.tree_origenes_lote = ttk.Treeview(frame_lista_orig, columns=cols_orig, show="headings", height=3)
        self.tree_origenes_lote.heading("id", text="ID Origen")
        self.tree_origenes_lote.heading("loteagrario", text="Lote Agrario / Parcela")
        self.tree_origenes_lote.heading("chacra", text="Chacra")

        self.tree_origenes_lote.column("id", width=75, anchor="center", stretch=False)
        self.tree_origenes_lote.column("loteagrario", width=260, anchor="w", stretch=True)
        self.tree_origenes_lote.column("chacra", width=220, anchor="w", stretch=True)

        scroll_orig = ttk.Scrollbar(frame_lista_orig, orient="vertical", command=self.tree_origenes_lote.yview)
        self.tree_origenes_lote.configure(yscrollcommand=scroll_orig.set)
        scroll_orig.pack(side="right", fill="y")
        self.tree_origenes_lote.pack(side="left", fill="both", expand=True)

    def _crear_formulario_procesado(self):
        lbl_kgs_p = ctk.CTkLabel(self.tab_procesado, text="Kgs Procesados:", font=("Arial", 14, "bold"))
        lbl_kgs_p.grid(row=0, column=0, padx=20, pady=10, sticky="w")
        self.ent_kgs_proc = ctk.CTkEntry(self.tab_procesado, width=150, font=("Arial", 14))
        self.ent_kgs_proc.grid(row=0, column=1, padx=10, pady=10, sticky="w")

        lbl_calidad = ctk.CTkLabel(self.tab_procesado, text="Calidad:", font=("Arial", 14, "bold"))
        lbl_calidad.grid(row=0, column=2, padx=20, pady=10, sticky="w")
        self.cmb_calidad = ctk.CTkComboBox(self.tab_procesado, values=["1 - Primera", "2 - Segunda", "3 - Residuo"], width=180)
        self.cmb_calidad.grid(row=0, column=3, padx=10, pady=10, sticky="w")

        lbl_ope_p = ctk.CTkLabel(self.tab_procesado, text="Operario Proc.:", font=("Arial", 14, "bold"))
        lbl_ope_p.grid(row=1, column=0, padx=20, pady=10, sticky="w")
        self.cmb_operario_proc = ctk.CTkComboBox(self.tab_procesado, values=["101 - Juan Perez", "102 - Ramon Silva"], width=200)
        self.cmb_operario_proc.grid(row=1, column=1, padx=10, pady=10, sticky="w")

        frame_time_p = ctk.CTkFrame(self.tab_procesado, fg_color="transparent")
        frame_time_p.grid(row=1, column=2, columnspan=2, padx=10, pady=10, sticky="w")

        ctk.CTkLabel(frame_time_p, text="Fecha:", font=("Arial", 13, "bold")).pack(side="left", padx=2)
        self.ent_fecha_proc = ctk.CTkEntry(frame_time_p, width=105, font=("Arial", 13), placeholder_text="DD-MM-YYYY")
        self.ent_fecha_proc.pack(side="left", padx=5)

        ctk.CTkLabel(frame_time_p, text="Hora:", font=("Arial", 13, "bold")).pack(side="left", padx=(8, 2))
        self.cmb_hora_proc = ctk.CTkComboBox(frame_time_p, values=self.horas_validas, width=65, state="readonly")
        self.cmb_hora_proc.pack(side="left", padx=2)

        ctk.CTkLabel(frame_time_p, text="Min:", font=("Arial", 13, "bold")).pack(side="left", padx=(5, 2))
        self.cmb_min_proc = ctk.CTkComboBox(frame_time_p, values=self.minutos_validas, width=65, state="readonly")
        self.cmb_min_proc.pack(side="left", padx=2)

        self.chk_procesado = ctk.CTkCheckBox(self.tab_procesado, text="PROCESADO COMPLETADO", font=("Arial", 14, "bold"))
        self.chk_procesado.grid(row=1, column=4, padx=20, pady=10, sticky="w")

        self.btn_guardar_proc = ctk.CTkButton(self.tab_procesado, text="REGISTRAR PROCESAMIENTO", fg_color="#4d5433", hover_color="#393e26", font=("Arial", 14, "bold"), height=40, command=self._guardar_procesado)
        self.btn_guardar_proc.grid(row=2, column=0, columnspan=5, pady=20, padx=20, sticky="ew")

    def _cargar_combo_origenes(self):
        self.lista_id_origenes = []
        self.mapa_origenes = {}
        try:
            query = """
                SELECT lo.id, lo.loteagrario, COALESCE(c.chacra, '')
                FROM Loteagrario lo
                LEFT JOIN chacras c ON lo.idchacra = c.idchacra
                ORDER BY lo.loteagrario ASC
            """
            resultados = self.db.execute_query(query)
            
            valores = []
            if resultados:
                for fila in resultados:
                    id_orig, nombre, chacra = fila
                    nombre = nombre or ""
                    chacra = chacra or ""
                    self.lista_id_origenes.append((id_orig, nombre, chacra))
                    self.mapa_origenes[id_orig] = (nombre, chacra)
                    etiqueta = f"{id_orig} - {nombre} ({chacra})" if chacra else f"{id_orig} - {nombre}"
                    valores.append(etiqueta)
            
            if hasattr(self, 'cmb_origen'):
                if valores:
                    self.cmb_origen.configure(values=valores)
                    self.cmb_origen.set(valores[0])
                else:
                    self.cmb_origen.configure(values=["Sin Orígenes"])
                    self.cmb_origen.set("Sin Orígenes")
        except Exception as e:
            print(f"Error al cargar combo de orígenes: {e}")

    def _refrescar_tree_origenes(self):
        if not hasattr(self, 'tree_origenes_lote'):
            return
        for item in self.tree_origenes_lote.get_children():
            self.tree_origenes_lote.delete(item)
        for id_orig, nombre, chacra in self.origenes_seleccionados:
            self.tree_origenes_lote.insert("", "end", values=(id_orig, nombre, chacra or "-"))

    def _agregar_origen_lista(self):
        valor = self.cmb_origen.get()
        try:
            id_orig = int(valor.split(" - ")[0])
        except Exception:
            messagebox.showwarning("Atención", "Seleccione un origen agrario válido.")
            return

        if any(o[0] == id_orig for o in self.origenes_seleccionados):
            messagebox.showinfo("Información", "Ese origen agrario ya se encuentra agregado en la lista.")
            return

        nombre, chacra = self.mapa_origenes.get(id_orig, (valor, ""))
        self.origenes_seleccionados.append((id_orig, nombre, chacra))
        self._refrescar_tree_origenes()

    def _quitar_origen_lista(self):
        sel = self.tree_origenes_lote.selection()
        if not sel:
            messagebox.showwarning("Atención", "Seleccione un origen de la lista para quitarlo.")
            return
        id_orig = int(self.tree_origenes_lote.item(sel[0])["values"][0])
        self.origenes_seleccionados = [o for o in self.origenes_seleccionados if o[0] != id_orig]
        self._refrescar_tree_origenes()

    def _limpiar_origenes_lista(self):
        self.origenes_seleccionados = []
        self._refrescar_tree_origenes()

    def _obtener_origenes_lote(self, id_lote):
        """Devuelve la lista de (id, loteagrario, chacra) vinculados al lote (con fallback a lotes.idorigen)."""
        try:
            query = """
                SELECT lo.id, COALESCE(lo.loteagrario, ''), COALESCE(c.chacra, '')
                FROM lotes_origenes rel
                JOIN Loteagrario lo ON rel.idorigen = lo.id
                LEFT JOIN chacras c ON lo.idchacra = c.idchacra
                WHERE rel.idlote = %s
                ORDER BY rel.id ASC
            """
            res = self.db.execute_query(query, (id_lote,)) or []
            if res:
                return [(r[0], r[1], r[2]) for r in res]
        except Exception as e:
            print(f"Error consultando lotes_origenes: {e}")

        # Fallback por compatibilidad con lotes previos sin fila en lotes_origenes
        query_fb = """
            SELECT lo.id, COALESCE(lo.loteagrario, ''), COALESCE(c.chacra, '')
            FROM lotes l
            JOIN Loteagrario lo ON l.idorigen = lo.id
            LEFT JOIN chacras c ON lo.idchacra = c.idchacra
            WHERE l.id = %s
        """
        res_fb = self.db.execute_query(query_fb, (id_lote,)) or []
        return [(r[0], r[1], r[2]) for r in res_fb]

    def _formatear_origenes_texto(self, origenes):
        if not origenes:
            return "No asignado"
        if len(origenes) == 1:
            _, lote_txt, chacra_txt = origenes[0]
            if lote_txt and chacra_txt:
                return f"{lote_txt} - {chacra_txt}"
            return lote_txt or chacra_txt or "No asignado"
        partes = []
        for _, lote_txt, chacra_txt in origenes:
            if lote_txt and chacra_txt:
                partes.append(f"{lote_txt} ({chacra_txt})")
            elif lote_txt or chacra_txt:
                partes.append(lote_txt or chacra_txt)
        return ", ".join(partes) if partes else "No asignado"

    def _guardar_origenes_lote_seleccionado(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Seleccione un lote existente en la grilla superior para actualizar sus orígenes.")
            return

        id_lote = self.tree.item(seleccion[0])["values"][0]
        lote_cod = self.tree.item(seleccion[0])["values"][2]

        if not self.origenes_seleccionados:
            messagebox.showwarning("Atención", "Agregue al menos un origen agrario a la lista antes de guardar.")
            return

        try:
            self.db.execute_non_query("DELETE FROM lotes_origenes WHERE idlote = %s", (id_lote,))
            for id_orig, _, _ in self.origenes_seleccionados:
                self.db.execute_non_query(
                    "INSERT IGNORE INTO lotes_origenes (idlote, idorigen) VALUES (%s, %s)",
                    (id_lote, id_orig)
                )
            # Mantener lotes.idorigen sincronizado con el primer origen por compatibilidad
            self.db.execute_non_query(
                "UPDATE lotes SET idorigen = %s WHERE id = %s",
                (self.origenes_seleccionados[0][0], id_lote)
            )
            messagebox.showinfo("Éxito", f"Orígenes del lote '{lote_cod}' actualizados correctamente ({len(self.origenes_seleccionados)} origen/es).")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron actualizar los orígenes del lote: {str(e)}")

    def _cargar_combo_envases(self):
        self.lista_envases = []
        try:
            query = "SELECT idenvase, envase, capacidad FROM envases ORDER BY envase ASC"
            resultados = self.db.execute_query(query)
            
            valores = []
            if resultados:
                for fila in resultados:
                    id_env, nombre, cap = fila
                    self.lista_envases.append((id_env, nombre, cap))
                    valores.append(f"{id_env} - {nombre} ({cap} kg)")
            
            # Verificación de existencia del widget para evitar errores
            if hasattr(self, 'cmb_envase'):
                if valores:
                    self.cmb_envase.configure(values=valores)
                    self.cmb_envase.set(valores[0])
                else:
                    self.cmb_envase.configure(values=["No hay envases cargados"])
                    self.cmb_envase.set("No hay envases cargados")
        except Exception as e:
            print(f"Error al cargar combo de envases: {e}")

    def _cargar_combo_productos(self):
        try:
            query = "SELECT producto FROM productos ORDER BY producto ASC"
            resultados = self.db.execute_query(query)
            
            valores = []
            if resultados:
                for fila in resultados:
                    valores.append(str(fila[0]))
            
            if valores:
                self.cmb_producto_bolson.configure(values=valores)
                self.cmb_producto_bolson.set(valores[0])
            else:
                self.cmb_producto_bolson.configure(values=["No hay productos"])
                self.cmb_producto_bolson.set("No hay productos")
        except Exception as e:
            print(f"Error al cargar combo de productos: {e}")

    def cargar_lotes_db(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        query = """
            SELECT lotes.id, lotes.fechainicio, lotes.lote, lotes.kgsingreso, 
                lotes.procesado, lotes.kgsprocesado, lotes.envasado, lotes.kgsenv,
                lotes.fechaprocesado, lotes.fechaenv
            FROM lotes
            WHERE lotes.activo = 1
            ORDER BY lotes.id DESC
        """
        resultados = self.db.execute_query(query)
        
        if resultados:
            for fila in resultados:
                id_lote = fila[0]
                f_inicio = fila[1]
                lote_cod = fila[2]
                kgs_in = fila[3]
                proc_status = "SI" if fila[4] == 1 else "NO"
                kgs_pr = fila[5]
                env_status = "SI" if fila[6] == 1 else "NO"
                kgs_env = fila[7]
                f_proc = fila[8]
                f_env = fila[9]
                
                t_hasta_procesado = "-"
                t_hasta_envasado = "-"
                
                if fila[4] == 1:
                    t_hasta_procesado = self._formatear_delta_tiempo(f_inicio, f_proc)
                    
                if fila[6] == 1:
                    t_hasta_envasado = self._formatear_delta_tiempo(f_proc, f_env)
                
                fecha_str = f_inicio.strftime('%d-%m-%Y %H:%M') if isinstance(f_inicio, datetime) else str(f_inicio)
                
                self.tree.insert("", "end", values=(
                    id_lote, fecha_str, lote_cod, kgs_in,  
                    proc_status, t_hasta_procesado, kgs_pr, 
                    env_status, t_hasta_envasado, kgs_env
                ))

    def _on_lote_seleccionado(self, event):
        seleccion = self.tree.selection()
        if not seleccion:
            return
            
        id_lote = self.tree.item(seleccion[0])["values"][0]
        
        query = """SELECT lote, kgsingreso, kgsprocesado, idcalidad, operarioproc, procesado, 
                        kgsenv, idenvase, operarioenv, envasado, idorigen, fechainicio, fechaprocesado, fechaenv,
                        cantenvases
                    FROM lotes WHERE id = %s AND activo = 1"""
        res = self.db.execute_query(query, (id_lote,))
        
        if res:
            (lote, kgs_in, kgs_pr, id_cal, op_pr, proc, kgs_en, id_en, op_en, env, 
            id_origen, f_inicio, f_proc, f_env, cant_envases) = res[0]
            
            lote = lote if lote is not None else ""
            kgs_in = kgs_in if kgs_in is not None else "0"
            kgs_pr = kgs_pr if kgs_pr is not None else ""

            ahora = datetime.now()
            f_in_dt = f_inicio if isinstance(f_inicio, datetime) else ahora
            f_pr_dt = f_proc if isinstance(f_proc, datetime) else ahora
            self.lote_seleccionado_fecha_inicio = f_in_dt

            self.ent_lote.delete(0, "end")
            self.ent_lote.insert(0, str(lote))
            
            # --- NUEVO: Carga automática de Lote MP y defaults de Envasado ---
            self.ent_lote_mp.delete(0, "end")
            self.ent_lote_mp.insert(0, str(lote))
            self._setear_defaults_envasado()
            
            self.ent_kgs_ingreso.configure(state="normal")
            self.ent_kgs_ingreso.delete(0, "end")
            self.ent_kgs_ingreso.insert(0, str(kgs_in))
            self.ent_kgs_ingreso.configure(state="readonly")

            # Cargar todos los orígenes agrarios asociados al lote
            origenes_lote = self._obtener_origenes_lote(id_lote)
            self.origenes_seleccionados = list(origenes_lote)
            self._refrescar_tree_origenes()

            # Posicionar el combo en el primer origen del lote
            primer_origen = origenes_lote[0][0] if origenes_lote else id_origen
            if primer_origen:
                for val in self.cmb_origen.cget("values"):
                    if val.startswith(f"{primer_origen} -"):
                        self.cmb_origen.set(val)
                        break
            
            self.ent_fecha_ingreso.delete(0, "end")
            self.ent_fecha_ingreso.insert(0, f_in_dt.strftime('%d-%m-%Y'))
            self.cmb_hora_ingreso.set(f_in_dt.strftime('%H'))
            self.cmb_min_ingreso.set(f_in_dt.strftime('%M'))
            
            self.ent_kgs_proc.delete(0, "end")
            self.ent_kgs_proc.insert(0, str(kgs_pr))
            
            self.ent_fecha_proc.delete(0, "end")
            self.ent_fecha_proc.insert(0, f_pr_dt.strftime('%d-%m-%Y'))
            self.cmb_hora_proc.set(f_pr_dt.strftime('%H'))
            self.cmb_min_proc.set(f_pr_dt.strftime('%M'))
            
            if proc == 1: self.chk_procesado.select()
            else: self.chk_procesado.deselect()

        self._cargar_detalle_lote(id_lote)
        self._cargar_bolsones_lote(id_lote)

    def _on_tab_change(self):
        seleccion = self.tree.selection()
        current_tab = self.tabs.get()
        if current_tab in ["2. Procesamiento", "3. Envasado"] and not seleccion:
            self.tabs.set("1. Cultivo / Ingreso")
            messagebox.showwarning("Atención", "Debe marcar un lote de la lista para registrar procesamiento o envasado.")

    def _guardar_nuevo_lote(self):
        lote_cod = self.ent_lote.get().strip()
        kgs = "0"

        # Si el usuario no agregó orígenes manualmente a la lista, tomamos el seleccionado en el combo
        origenes_ids = [o[0] for o in self.origenes_seleccionados]
        if not origenes_ids:
            try:
                id_orig_combo = int(self.cmb_origen.get().split(" - ")[0])
                origenes_ids = [id_orig_combo]
            except Exception:
                origenes_ids = []

        fecha_usr = self.ent_fecha_ingreso.get().strip()
        h_usr = self.cmb_hora_ingreso.get()
        m_usr = self.cmb_min_ingreso.get()
        
        if not lote_cod or not origenes_ids:
            messagebox.showwarning("Campos Incompletos", "Verifique el identificador del lote y agregue al menos un origen agrario.")
            return

        fecha_sql = self._convertir_a_sql(fecha_usr, h_usr, m_usr)
        if not fecha_sql:
            messagebox.showerror("Fecha Inválida", "La fecha ingresada no corresponde a un calendario válido.\nUse el formato: DD-MM-YYYY")
            return

        query_verificar = "SELECT id FROM lotes WHERE lote = %s AND activo = 1"
        if self.db.execute_query(query_verificar, (lote_cod,)):
            messagebox.showerror("Duplicado", f"El lote '{lote_cod}' ya se encuentra registrado y activo.")
            return

        try:
            query_insertar = "INSERT INTO lotes (lote, kgsingreso, fechainicio, idorigen) VALUES (%s, %s, %s, %s)"
            nuevo_id_lote = self.db.execute_insert_get_id(query_insertar, (lote_cod, int(kgs), fecha_sql, origenes_ids[0]))

            if nuevo_id_lote:
                for id_orig in origenes_ids:
                    self.db.execute_non_query(
                        "INSERT IGNORE INTO lotes_origenes (idlote, idorigen) VALUES (%s, %s)",
                        (nuevo_id_lote, id_orig)
                    )
            
            self.cargar_lotes_db()
            self.ent_lote.delete(0, "end")
            self._limpiar_origenes_lista()
            
            self.ent_kgs_ingreso.configure(state="normal")
            self.ent_kgs_ingreso.delete(0, "end")
            self.ent_kgs_ingreso.configure(state="readonly")
            
            self._setear_tiempos_actuales()
            messagebox.showinfo("Éxito", f"Lote '{lote_cod}' dado de alta exitosamente con {len(origenes_ids)} origen/es.")
            
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el lote: {str(e)}")

    def _eliminar_lote(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Debe seleccionar un lote de la grilla para eliminarlo.")
            return

        id_lote = self.tree.item(seleccion[0])["values"][0]
        lote_num = self.tree.item(seleccion[0])["values"][2]

        pregunta = messagebox.askyesno(
            "Confirmar Baja", 
            f"¿Está seguro de que desea eliminar el Lote N° {lote_num}?\n\nEsta acción quitará el lote del sistema de forma lógica.",
            icon='warning'
        )

        if pregunta:
            try:
                query_update = "UPDATE lotes SET activo = 0 WHERE id = %s"
                self.db.execute_non_query(query_update, (id_lote,))
                
                self.cargar_lotes_db()
                self.ent_lote.delete(0, "end")
                
                self.ent_kgs_ingreso.configure(state="normal")
                self.ent_kgs_ingreso.delete(0, "end")
                self.ent_kgs_ingreso.configure(state="readonly")
                
                self.ent_kgs_proc.delete(0, "end")
                self.chk_procesado.deselect()
                
                for item in self.tree_detalle.get_children():
                    self.tree_detalle.delete(item)

                self.lote_seleccionado_fecha_inicio = None
                self.lote_seleccionado_pesajes_str = ""
                self._limpiar_origenes_lista()
                self._setear_tiempos_actuales()
                messagebox.showinfo("Éxito", f"El lote '{lote_num}' ha sido eliminado del sistema.")
            except Exception as e:
                messagebox.showerror("Error", f"No se pudo completar la operación: {str(e)}")

    def _guardar_procesado(self):
        seleccion = self.tree.selection()
        if not seleccion: return
            
        id_lote = self.tree.item(seleccion[0])["values"][0]
        kgs_proc = self.ent_kgs_proc.get().strip()
        is_proc = 1 if self.chk_procesado.get() == 1 else 0
        
        fecha_usr = self.ent_fecha_proc.get().strip()
        h_usr = self.cmb_hora_proc.get()
        m_usr = self.cmb_min_proc.get()
        
        if not kgs_proc.isdigit():
            messagebox.showwarning("Datos Inválidos", "Ingrese un valor numérico para los kilogramos.")
            return

        fecha_sql = self._convertir_a_sql(fecha_usr, h_usr, m_usr)
        if not fecha_sql:
            messagebox.showerror("Fecha Inválida", "Verifique que la fecha tenga el formato DD-MM-YYYY.")
            return

        query = """UPDATE lotes SET kgsprocesado = %s, fechaprocesado = %s, 
                operarioproc = 101, idcalidad = 1, procesado = %s WHERE id = %s"""
        self.db.execute_non_query(query, (int(kgs_proc), fecha_sql, is_proc, id_lote))
        
        self.cargar_lotes_db()
        messagebox.showinfo("Éxito", "Etapa de procesamiento guardada correctamente.")

    def _imprimir_detalle_lote(self):
        from ticket_generator import generar_detalle_lote_a4_pdf, abrir_e_imprimir_pdf
        
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Impresión", "Por favor, seleccione un lote de la grilla superior para imprimir su detalle.")
            return
            
        id_lote = self.tree.item(seleccion[0])["values"][0]
        
        # Consulta con JOIN a Loteagrario y Chacras
        query_lote = """
            SELECT 
                l.lote, 
                l.fechainicio, 
                l.fechaprocesado, 
                l.kgsingreso, 
                l.kgsenv, 
                l.procesado,
                l.idorigen, 
                lo.loteagrario,
                c.chacra
            FROM lotes l
            LEFT JOIN Loteagrario lo ON l.idorigen = lo.id
            LEFT JOIN chacras c ON lo.idchacra = c.idchacra
            WHERE l.id = %s
        """
        res_lote = self.db.execute_query(query_lote, (id_lote,))
        if not res_lote:
            messagebox.showerror("Error", "No se pudieron recuperar los datos del lote seleccionado.")
            return

        lote_num, f_inicio, f_proc, kgs_verde, kgs_env, es_proc, id_origen, nombre_loteagrario, nombre_chacra = res_lote[0]

        # Obtener todos los orígenes asociados al lote
        origenes_lote = self._obtener_origenes_lote(id_lote)
        origen_completo = self._formatear_origenes_texto(origenes_lote)
        id_origen_display = origenes_lote[0][0] if len(origenes_lote) == 1 else ""

        f_inicio_str = f_inicio.strftime('%d-%m-%Y %H:%M') if isinstance(f_inicio, datetime) else str(f_inicio or '-')
        f_proc_str = f_proc.strftime('%d-%m-%Y %H:%M') if (es_proc == 1 and isinstance(f_proc, datetime)) else "PENDIENTE"

        # Obtener pesajes
        query_pesajes = "SELECT idpesaje, kgs, origen FROM detalle_lote WHERE idlote = %s ORDER BY iddetalle ASC"
        res_pesajes = self.db.execute_query(query_pesajes, (id_lote,))
        lista_pesajes = []
        if res_pesajes:
            for row in res_pesajes:
                lista_pesajes.append({
                    'idpesaje': row[0],
                    'kgs': row[1] or 0,
                    'origen': row[2] or '-'
                })

        # Obtener bolsones
        query_bolsones = "SELECT num_bolson, producto, turno, kgs FROM bolsones WHERE idlote = %s ORDER BY num_bolson ASC"
        res_bolsones = self.db.execute_query(query_bolsones, (id_lote,))
        lista_bolsones = []
        if res_bolsones:
            for row in res_bolsones:
                lista_bolsones.append({
                    'num': row[0],
                    'prod': row[1] or '-',
                    'turno': row[2] or '-',
                    'kg': row[3] or 0
                })

        datos_reporte = {
            'lote': lote_num,
            'f_inicio': f_inicio_str,
            'f_proc': f_proc_str,
            'id_origen': id_origen_display,
            'nombre_origen': origen_completo,
            'es_proc': es_proc,
            'kgs_ingreso': kgs_verde or 0,
            'kgs_env': kgs_env or 0,
            'pesajes': lista_pesajes,
            'bolsones': lista_bolsones
        }

        try:
            filename = f"detalle_lote_{lote_num}.pdf"
            ruta_pdf = generar_detalle_lote_a4_pdf(datos_reporte, filename=filename)
            abrir_e_imprimir_pdf(ruta_pdf)
        except Exception as e:
            messagebox.showerror("Error al Generar PDF", f"Ocurrió un problema al generar el documento: {str(e)}")

    def _cargar_detalle_lote(self, id_lote):
        for item in self.tree_detalle.get_children():
            self.tree_detalle.delete(item)

        query = """
            SELECT iddetalle, idpesaje, kgs, origen 
            FROM detalle_lote 
            WHERE idlote = %s 
            ORDER BY iddetalle DESC
        """
        resultados = self.db.execute_query(query, (id_lote,))
        ids_pesajes = []
        if resultados:
            for fila in resultados:
                self.tree_detalle.insert("", "end", values=fila)
                if fila[1] is not None:
                    ids_pesajes.append(fila[1])

        self.lote_seleccionado_pesajes_str = ", ".join(str(p) for p in sorted(set(ids_pesajes)))
        if hasattr(self, 'ent_pesajes_bolson'):
            self.ent_pesajes_bolson.delete(0, "end")
            self.ent_pesajes_bolson.insert(0, self.lote_seleccionado_pesajes_str)

    def _quitar_pesaje_lote(self):
        seleccion_lote = self.tree.selection()
        seleccion_det = self.tree_detalle.selection()
        
        if not seleccion_lote or not seleccion_det:
            messagebox.showwarning("Atención", "Seleccione un lote y luego el pesaje que desea quitar del mismo.")
            return

        id_lote = self.tree.item(seleccion_lote[0])["values"][0]
        id_detalle = self.tree_detalle.item(seleccion_det[0])["values"][0]
        id_pesaje = self.tree_detalle.item(seleccion_det[0])["values"][1]

        if messagebox.askyesno("Confirmar", f"¿Desea desvincular el pesaje ID {id_pesaje} de este lote?"):
            query = "DELETE FROM detalle_lote WHERE iddetalle = %s"
            self.db.execute_non_query(query, (id_detalle,))
            
            self._on_pesajes_actualizados(id_lote)
            messagebox.showinfo("Éxito", "Pesaje desvinculado correctamente.")

    def _abrir_selector_pesajes(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Debe seleccionar un lote en la grilla izquierda para poder asignarle pesajes.")
            return
            
        id_lote = self.tree.item(seleccion[0])["values"][0]
        num_lote = self.tree.item(seleccion[0])["values"][2]
        
        SelectorPesajesModal(self, id_lote, num_lote, self.db, callback_on_success=lambda: self._on_pesajes_actualizados(id_lote))
    
    def _on_pesajes_actualizados(self, id_lote):
        self._cargar_detalle_lote(id_lote)
        self._recalcular_kilos_lote(id_lote)

    def _recalcular_kilos_lote(self, id_lote):
        query_sum = "SELECT SUM(kgs) FROM detalle_lote WHERE idlote = %s"
        res = self.db.execute_query(query_sum, (id_lote,))
        total_kgs = res[0][0] if res and res[0][0] is not None else 0

        query_update = "UPDATE lotes SET kgsingreso = %s WHERE id = %s"
        self.db.execute_non_query(query_update, (total_kgs, id_lote))

        self.cargar_lotes_db()

        self.ent_kgs_ingreso.configure(state="normal")
        self.ent_kgs_ingreso.delete(0, "end")
        self.ent_kgs_ingreso.insert(0, str(total_kgs))
        self.ent_kgs_ingreso.configure(state="readonly")

    def _crear_formulario_envasado(self):
        frame_inputs = ctk.CTkFrame(self.tab_envasado, fg_color="transparent")
        frame_inputs.pack(fill="x", padx=10, pady=(4, 2))

        # Fila 0: Datos principales + Remito
        row0 = ctk.CTkFrame(frame_inputs, fg_color="transparent")
        row0.pack(fill="x", pady=2)

        ctk.CTkLabel(row0, text="Nº Bolsón:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_num_bolson = ctk.CTkEntry(row0, width=65, height=28)
        self.ent_num_bolson.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row0, text="Producto:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.cmb_producto_bolson = ctk.CTkComboBox(row0, values=[], width=135, height=28)
        self.cmb_producto_bolson.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row0, text="Lote MP:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_lote_mp = ctk.CTkEntry(row0, width=85, height=28)
        self.ent_lote_mp.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row0, text="KG:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_kg_bolson = ctk.CTkEntry(row0, width=70, height=28)
        self.ent_kg_bolson.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row0, text="Turno:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.cmb_turno = ctk.CTkComboBox(row0, values=["DÍA", "NOCHE"], width=85, height=28)
        self.cmb_turno.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row0, text="Remito:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_remito = ctk.CTkEntry(row0, width=115, height=28, placeholder_text="Nº Comprobante")
        self.ent_remito.pack(side="left", padx=(2, 4))

        # Fila 1: Conservadora, Responsable, Tiempo Conservadora y Fecha/Hora Envasado
        row1 = ctk.CTkFrame(frame_inputs, fg_color="transparent")
        row1.pack(fill="x", pady=2)

        ctk.CTkLabel(row1, text="Conservadora:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_conservadora = ctk.CTkEntry(row1, width=65, height=28)
        self.ent_conservadora.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row1, text="Responsable:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_responsable = ctk.CTkEntry(row1, width=135, height=28)
        self.ent_responsable.pack(side="left", padx=(2, 8))

        ctk.CTkLabel(row1, text="T. Conserva:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_tiempo_conserva = ctk.CTkEntry(row1, width=95, height=28, placeholder_text="Ej: 1d 2h 30m")
        self.ent_tiempo_conserva.pack(side="left", padx=(2, 10))

        ctk.CTkLabel(row1, text="F. Envasado:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_fecha_env = ctk.CTkEntry(row1, width=88, height=28, font=("Arial", 12), placeholder_text="DD-MM-YYYY")
        self.ent_fecha_env.pack(side="left", padx=2)

        ctk.CTkLabel(row1, text="Hora:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_hora_env = ctk.CTkComboBox(row1, values=self.horas_validas, width=60, height=28, state="readonly")
        self.cmb_hora_env.pack(side="left", padx=2)

        ctk.CTkLabel(row1, text="Min:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_min_env = ctk.CTkComboBox(row1, values=self.minutos_validas, width=60, height=28, state="readonly")
        self.cmb_min_env.pack(side="left", padx=2)

        # Fila 2: Fecha/Hora Pesaje y Fecha/Hora Marchitado
        row2 = ctk.CTkFrame(frame_inputs, fg_color="transparent")
        row2.pack(fill="x", pady=2)

        ctk.CTkLabel(row2, text="F/H Pesaje:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_fecha_pesaje = ctk.CTkEntry(row2, width=88, height=28, font=("Arial", 12), placeholder_text="DD-MM-YYYY")
        self.ent_fecha_pesaje.pack(side="left", padx=2)

        ctk.CTkLabel(row2, text="Hora:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_hora_pesaje = ctk.CTkComboBox(row2, values=self.horas_validas, width=60, height=28, state="readonly")
        self.cmb_hora_pesaje.pack(side="left", padx=2)

        ctk.CTkLabel(row2, text="Min:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_min_pesaje = ctk.CTkComboBox(row2, values=self.minutos_validas, width=60, height=28, state="readonly")
        self.cmb_min_pesaje.pack(side="left", padx=(2, 16))

        ctk.CTkLabel(row2, text="F/H Marchitado:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 2))
        self.ent_fecha_marchitado = ctk.CTkEntry(row2, width=88, height=28, font=("Arial", 12), placeholder_text="DD-MM-YYYY")
        self.ent_fecha_marchitado.pack(side="left", padx=2)

        ctk.CTkLabel(row2, text="Hora:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_hora_marchitado = ctk.CTkComboBox(row2, values=self.horas_validas, width=60, height=28, state="readonly")
        self.cmb_hora_marchitado.pack(side="left", padx=2)

        ctk.CTkLabel(row2, text="Min:", font=("Arial", 12, "bold")).pack(side="left", padx=(4, 2))
        self.cmb_min_marchitado = ctk.CTkComboBox(row2, values=self.minutos_validas, width=60, height=28, state="readonly")
        self.cmb_min_marchitado.pack(side="left", padx=2)

        # Fila 3: Pesajes del lote + Trazabilidad / Observaciones + Botón Agregar
        row3 = ctk.CTkFrame(frame_inputs, fg_color="transparent")
        row3.pack(fill="x", pady=2)

        ctk.CTkLabel(row3, text="Pesajes:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 4))
        self.ent_pesajes_bolson = ctk.CTkEntry(row3, width=215, height=28, placeholder_text="Nº pesajes (ej: 694, 695)")
        self.ent_pesajes_bolson.pack(side="left", padx=(2, 12))

        ctk.CTkLabel(row3, text="Trazabilidad / Obs.:", font=("Arial", 12, "bold")).pack(side="left", padx=(2, 4))
        self.ent_observaciones = ctk.CTkEntry(row3, height=28, placeholder_text="Datos de trazabilidad / observaciones (máx. 100 caracteres)")
        self.ent_observaciones.pack(side="left", fill="x", expand=True, padx=(2, 10))

        self.btn_agregar_bolson = ctk.CTkButton(
            row3, text="➕ Agregar Bolsón", fg_color="#8cb04e", hover_color="#769641", text_color="black",
            font=("Arial", 12, "bold"), height=30, width=155, command=self._guardar_bolson_individual
        )
        self.btn_agregar_bolson.pack(side="right", padx=(4, 2))

        frame_tabla_bolsones = ctk.CTkFrame(self.tab_envasado, fg_color="transparent")
        frame_tabla_bolsones.pack(fill="both", expand=True, padx=10, pady=(2, 4))
        frame_tabla_bolsones.rowconfigure(0, weight=1)
        frame_tabla_bolsones.columnconfigure(0, weight=1)

        cols = (
            "num", "remito", "fecha", "prod", "mp", "cons", "turno", "kg",
            "resp", "f_pesaje", "f_marchitado", "t_conserva", "pesajes", "obs", "tiempo"
        )
        self.tree_bolsones = ttk.Treeview(frame_tabla_bolsones, columns=cols, show="headings", height=4)
        
        self.tree_bolsones.heading("num", text="Nº Bolsón")
        self.tree_bolsones.heading("remito", text="Remito")
        self.tree_bolsones.heading("fecha", text="Fecha / Hora")
        self.tree_bolsones.heading("prod", text="Producto")
        self.tree_bolsones.heading("mp", text="Lote MP")
        self.tree_bolsones.heading("cons", text="Conservadora")
        self.tree_bolsones.heading("turno", text="Turno")
        self.tree_bolsones.heading("kg", text="KGs")
        self.tree_bolsones.heading("resp", text="Responsable")
        self.tree_bolsones.heading("f_pesaje", text="F/H Pesaje")
        self.tree_bolsones.heading("f_marchitado", text="F/H Marchitado")
        self.tree_bolsones.heading("t_conserva", text="T. Conserva")
        self.tree_bolsones.heading("pesajes", text="Pesajes")
        self.tree_bolsones.heading("obs", text="Observaciones")
        self.tree_bolsones.heading("tiempo", text="Tiempo Env.")

        self.tree_bolsones.column("num", anchor="center", width=70, stretch=False)
        self.tree_bolsones.column("remito", anchor="center", width=90, stretch=False)
        self.tree_bolsones.column("fecha", anchor="center", width=115, stretch=False)
        self.tree_bolsones.column("prod", anchor="center", width=95, stretch=False)
        self.tree_bolsones.column("mp", anchor="center", width=75, stretch=False)
        self.tree_bolsones.column("cons", anchor="center", width=85, stretch=False)
        self.tree_bolsones.column("turno", anchor="center", width=65, stretch=False)
        self.tree_bolsones.column("kg", anchor="center", width=65, stretch=False)
        self.tree_bolsones.column("resp", anchor="center", width=95, stretch=False)
        self.tree_bolsones.column("f_pesaje", anchor="center", width=115, stretch=False)
        self.tree_bolsones.column("f_marchitado", anchor="center", width=115, stretch=False)
        self.tree_bolsones.column("t_conserva", anchor="center", width=90, stretch=False)
        self.tree_bolsones.column("pesajes", anchor="w", width=130, stretch=False)
        self.tree_bolsones.column("obs", anchor="w", width=170, stretch=True)
        self.tree_bolsones.column("tiempo", anchor="center", width=85, stretch=False)

        scroll_y_bol = ttk.Scrollbar(frame_tabla_bolsones, orient="vertical", command=self.tree_bolsones.yview)
        scroll_x_bol = ttk.Scrollbar(frame_tabla_bolsones, orient="horizontal", command=self.tree_bolsones.xview)
        self.tree_bolsones.configure(yscrollcommand=scroll_y_bol.set, xscrollcommand=scroll_x_bol.set)

        self.tree_bolsones.grid(row=0, column=0, sticky="nsew")
        scroll_y_bol.grid(row=0, column=1, sticky="ns")
        scroll_x_bol.grid(row=1, column=0, sticky="ew")

    def _guardar_bolson_individual(self):
        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Debe seleccionar un lote primero.")
            return

        id_lote = self.tree.item(seleccion[0])["values"][0]
        num_bolson = self.ent_num_bolson.get().strip()
        producto = self.cmb_producto_bolson.get()
        lote_mp = self.ent_lote_mp.get().strip()
        kgs_str = self.ent_kg_bolson.get().strip()
        conservadora_str = self.ent_conservadora.get().strip()
        turno = self.cmb_turno.get()
        responsable = self.ent_responsable.get().strip()
        remito = self.ent_remito.get().strip()
        tiempo_conserva = self.ent_tiempo_conserva.get().strip()
        pesajes_bolson = self.ent_pesajes_bolson.get().strip()
        observaciones = self.ent_observaciones.get().strip()

        fecha_usr = self.ent_fecha_env.get().strip()
        h_usr = self.cmb_hora_env.get()
        m_usr = self.cmb_min_env.get()

        fecha_pes_usr = self.ent_fecha_pesaje.get().strip()
        h_pes_usr = self.cmb_hora_pesaje.get()
        m_pes_usr = self.cmb_min_pesaje.get()

        fecha_mar_usr = self.ent_fecha_marchitado.get().strip()
        h_mar_usr = self.cmb_hora_marchitado.get()
        m_mar_usr = self.cmb_min_marchitado.get()

        if not (num_bolson and kgs_str):
            messagebox.showwarning("Datos Faltantes", "Ingrese al menos el número de bolsón y los KGs.")
            return

        if not num_bolson.isdigit():
            messagebox.showwarning("Datos Inválidos", "El número de bolsón debe ser un número entero.")
            return

        try:
            kgs = float(kgs_str.replace(",", "."))
        except ValueError:
            messagebox.showwarning("Datos Inválidos", "El peso en KG debe ser un número entero o decimal válido.")
            return

        if conservadora_str:
            if not conservadora_str.isdigit():
                messagebox.showwarning("Datos Inválidos", "La conservadora debe ser un número entero.")
                return
            conservadora = int(conservadora_str)
        else:
            conservadora = None

        if len(remito) > 20:
            messagebox.showwarning("Datos Inválidos", "El número de remito/comprobante no puede superar los 20 caracteres.")
            return

        if len(tiempo_conserva) > 30:
            messagebox.showwarning("Datos Inválidos", "El tiempo en conservadora no puede superar los 30 caracteres.")
            return

        if len(observaciones) > 100:
            messagebox.showwarning("Datos Inválidos", "Las observaciones de trazabilidad no pueden superar los 100 caracteres.")
            return

        if len(pesajes_bolson) > 150:
            messagebox.showwarning("Datos Inválidos", "El campo de pesajes no puede superar los 150 caracteres.")
            return

        fecha_sql = self._convertir_a_sql(fecha_usr, h_usr, m_usr)
        if not fecha_sql:
            messagebox.showerror("Fecha Inválida", "Verifique que la fecha de envasado tenga el formato DD-MM-YYYY válido.")
            return

        if fecha_pes_usr:
            fecha_pesaje_sql = self._convertir_a_sql(fecha_pes_usr, h_pes_usr, m_pes_usr)
            if not fecha_pesaje_sql:
                messagebox.showerror("Fecha Inválida", "Verifique que la fecha de pesaje tenga el formato DD-MM-YYYY válido.")
                return
        else:
            fecha_pesaje_sql = None

        if fecha_mar_usr:
            fecha_marchitado_sql = self._convertir_a_sql(fecha_mar_usr, h_mar_usr, m_mar_usr)
            if not fecha_marchitado_sql:
                messagebox.showerror("Fecha Inválida", "Verifique que la fecha de marchitado tenga el formato DD-MM-YYYY válido.")
                return
        else:
            fecha_marchitado_sql = None

        query = """
            INSERT INTO bolsones (
                idlote, num_bolson, fecha_hora, producto, lote_mp, conservadora,
                turno, kgs, responsable, remito, fechahorapesaje,
                fechahoramarchitado, tiempoconserva, observaciones, pesajes
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        try:
            self.db.execute_non_query(
                query,
                (
                    id_lote, int(num_bolson), fecha_sql, producto, lote_mp, conservadora,
                    turno, kgs, responsable, remito or None, fecha_pesaje_sql,
                    fecha_marchitado_sql, tiempo_conserva or None, observaciones or None,
                    pesajes_bolson or None
                )
            )
            self._cargar_bolsones_lote(id_lote)
            self._recalcular_kilos_envasados(id_lote)
            self._limpiar_formulario_envasado()
        except Exception as e:
            messagebox.showerror("Error al Guardar", f"No se pudo guardar el bolsón: {str(e)}")

    def _cargar_bolsones_lote(self, id_lote):
        for item in self.tree_bolsones.get_children():
            self.tree_bolsones.delete(item)

        query = """
            SELECT b.num_bolson, b.remito, b.producto, b.lote_mp, b.conservadora, 
                   b.turno, b.kgs, b.responsable, b.fecha_hora, l.fechaprocesado,
                   b.fechahorapesaje, b.fechahoramarchitado, b.tiempoconserva,
                   b.pesajes, b.observaciones
            FROM bolsones b
            JOIN lotes l ON b.idlote = l.id
            WHERE b.idlote = %s 
            ORDER BY b.num_bolson ASC
        """
        res = self.db.execute_query(query, (id_lote,))
        if res:
            for fila in res:
                tiempo_env = self._formatear_delta_tiempo(fila[9], fila[8])
                f_env = fila[8]
                f_env_str = f_env.strftime('%d-%m-%Y %H:%M') if isinstance(f_env, datetime) else str(f_env or '-')
                f_pes = fila[10]
                f_pes_str = f_pes.strftime('%d-%m-%Y %H:%M') if isinstance(f_pes, datetime) else str(f_pes or '-')
                f_mar = fila[11]
                f_mar_str = f_mar.strftime('%d-%m-%Y %H:%M') if isinstance(f_mar, datetime) else str(f_mar or '-')
                valores = (
                    fila[0],
                    fila[1] or '-',
                    f_env_str,
                    fila[2] or '-',
                    fila[3] or '-',
                    fila[4] if fila[4] is not None else '-',
                    fila[5] or '-',
                    fila[6],
                    fila[7] or '-',
                    f_pes_str,
                    f_mar_str,
                    fila[12] or '-',
                    fila[13] or '-',
                    fila[14] or '-',
                    tiempo_env
                )
                self.tree_bolsones.insert("", "end", values=valores)

    def _recalcular_kilos_envasados(self, id_lote):
        query = "SELECT SUM(kgs), COUNT(id) FROM bolsones WHERE idlote = %s"
        res = self.db.execute_query(query, (id_lote,))
        if res and res[0][0] is not None:
            total_kgs, total_cant = res[0]
            query_update = "UPDATE lotes SET kgsenv = %s, cantenvases = %s, envasado = 1 WHERE id = %s"
            self.db.execute_non_query(query_update, (total_kgs, total_cant, id_lote))
            self.cargar_lotes_db()
            for item in self.tree.get_children():
                if str(self.tree.item(item)["values"][0]) == str(id_lote):
                    self.tree.selection_set(item)
                    break

    def _exportar_excel_ultimos_lotes(self):
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill
            from openpyxl.utils import get_column_letter
            from tkinter import filedialog
            import os
        except ImportError:
            messagebox.showerror("Error", "Falta la librería openpyxl para exportar a Excel. Consulte al administrador.")
            return
            
        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Archivos de Excel", "*.xlsx"), ("Todos los archivos", "*.*")],
            title="Guardar reporte de lotes como...",
            initialfile="Ultimos_10_Lotes.xlsx"
        )
        if not filepath:
            return

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Últimos Lotes"

        font_header = Font(bold=True, color="FFFFFF")
        fill_header = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        font_sub = Font(bold=True, color="000000")
        fill_sub1 = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        fill_sub2 = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        
        query_lotes = """
            SELECT 
                l.id, l.lote, l.fechainicio, l.fechaprocesado, l.kgsingreso, 
                l.kgsenv, l.procesado, lo.loteagrario, c.chacra
            FROM lotes l
            LEFT JOIN Loteagrario lo ON l.idorigen = lo.id
            LEFT JOIN chacras c ON lo.idchacra = c.idchacra
            WHERE l.activo = 1
            ORDER BY l.id DESC
            LIMIT 10
        """
        res_lotes = self.db.execute_query(query_lotes)
        
        if not res_lotes:
            messagebox.showinfo("Información", "No hay lotes para exportar.")
            return

        current_row = 1
        
        for lote_info in res_lotes:
            id_lote, lote_num, f_inicio, f_proc, kgs_verde, kgs_env, es_proc, nombre_loteagrario, nombre_chacra = lote_info
            origen_completo = self._formatear_origenes_texto(self._obtener_origenes_lote(id_lote))
                
            f_inicio_str = f_inicio.strftime('%d-%m-%Y %H:%M') if isinstance(f_inicio, datetime) else str(f_inicio or '-')
            f_proc_str = f_proc.strftime('%d-%m-%Y %H:%M') if (es_proc == 1 and isinstance(f_proc, datetime)) else "PENDIENTE"
            
            ws.cell(row=current_row, column=1, value=f"LOTE: {lote_num}").font = font_header
            ws.cell(row=current_row, column=1).fill = fill_header
            ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=10)
            current_row += 1
            
            ws.append(["Fecha Inicio:", f_inicio_str, "Kgs Ingreso:", kgs_verde or 0, "Origen:", origen_completo])
            current_row += 1
            ws.append(["Fecha Proc.:", f_proc_str, "Kgs Envasado:", kgs_env or 0, "Procesado:", "SI" if es_proc == 1 else "NO"])
            current_row += 2
            
            query_pesajes = "SELECT idpesaje, kgs, origen FROM detalle_lote WHERE idlote = %s ORDER BY iddetalle ASC"
            res_pesajes = self.db.execute_query(query_pesajes, (id_lote,))
            if res_pesajes:
                ws.append(["--- PESAJES ASIGNADOS ---"])
                ws.cell(row=current_row, column=1).font = font_sub
                current_row += 1
                
                encabezados_p = ["ID Pesaje", "Kgs", "Origen"]
                ws.append(encabezados_p)
                for col_idx in range(1, len(encabezados_p) + 1):
                    ws.cell(row=current_row, column=col_idx).font = font_sub
                    ws.cell(row=current_row, column=col_idx).fill = fill_sub1
                current_row += 1
                
                for p in res_pesajes:
                    ws.append([p[0], p[1], p[2]])
                    current_row += 1
                current_row += 1
                
            query_bolsones = """
                SELECT num_bolson, remito, producto, turno, kgs,
                       fechahorapesaje, fechahoramarchitado, tiempoconserva, pesajes, observaciones
                FROM bolsones
                WHERE idlote = %s
                ORDER BY num_bolson ASC
            """
            res_bolsones = self.db.execute_query(query_bolsones, (id_lote,))
            if res_bolsones:
                ws.append(["--- BOLSONES ENVASADOS ---"])
                ws.cell(row=current_row, column=1).font = font_sub
                current_row += 1
                
                encabezados_b = [
                    "Nº Bolsón", "Remito", "Producto", "Turno", "Kgs",
                    "F/H Pesaje", "F/H Marchitado", "T. Conserva", "Pesajes", "Observaciones"
                ]
                ws.append(encabezados_b)
                for col_idx in range(1, len(encabezados_b) + 1):
                    ws.cell(row=current_row, column=col_idx).font = font_sub
                    ws.cell(row=current_row, column=col_idx).fill = fill_sub2
                current_row += 1
                
                for b in res_bolsones:
                    f_pes_str = b[5].strftime('%d-%m-%Y %H:%M') if isinstance(b[5], datetime) else str(b[5] or '-')
                    f_mar_str = b[6].strftime('%d-%m-%Y %H:%M') if isinstance(b[6], datetime) else str(b[6] or '-')
                    ws.append([
                        b[0], b[1] or '-', b[2] or '-', b[3] or '-', b[4] or 0,
                        f_pes_str, f_mar_str, b[7] or '-', b[8] or '-', b[9] or '-'
                    ])
                    current_row += 1
                current_row += 1
                
            current_row += 2 
            
        for col in ws.columns:
            max_length = 0
            column_letter = get_column_letter(col[0].column)
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(cell.value)
                except:
                    pass
            adjusted_width = (max_length + 2)
            ws.column_dimensions[column_letter].width = adjusted_width

        try:
            wb.save(filepath)
            messagebox.showinfo("Éxito", f"Reporte exportado correctamente a:\n{filepath}")
            try:
                os.startfile(filepath)
            except AttributeError:
                pass
        except Exception as e:
            messagebox.showerror("Error al guardar", f"No se pudo guardar el archivo Excel: {str(e)}\nAsegúrese de que el archivo no esté abierto en otro programa.")

    def _exportar_excel_lote_seleccionado(self):
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
            from tkinter import filedialog
            import os
        except ImportError:
            messagebox.showerror("Error", "Falta la librería openpyxl para exportar a Excel.")
            return

        seleccion = self.tree.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Por favor, seleccione un lote de la grilla superior para exportar su detalle a Excel.")
            return
            
        id_lote = self.tree.item(seleccion[0])["values"][0]
        
        # Consulta datos completos del lote
        query_lote = """
            SELECT 
                l.id, l.lote, l.fechainicio, l.fechaprocesado, l.kgsingreso, 
                l.kgsprocesado, l.kgsenv, l.procesado, l.envasado,
                lo.loteagrario, c.chacra
            FROM lotes l
            LEFT JOIN Loteagrario lo ON l.idorigen = lo.id
            LEFT JOIN chacras c ON lo.idchacra = c.idchacra
            WHERE l.id = %s
        """
        res_lote = self.db.execute_query(query_lote, (id_lote,))
        if not res_lote:
            messagebox.showerror("Error", "No se encontraron los datos del lote seleccionado.")
            return

        (id_l, lote_num, f_inicio, f_proc, kgs_verde, kgs_proc, 
         kgs_env, es_proc, es_env, nombre_loteagrario, nombre_chacra) = res_lote[0]

        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Archivos de Excel", "*.xlsx"), ("Todos los archivos", "*.*")],
            title=f"Guardar detalle del Lote {lote_num} como...",
            initialfile=f"Detalle_Lote_{lote_num}.xlsx"
        )
        if not filepath:
            return

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Lote {lote_num}"

        # Estilos
        font_titulo = Font(name="Arial", size=14, bold=True, color="FFFFFF")
        fill_titulo = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
        
        font_sec = Font(name="Arial", size=11, bold=True, color="FFFFFF")
        fill_sec_pesajes = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
        fill_sec_bolsones = PatternFill(start_color="385723", end_color="385723", fill_type="solid")
        
        font_sub = Font(name="Arial", size=10, bold=True, color="000000")
        fill_sub_pesajes = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        fill_sub_bolsones = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        
        font_bold = Font(name="Arial", size=10, bold=True)
        font_regular = Font(name="Arial", size=10)

        # Orígenes agrarios del lote
        origen_completo = self._formatear_origenes_texto(self._obtener_origenes_lote(id_lote))

        f_inicio_str = f_inicio.strftime('%d-%m-%Y %H:%M') if isinstance(f_inicio, datetime) else str(f_inicio or '-')
        f_proc_str = f_proc.strftime('%d-%m-%Y %H:%M') if (es_proc == 1 and isinstance(f_proc, datetime)) else ("PENDIENTE" if not f_proc else str(f_proc))
        
        tiempo_proc = self._formatear_delta_tiempo(f_inicio, f_proc) if es_proc == 1 else "-"

        # 1. ENCABEZADO DEL LOTE
        ws.cell(row=1, column=1, value=f"REPORTE DETALLADO - LOTE Nº {lote_num}").font = font_titulo
        ws.cell(row=1, column=1).fill = fill_titulo
        ws.cell(row=1, column=1).alignment = Alignment(horizontal="center", vertical="center")
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=8)
        ws.row_dimensions[1].height = 28

        # Fila datos
        ws.append([])
        ws.append(["Fecha Inicio:", f_inicio_str, "Kgs Ingreso (Verde):", kgs_verde or 0, "Origen Agrario:", origen_completo, "", ""])
        ws.append(["Fecha Procesado:", f_proc_str, "Kgs Procesados:", kgs_proc or 0, "¿Procesado?:", "SÍ" if es_proc == 1 else "NO", "Tiempo Proc.:", tiempo_proc])
        ws.append(["Kgs Envasados:", kgs_env or 0, "¿Envasado?:", "SÍ" if es_env == 1 else "NO", "", "", "", ""])

        for r in range(3, 6):
            for c in range(1, 9):
                cell = ws.cell(row=r, column=c)
                if c in (1, 3, 5, 7):
                    cell.font = font_bold
                else:
                    cell.font = font_regular

        current_row = 7

        # 2. SECCIÓN PESAJES
        query_pesajes = "SELECT idpesaje, kgs, fecha, origen FROM detalle_lote WHERE idlote = %s ORDER BY iddetalle ASC"
        res_pesajes = self.db.execute_query(query_pesajes, (id_lote,))

        ws.cell(row=current_row, column=1, value="1. DETALLE DE PESAJES ASOCIADOS (MATERIA PRIMA)").font = font_sec
        ws.cell(row=current_row, column=1).fill = fill_sec_pesajes
        ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=8)
        current_row += 1

        encabezados_p = ["ID Pesaje", "Kilogramos", "Fecha / Hora", "Origen"]
        ws.append(encabezados_p)
        for col_idx in range(1, 5):
            ws.cell(row=current_row, column=col_idx).font = font_sub
            ws.cell(row=current_row, column=col_idx).fill = fill_sub_pesajes
        current_row += 1

        total_pesajes_kgs = 0
        if res_pesajes:
            for p in res_pesajes:
                f_p_str = p[2].strftime('%d-%m-%Y %H:%M') if isinstance(p[2], datetime) else str(p[2] or '-')
                ws.append([p[0], p[1] or 0, f_p_str, p[3] or '-'])
                total_pesajes_kgs += (p[1] or 0)
                current_row += 1
            
            # Fila total pesajes
            ws.append(["TOTAL PESAJES:", total_pesajes_kgs, "", ""])
            ws.cell(row=current_row, column=1).font = font_bold
            ws.cell(row=current_row, column=2).font = font_bold
            current_row += 1
        else:
            ws.append(["(Sin pesajes asociados)", "", "", ""])
            current_row += 1

        current_row += 1

        # 3. SECCIÓN BOLSONES
        query_bolsones = """
            SELECT b.num_bolson, b.remito, b.fecha_hora, b.producto, b.lote_mp, b.conservadora, 
                   b.turno, b.kgs, b.responsable, b.fechahorapesaje, b.fechahoramarchitado,
                   b.tiempoconserva, b.pesajes, b.observaciones, l.fechaprocesado
            FROM bolsones b
            JOIN lotes l ON b.idlote = l.id
            WHERE b.idlote = %s 
            ORDER BY b.num_bolson ASC
        """
        res_bolsones = self.db.execute_query(query_bolsones, (id_lote,))

        bolsones_header_row = current_row
        ws.cell(row=current_row, column=1, value="2. DETALLE DE BOLSONES ENVASADOS").font = font_sec
        ws.cell(row=current_row, column=1).fill = fill_sec_bolsones
        ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=15)
        current_row += 1

        encabezados_b = [
            "Nº Bolsón", "Remito", "Fecha / Hora", "Producto", "Lote MP", "Conservadora",
            "Turno", "KGs", "Responsable", "F/H Pesaje", "F/H Marchitado",
            "T. Conserva", "Pesajes", "Observaciones", "Tiempo Env."
        ]
        ws.append(encabezados_b)
        for col_idx in range(1, len(encabezados_b) + 1):
            ws.cell(row=current_row, column=col_idx).font = font_sub
            ws.cell(row=current_row, column=col_idx).fill = fill_sub_bolsones
        current_row += 1

        total_bolsones_kgs = 0
        if res_bolsones:
            for b in res_bolsones:
                f_env_str = b[2].strftime('%d-%m-%Y %H:%M') if isinstance(b[2], datetime) else str(b[2] or '-')
                f_pes_str = b[9].strftime('%d-%m-%Y %H:%M') if isinstance(b[9], datetime) else str(b[9] or '-')
                f_mar_str = b[10].strftime('%d-%m-%Y %H:%M') if isinstance(b[10], datetime) else str(b[10] or '-')
                tiempo_env = self._formatear_delta_tiempo(b[14], b[2])
                ws.append([
                    b[0], b[1] or '-', f_env_str, b[3] or '-', b[4] or '-',
                    b[5] if b[5] is not None else '-', b[6] or '-', b[7] or 0,
                    b[8] or '-', f_pes_str, f_mar_str, b[11] or '-', b[12] or '-', b[13] or '-', tiempo_env
                ])
                total_bolsones_kgs += (b[7] or 0)
                current_row += 1
            
            # Fila total bolsones
            ws.append(["TOTAL ENVASADO:", "", "", "", "", "", "", total_bolsones_kgs, "", "", "", "", "", "", ""])
            ws.cell(row=current_row, column=1).font = font_bold
            ws.cell(row=current_row, column=8).font = font_bold
            current_row += 1
        else:
            ws.append(["(Sin bolsones envasados)"] + [""] * 14)
            current_row += 1

        # Ajustar ancho de columnas
        for col in ws.columns:
            max_length = 0
            column_letter = get_column_letter(col[0].column)
            for cell in col:
                try:
                    if cell.value is not None:
                        val_str = str(cell.value)
                        if cell.row not in (1, 7, bolsones_header_row) and len(val_str) > max_length:
                            max_length = len(val_str)
                except:
                    pass
            adjusted_width = max(max_length + 3, 12)
            ws.column_dimensions[column_letter].width = adjusted_width

        try:
            wb.save(filepath)
            messagebox.showinfo("Éxito", f"Reporte del Lote {lote_num} exportado correctamente a:\n{filepath}")
            try:
                os.startfile(filepath)
            except AttributeError:
                pass
        except Exception as e:
            messagebox.showerror("Error al guardar", f"No se pudo guardar el archivo Excel: {str(e)}\nAsegúrese de que el archivo no esté abierto en otro programa.")


class SelectorPesajesModal(ctk.CTkToplevel):
    def __init__(self, parent, id_lote, num_lote, db_connection, callback_on_success):
        super().__init__(parent)
        self.db = db_connection
        self.id_lote = id_lote
        self.callback = callback_on_success

        self.title(f"Asociar Pesajes al Lote: {num_lote}")
        self.geometry("550x420")
        self.minsize(480, 320)
        self.configure(fg_color="white")
        
        self.grab_set()
        self.resizable(True, True)

        ctk.CTkLabel(self, text="Pesajes Disponibles en FlowTrack", font=("Arial", 16, "bold"), text_color="black").pack(side="top", pady=(10, 2))
        ctk.CTkLabel(self, text="Seleccione los pesajes que formarán parte de este lote de producción.", font=("Arial", 11), text_color="gray").pack(side="top", pady=(0, 8))

        # Empaquetamos el botón abajo ANTES de la tabla para que nunca quede oculto
        self.btn_confirmar = ctk.CTkButton(self, text="AGREGAR SELECCIONADOS", font=("Arial", 13, "bold"), height=35, fg_color="#8cb04e", hover_color="#769641", text_color="black", command=self._procesar_asociacion)
        self.btn_confirmar.pack(side="bottom", fill="x", padx=20, pady=12)

        self.frame_tabla = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_tabla.pack(side="top", fill="both", expand=True, padx=20, pady=5)

        columnas = ("idpesaje", "kgs", "fecha", "origen")
        self.tree_libres = ttk.Treeview(self.frame_tabla, columns=columnas, show="headings", selectmode="extended", height=8)
        
        self.tree_libres.heading("idpesaje", text="ID Pesaje")
        self.tree_libres.heading("kgs", text="Kilos")
        self.tree_libres.heading("fecha", text="Fecha / Hora")
        self.tree_libres.heading("origen", text="Origen")

        self.tree_libres.column("idpesaje", width=70, anchor="center")
        self.tree_libres.column("kgs", width=90, anchor="e")
        self.tree_libres.column("fecha", width=130, anchor="center")
        self.tree_libres.column("origen", width=180, anchor="w")

        scrollbar = ttk.Scrollbar(self.frame_tabla, orient="vertical", command=self.tree_libres.yview)
        self.tree_libres.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.tree_libres.pack(side="left", fill="both", expand=True)

        self._cargar_pesajes_disponibles()

    def _cargar_pesajes_disponibles(self):
        query = """
            SELECT idregistro, pesofinal, fecha, origen 
            FROM pesajes 
            WHERE idregistro NOT IN (SELECT idpesaje FROM detalle_lote)
            ORDER BY idregistro DESC
        """
        resultados = self.db.execute_query(query)
        if resultados:
            for fila in resultados:
                f_str = fila[2].strftime('%d-%m-%Y %H:%M') if hasattr(fila[2], 'strftime') else str(fila[2])
                self.tree_libres.insert("", "end", values=(fila[0], fila[1], f_str, fila[3]))

    def _procesar_asociacion(self):
        items_seleccionados = self.tree_libres.selection()
        if not items_seleccionados:
            messagebox.showwarning("Atención", "No seleccionó ningún pesaje de la lista.", parent=self)
            return
        try:
            query_insert = """
                INSERT INTO detalle_lote (idlote, idpesaje, kgs, fecha, origen) 
                VALUES (%s, %s, %s, %s, %s)
            """
            for item in items_seleccionados:
                valores = self.tree_libres.item(item)["values"]
                id_pesaje = valores[0]
                kgs = valores[1]
                fecha_str = valores[2]
                origen = valores[3]
                
                try:
                    dt = datetime.strptime(str(fecha_str), '%d-%m-%Y %H:%M')
                    fecha_sql = dt.strftime('%Y-%m-%d %H:%M:%S')
                except ValueError:
                    fecha_sql = fecha_str
                
                self.db.execute_non_query(query_insert, (self.id_lote, id_pesaje, kgs, fecha_sql, origen))

            self.callback()
            self.destroy()
            messagebox.showinfo("Éxito", "Los pesajes se vincularon correctamente al lote.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el detalle: {str(e)}", parent=self)