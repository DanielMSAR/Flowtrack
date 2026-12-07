import os
import datetime
import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog
from prestamos_pdf_generator import generar_pdf_prestamos, abrir_pdf


class PrestamosProveedoresView:
    """Módulo de Cuenta Corriente de Préstamos de Artículos a Proveedores."""

    def __init__(self, parent_frame, db_connection):
        self.parent = parent_frame
        self.db = db_connection
        self.current_user_id = getattr(parent_frame.winfo_toplevel(), "current_user_id", 1)

        # Estado de selección de proveedor por solapa
        self.proveedor_cc_id = None
        self.proveedor_cc_nombre = ""
        self.proveedor_prest_id = None
        self.proveedor_prest_nombre = ""
        self.proveedor_dev_id = None
        self.proveedor_dev_nombre = ""

        # Catálogo de ítems activos: lista de tuplas (id, nombre, descripcion)
        self.items_activos = []
        self.mapa_items_nombre_id = {}
        self.mapa_items_id_nombre = {}

        # Saldos actuales del proveedor seleccionado en Tab 1 y Tab 3
        self.resumen_cc_actual = []
        self.pendientes_dev_map = {}  # {iditem: saldo_pendiente}

        # Estado ABM ítems (Tab 4)
        self.item_selected_id = None

        self.horas_validas = [f"{i:02d}" for i in range(24)]
        self.minutos_validas = [f"{i:02d}" for i in range(60)]

        # Asegurar tablas en BD (por si se despliega en otra PC)
        self._asegurar_tablas()

        # Contenedor principal
        self.main_container = ctk.CTkFrame(self.parent, fg_color="white")
        self.main_container.pack(fill="both", expand=True, padx=10, pady=10)

        # Estilos de grilla consistentes con FlowTrack
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="white", foreground="black", rowheight=28, fieldbackground="white", font=("Arial", 10))
        style.configure("Treeview.Heading", background="#f1f3f5", foreground="black", font=("Arial", 10, "bold"), borderwidth=1)
        style.map("Treeview", background=[("selected", "#8cb04e")], foreground=[("selected", "black")])

        # TabView de 4 solapas
        self.tabview = ctk.CTkTabview(self.main_container, segmented_button_selected_color="#8cb04e")
        self.tabview.pack(fill="both", expand=True)

        self.tab_cc = self.tabview.add("1. Cuenta Corriente")
        self.tab_prestamo = self.tabview.add("2. Registrar Préstamo")
        self.tab_devolucion = self.tabview.add("3. Registrar Devolución")
        self.tab_items = self.tabview.add("4. Ítems Prestables")

        self._build_tab_cc()
        self._build_tab_prestamo()
        self._build_tab_devolucion()
        self._build_tab_items()

        # Carga inicial de catálogos y proveedores
        self._cargar_items_activos()
        self._buscar_proveedores_cc()
        self._buscar_proveedores_prest()
        self._buscar_proveedores_dev()
        self._setear_fechas_actuales()

    # =========================================================================
    # INICIALIZACIÓN DE TABLAS Y HELPERS
    # =========================================================================
    def _asegurar_tablas(self):
        if not self.db:
            return
        try:
            self.db.execute_non_query("""
                CREATE TABLE IF NOT EXISTS items_prestamo (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    nombre VARCHAR(100) NOT NULL,
                    descripcion VARCHAR(200) NULL,
                    activo TINYINT(1) NOT NULL DEFAULT 1,
                    fecha_alta DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (id),
                    UNIQUE KEY uk_items_prestamo_nombre (nombre)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
            """)
            self.db.execute_non_query("""
                CREATE TABLE IF NOT EXISTS prestamos_proveedores (
                    id INT(11) NOT NULL AUTO_INCREMENT,
                    idproveedor INT(11) NOT NULL,
                    iditem INT(11) NOT NULL,
                    fecha DATETIME NOT NULL,
                    comprobante VARCHAR(50) NULL,
                    tipo VARCHAR(20) NOT NULL,
                    prestado INT(11) NOT NULL DEFAULT 0,
                    devuelto INT(11) NOT NULL DEFAULT 0,
                    observaciones VARCHAR(255) NULL,
                    liquidado TINYINT(1) NOT NULL DEFAULT 0,
                    idusuario INT(11) NULL,
                    PRIMARY KEY (id),
                    KEY idx_prestamos_prov_fecha (idproveedor, fecha),
                    KEY idx_prestamos_item (iditem),
                    CONSTRAINT fk_prestamos_item FOREIGN KEY (iditem) REFERENCES items_prestamo(id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
            """)
            res = self.db.execute_query("SELECT COUNT(*) FROM items_prestamo")
            if res and res[0][0] == 0:
                self.db.execute_non_query("""
                    INSERT IGNORE INTO items_prestamo (nombre, descripcion) VALUES
                    ('Bolsas', 'Bolsas prestadas a proveedores'),
                    ('Ponchadas', 'Ponchadas prestadas a proveedores'),
                    ('Bolsones', 'Bolsones prestados a proveedores')
                """)
        except Exception as e:
            print(f"Error al asegurar tablas de préstamos: {e}")

    def _convertir_fecha_sql(self, fecha_ar, hora, minuto):
        try:
            dt = datetime.datetime.strptime(f"{fecha_ar} {hora}:{minuto}:00", "%d-%m-%Y %H:%M:%S")
            return dt.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    def _setear_fechas_actuales(self):
        ahora = datetime.datetime.now()
        f_str = ahora.strftime("%d-%m-%Y")
        h_str = ahora.strftime("%H")
        m_str = ahora.strftime("%M")

        for ent_f, cmb_h, cmb_m in (
            (self.ent_fecha_prest, self.cmb_hora_prest, self.cmb_min_prest),
            (self.ent_fecha_dev, self.cmb_hora_dev, self.cmb_min_dev),
        ):
            ent_f.delete(0, "end")
            ent_f.insert(0, f_str)
            cmb_h.set(h_str)
            cmb_m.set(m_str)

    def _consultar_proveedores(self, texto=""):
        if not self.db:
            return []
        if texto:
            query = "SELECT id, proveedor FROM proveedores WHERE proveedor LIKE %s ORDER BY proveedor ASC LIMIT 50"
            return self.db.execute_query(query, (f"%{texto}%",)) or []
        query = "SELECT id, proveedor FROM proveedores ORDER BY proveedor ASC LIMIT 100"
        return self.db.execute_query(query) or []

    def _cargar_items_activos(self):
        """Recarga el catálogo de ítems prestables en todas las solapas."""
        self.items_activos = []
        self.mapa_items_nombre_id = {}
        self.mapa_items_id_nombre = {}

        try:
            query = "SELECT id, nombre, descripcion, fecha_alta FROM items_prestamo WHERE activo = 1 ORDER BY nombre ASC"
            filas = self.db.execute_query(query) or []
            nombres = []
            for row in filas:
                id_it, nombre, desc, f_alta = row
                self.items_activos.append((id_it, nombre, desc or "", f_alta))
                self.mapa_items_nombre_id[nombre] = id_it
                self.mapa_items_id_nombre[id_it] = nombre
                nombres.append(nombre)

            # Tab 1: filtro por ítem
            opciones_filtro = ["Todos"] + nombres
            actual_filtro = self.cmb_filtro_item_cc.get() if hasattr(self, "cmb_filtro_item_cc") else "Todos"
            self.cmb_filtro_item_cc.configure(values=opciones_filtro)
            self.cmb_filtro_item_cc.set(actual_filtro if actual_filtro in opciones_filtro else "Todos")

            # Tab 2 y Tab 3: combos de ítems
            if nombres:
                self.cmb_item_prest.configure(values=nombres)
                if self.cmb_item_prest.get() not in nombres:
                    self.cmb_item_prest.set(nombres[0])

                self.cmb_item_dev.configure(values=nombres)
                if self.cmb_item_dev.get() not in nombres:
                    self.cmb_item_dev.set(nombres[0])
            else:
                self.cmb_item_prest.configure(values=["Sin ítems"])
                self.cmb_item_prest.set("Sin ítems")
                self.cmb_item_dev.configure(values=["Sin ítems"])
                self.cmb_item_dev.set("Sin ítems")

            # Tab 4: grilla ABM
            self._refrescar_grilla_items()
            self._actualizar_label_adeuda_dev()

        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los ítems prestables:\n{e}")

    def _sincronizar_proveedor_a_otras_solapas(self, id_prov, nombre_prov):
        """Preselecciona el proveedor elegido en Cuenta Corriente en las solapas de Préstamo y Devolución."""
        etiqueta = f"{nombre_prov} (ID: {id_prov})"

        # Préstamo
        if hasattr(self, "mapa_prov_prest"):
            if etiqueta not in self.mapa_prov_prest:
                self.mapa_prov_prest[etiqueta] = (id_prov, nombre_prov)
                self.cmb_prov_prest.configure(values=list(self.mapa_prov_prest.keys()))
            self.cmb_prov_prest.set(etiqueta)
            self.proveedor_prest_id = id_prov
            self.proveedor_prest_nombre = nombre_prov

        # Devolución
        if hasattr(self, "mapa_prov_dev"):
            if etiqueta not in self.mapa_prov_dev:
                self.mapa_prov_dev[etiqueta] = (id_prov, nombre_prov)
                self.cmb_prov_dev.configure(values=list(self.mapa_prov_dev.keys()))
            self.cmb_prov_dev.set(etiqueta)
            self.proveedor_dev_id = id_prov
            self.proveedor_dev_nombre = nombre_prov
            self._cargar_pendientes_devolucion()

    # =========================================================================
    # SOLAPA 1: CUENTA CORRIENTE DE PRÉSTAMOS
    # =========================================================================
    def _build_tab_cc(self):
        # 1. Barra superior de búsqueda y filtros
        frame_top = ctk.CTkFrame(self.tab_cc, fg_color="#f0f0f0", corner_radius=6)
        frame_top.pack(fill="x", padx=10, pady=(8, 6))

        ctk.CTkLabel(frame_top, text="Proveedor:", font=("Arial", 13, "bold"), text_color="black").pack(side="left", padx=(12, 4), pady=8)

        self.ent_buscar_prov_cc = ctk.CTkEntry(frame_top, placeholder_text="Buscar proveedor...", width=180, font=("Arial", 12))
        self.ent_buscar_prov_cc.pack(side="left", padx=4, pady=8)
        self.ent_buscar_prov_cc.bind("<Return>", lambda e: self._buscar_proveedores_cc())

        ctk.CTkButton(
            frame_top, text="🔍", width=38, fg_color="#8cb04e", hover_color="#7ba23c",
            text_color="black", command=self._buscar_proveedores_cc
        ).pack(side="left", padx=3, pady=8)

        self.cmb_prov_cc = ctk.CTkComboBox(
            frame_top, width=230, values=["Seleccione un proveedor..."], command=self._on_prov_cc_selected
        )
        self.cmb_prov_cc.pack(side="left", padx=4, pady=8)

        ctk.CTkLabel(frame_top, text="Ítem:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(10, 4), pady=8)
        self.cmb_filtro_item_cc = ctk.CTkComboBox(
            frame_top, width=135, values=["Todos"], state="readonly",
            command=lambda _: self.cargar_ctacte_prestamos()
        )
        self.cmb_filtro_item_cc.set("Todos")
        self.cmb_filtro_item_cc.pack(side="left", padx=4, pady=8)

        self.var_ocultar_liq = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            frame_top, text="Ocultar Liquidados", variable=self.var_ocultar_liq,
            command=self.cargar_ctacte_prestamos, font=("Arial", 12)
        ).pack(side="left", padx=(10, 6), pady=8)

        ctk.CTkButton(
            frame_top, text="📋 Saldos Globales", fg_color="#2b5c8f", hover_color="#1f4268",
            text_color="white", font=("Arial", 12, "bold"), width=135,
            command=self._abrir_saldos_globales
        ).pack(side="right", padx=10, pady=8)

        # 2. Franja de Saldos Pendientes por Ítem del Proveedor
        frame_saldos = ctk.CTkFrame(self.tab_cc, fg_color="#f8f9fa", corner_radius=6, border_width=1, border_color="#dce3ea")
        frame_saldos.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_prov_activo = ctk.CTkLabel(
            frame_saldos, text="Proveedor: (Ninguno)", font=("Arial", 13, "bold"), text_color="#1a5276"
        )
        self.lbl_prov_activo.pack(side="left", padx=(12, 16), pady=7)

        self.lbl_saldos_items = ctk.CTkLabel(
            frame_saldos, text="Seleccione un proveedor para consultar su estado de préstamos.",
            font=("Arial", 12, "bold"), text_color="#4a5568"
        )
        self.lbl_saldos_items.pack(side="left", padx=8, pady=7)

        # 3. Grilla central de movimientos
        frame_grilla = ctk.CTkFrame(self.tab_cc, fg_color="transparent")
        frame_grilla.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        frame_grilla.rowconfigure(0, weight=1)
        frame_grilla.columnconfigure(0, weight=1)

        cols = ("id", "fecha", "comprobante", "item", "tipo", "prestado", "devuelto", "saldo", "observaciones", "liquidado")
        self.tree_cc = ttk.Treeview(frame_grilla, columns=cols, show="headings", selectmode="browse")

        headers = {
            "id": "ID",
            "fecha": "Fecha / Hora",
            "comprobante": "Comprobante",
            "item": "Ítem",
            "tipo": "Tipo",
            "prestado": "Prestado (+)",
            "devuelto": "Devuelto (-)",
            "saldo": "Saldo Ítem",
            "observaciones": "Observaciones",
            "liquidado": "Liq."
        }
        widths = {
            "id": ("center", 50, False),
            "fecha": ("center", 120, False),
            "comprobante": ("center", 105, False),
            "item": ("w", 125, False),
            "tipo": ("center", 95, False),
            "prestado": ("e", 85, False),
            "devuelto": ("e", 85, False),
            "saldo": ("e", 85, False),
            "observaciones": ("w", 230, True),
            "liquidado": ("center", 48, False)
        }
        for c, title in headers.items():
            self.tree_cc.heading(c, text=title)
            anc, w, stretch = widths[c]
            self.tree_cc.column(c, anchor=anc, width=w, stretch=stretch)

        self.tree_cc.tag_configure("prestamo", background="#fff5f5")
        self.tree_cc.tag_configure("devolucion", background="#f0fff4")
        self.tree_cc.tag_configure("cierre", background="#ebf8ff")

        scroll_y = ttk.Scrollbar(frame_grilla, orient="vertical", command=self.tree_cc.yview)
        scroll_x = ttk.Scrollbar(frame_grilla, orient="horizontal", command=self.tree_cc.xview)
        self.tree_cc.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        self.tree_cc.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")

        # 4. Pie de totales y acciones
        frame_footer = ctk.CTkFrame(self.tab_cc, fg_color="#d6e4f0", height=46)
        frame_footer.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_tot_prestado = ctk.CTkLabel(frame_footer, text="Prestado: 0", font=("Arial", 13, "bold"), text_color="black")
        self.lbl_tot_prestado.pack(side="left", padx=(14, 12), pady=8)

        self.lbl_tot_devuelto = ctk.CTkLabel(frame_footer, text="Devuelto: 0", font=("Arial", 13, "bold"), text_color="black")
        self.lbl_tot_devuelto.pack(side="left", padx=12, pady=8)

        self.lbl_tot_pendiente = ctk.CTkLabel(frame_footer, text="Pendiente Total: 0 unid.", font=("Arial", 14, "bold"), text_color="#1a5276")
        self.lbl_tot_pendiente.pack(side="left", padx=14, pady=8)

        ctk.CTkButton(
            frame_footer, text="🔒 Cierre Período", fg_color="#c0392b", hover_color="#922b21",
            text_color="white", font=("Arial", 12, "bold"), width=130,
            command=self.realizar_cierre_periodo
        ).pack(side="right", padx=(6, 12), pady=8)

        ctk.CTkButton(
            frame_footer, text="🖨️ Imprimir PDF", fg_color="#27ae60", hover_color="#1e8449",
            text_color="white", font=("Arial", 12, "bold"), width=125,
            command=self.imprimir_pdf_prestamos
        ).pack(side="right", padx=6, pady=8)

        ctk.CTkButton(
            frame_footer, text="📊 Excel", fg_color="#107c41", hover_color="#0b582e",
            text_color="white", font=("Arial", 12, "bold"), width=95,
            command=self.exportar_excel_prestamos
        ).pack(side="right", padx=6, pady=8)

        ctk.CTkButton(
            frame_footer, text="🗑️ Anular Mov.", fg_color="#d9534f", hover_color="#b52b27",
            text_color="white", font=("Arial", 12, "bold"), width=115,
            command=self._anular_movimiento_seleccionado
        ).pack(side="right", padx=6, pady=8)

    def _buscar_proveedores_cc(self):
        texto = self.ent_buscar_prov_cc.get().strip()
        try:
            filas = self._consultar_proveedores(texto)
            if not filas:
                if texto:
                    messagebox.showinfo("Búsqueda", "No se encontraron proveedores.")
                self.cmb_prov_cc.configure(values=["Sin resultados"])
                self.cmb_prov_cc.set("Sin resultados")
                self.mapa_prov_cc = {}
                return
            self.mapa_prov_cc = {f"{r[1]} (ID: {r[0]})": (r[0], r[1]) for r in filas}
            opciones = list(self.mapa_prov_cc.keys())
            self.cmb_prov_cc.configure(values=opciones)
            self.cmb_prov_cc.set("Seleccione un proveedor...")
        except Exception as e:
            messagebox.showerror("Error", f"Error al cargar proveedores:\n{e}")

    def _on_prov_cc_selected(self, choice):
        if hasattr(self, "mapa_prov_cc") and choice in self.mapa_prov_cc:
            self.proveedor_cc_id, self.proveedor_cc_nombre = self.mapa_prov_cc[choice]
            self.lbl_prov_activo.configure(text=f"Proveedor: {self.proveedor_cc_nombre}")
            self.cargar_ctacte_prestamos()
            self._sincronizar_proveedor_a_otras_solapas(self.proveedor_cc_id, self.proveedor_cc_nombre)

    def cargar_ctacte_prestamos(self):
        """Carga movimientos y calcula saldos pendientes por ítem del proveedor seleccionado."""
        if not self.proveedor_cc_id or not self.db:
            return

        for row in self.tree_cc.get_children():
            self.tree_cc.delete(row)

        try:
            ocultar_liq = self.var_ocultar_liq.get()
            filtro_item = self.cmb_filtro_item_cc.get()
            filtro_item_id = self.mapa_items_nombre_id.get(filtro_item) if filtro_item != "Todos" else None

            # 1. Resumen por ítem (para el banner y reportes)
            query_resumen = """
                SELECT i.id, i.nombre, COALESCE(SUM(p.prestado), 0), COALESCE(SUM(p.devuelto), 0)
                FROM prestamos_proveedores p
                JOIN items_prestamo i ON p.iditem = i.id
                WHERE p.idproveedor = %s
                  AND (%s = FALSE OR p.liquidado = 0)
                  AND (%s IS NULL OR p.iditem = %s)
                GROUP BY i.id, i.nombre
                ORDER BY i.nombre ASC
            """
            res_resumen = self.db.execute_query(
                query_resumen, (self.proveedor_cc_id, ocultar_liq, filtro_item_id, filtro_item_id)
            ) or []

            self.resumen_cc_actual = []
            partes_pendientes = []
            for r in res_resumen:
                id_it, nom_it, tot_p, tot_d = r[0], r[1], int(r[2] or 0), int(r[3] or 0)
                saldo_it = tot_p - tot_d
                self.resumen_cc_actual.append({
                    "iditem": id_it,
                    "item": nom_it,
                    "prestado": tot_p,
                    "devuelto": tot_d,
                    "saldo": saldo_it
                })
                if saldo_it != 0:
                    partes_pendientes.append(f"{nom_it}: {saldo_it}")

            if partes_pendientes:
                self.lbl_saldos_items.configure(
                    text="SALDOS PENDIENTES  ➜  " + "   |   ".join(partes_pendientes),
                    text_color="#b03a2e"
                )
            else:
                self.lbl_saldos_items.configure(
                    text="✔ Sin artículos pendientes de devolución.",
                    text_color="#1e8449"
                )

            # 2. Movimientos detallados ordenados cronológicamente
            query_mov = """
                SELECT p.id, p.fecha, p.comprobante, i.id, i.nombre, p.tipo,
                       p.prestado, p.devuelto, p.observaciones, p.liquidado
                FROM prestamos_proveedores p
                JOIN items_prestamo i ON p.iditem = i.id
                WHERE p.idproveedor = %s
                  AND (%s = FALSE OR p.liquidado = 0)
                  AND (%s IS NULL OR p.iditem = %s)
                ORDER BY p.fecha ASC, p.id ASC
            """
            registros = self.db.execute_query(
                query_mov, (self.proveedor_cc_id, ocultar_liq, filtro_item_id, filtro_item_id)
            ) or []

            total_prestado = 0
            total_devuelto = 0
            saldo_por_item = {}

            for reg in registros:
                id_mov, fecha, comp, id_it, nom_it, tipo, prest, dev, obs, liq = reg
                prest_val = int(prest or 0)
                dev_val = int(dev or 0)

                total_prestado += prest_val
                total_devuelto += dev_val
                saldo_por_item[id_it] = saldo_por_item.get(id_it, 0) + (prest_val - dev_val)

                fecha_str = fecha.strftime("%d-%m-%Y %H:%M") if isinstance(fecha, datetime.datetime) else str(fecha or "")

                tipo_upper = (tipo or "").upper()
                tag = "prestamo" if tipo_upper == "PRESTAMO" else ("devolucion" if tipo_upper == "DEVOLUCION" else "cierre")

                self.tree_cc.insert("", "end", tags=(tag,), values=(
                    id_mov,
                    fecha_str,
                    comp or "",
                    nom_it,
                    tipo_upper,
                    f"{prest_val}" if prest_val > 0 else "",
                    f"{dev_val}" if dev_val > 0 else "",
                    f"{saldo_por_item[id_it]}",
                    obs or "",
                    "Sí" if liq == 1 else "No"
                ))

            pendiente_total = total_prestado - total_devuelto
            self.lbl_tot_prestado.configure(text=f"Prestado: {total_prestado:,}")
            self.lbl_tot_devuelto.configure(text=f"Devuelto: {total_devuelto:,}")
            self.lbl_tot_pendiente.configure(text=f"Pendiente Total: {pendiente_total:,} unid.")

        except Exception as e:
            messagebox.showerror("Error", f"Error al consultar préstamos del proveedor:\n{e}")

    def _anular_movimiento_seleccionado(self):
        seleccion = self.tree_cc.selection()
        if not seleccion:
            messagebox.showwarning("Atención", "Seleccione un movimiento de la grilla para anular.")
            return

        vals = self.tree_cc.item(seleccion[0], "values")
        id_mov = vals[0]
        item_nom = vals[3]
        tipo = vals[4]
        liq = vals[9]

        if liq == "Sí":
            messagebox.showwarning("Atención", "No se puede anular un movimiento que ya pertenece a un período liquidado.")
            return

        if not messagebox.askyesno(
            "Confirmar Anulación",
            f"¿Desea eliminar el movimiento ID {id_mov} ({tipo} - {item_nom})?\nEsta acción recalculará los saldos del proveedor."
        ):
            return

        try:
            self.db.execute_non_query("DELETE FROM prestamos_proveedores WHERE id = %s", (id_mov,))
            self.cargar_ctacte_prestamos()
            if self.proveedor_dev_id == self.proveedor_cc_id:
                self._cargar_pendientes_devolucion()
            messagebox.showinfo("Éxito", "Movimiento anulado correctamente.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo anular el movimiento:\n{e}")

    def realizar_cierre_periodo(self):
        if not self.proveedor_cc_id or not self.db:
            messagebox.showwarning("Atención", "Seleccione un proveedor antes de realizar el cierre.")
            return

        try:
            res_abiertos = self.db.execute_query("""
                SELECT p.iditem, i.nombre, COALESCE(SUM(p.prestado), 0) - COALESCE(SUM(p.devuelto), 0) AS saldo
                FROM prestamos_proveedores p
                JOIN items_prestamo i ON p.iditem = i.id
                WHERE p.idproveedor = %s AND p.liquidado = 0
                GROUP BY p.iditem, i.nombre
                ORDER BY i.nombre ASC
            """, (self.proveedor_cc_id,)) or []

            if not res_abiertos:
                messagebox.showinfo("Información", "No hay movimientos abiertos para cerrar.")
                return

            saldos_arrastre = [(r[0], r[1], int(r[2] or 0)) for r in res_abiertos if int(r[2] or 0) != 0]
            resumen_txt = "\n".join([f"  • {nom}: {saldo} unid." for _, nom, saldo in saldos_arrastre]) or "  • Ninguno (todos los ítems en 0)"

            if not messagebox.askyesno(
                "Confirmar Cierre de Período",
                f"¿Desea cerrar el período actual de préstamos para '{self.proveedor_cc_nombre}'?\n\n"
                f"Los movimientos actuales pasarán a estado liquidado y se arrastrarán los siguientes saldos:\n{resumen_txt}"
            ):
                return

            self.db.execute_non_query(
                "UPDATE prestamos_proveedores SET liquidado = 1 WHERE idproveedor = %s AND liquidado = 0",
                (self.proveedor_cc_id,)
            )

            ahora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            for id_it, _, saldo in saldos_arrastre:
                prest_arr = saldo if saldo > 0 else 0
                dev_arr = abs(saldo) if saldo < 0 else 0
                self.db.execute_non_query("""
                    INSERT INTO prestamos_proveedores
                    (idproveedor, iditem, fecha, comprobante, tipo, prestado, devuelto, observaciones, liquidado, idusuario)
                    VALUES (%s, %s, %s, 'CIERRE', 'CIERRE', %s, %s, 'CIERRE DE PERÍODO - SALDO ANTERIOR', 0, %s)
                """, (self.proveedor_cc_id, id_it, ahora, prest_arr, dev_arr, self.current_user_id))

            messagebox.showinfo("Éxito", "Cierre de período completado correctamente.")
            self.cargar_ctacte_prestamos()
            if self.proveedor_dev_id == self.proveedor_cc_id:
                self._cargar_pendientes_devolucion()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo completar el cierre de período:\n{e}")

    def imprimir_pdf_prestamos(self):
        if not self.proveedor_cc_id:
            messagebox.showwarning("Atención", "Seleccione un proveedor para imprimir su estado de préstamos.")
            return

        filas = self.tree_cc.get_children()
        if not filas:
            messagebox.showinfo("Impresión", "No hay movimientos cargados para imprimir.")
            return

        movimientos = []
        for item in filas:
            v = self.tree_cc.item(item, "values")
            movimientos.append({
                "fecha": v[1],
                "comprobante": v[2],
                "item": v[3],
                "tipo": v[4],
                "prestado": v[5],
                "devuelto": v[6],
                "saldo": v[7],
                "observaciones": v[8]
            })

        try:
            filepath = generar_pdf_prestamos(
                nombre_proveedor=self.proveedor_cc_nombre,
                resumen_items=self.resumen_cc_actual,
                movimientos=movimientos,
                filtro_item=self.cmb_filtro_item_cc.get()
            )
            abrir_pdf(filepath)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo generar el PDF:\n{e}")

    def exportar_excel_prestamos(self):
        if not self.proveedor_cc_id:
            messagebox.showwarning("Atención", "Seleccione un proveedor para exportar a Excel.")
            return

        filas = self.tree_cc.get_children()
        if not filas:
            messagebox.showinfo("Exportar", "No hay movimientos cargados para exportar.")
            return

        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("Error", "Falta la librería openpyxl para exportar a Excel.")
            return

        nombre_arch = f"Prestamos_{self.proveedor_cc_nombre.replace(' ', '_')}.xlsx"
        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Archivos de Excel", "*.xlsx"), ("Todos los archivos", "*.*")],
            title="Guardar estado de préstamos como...",
            initialfile=nombre_arch
        )
        if not filepath:
            return

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Préstamos"

        font_titulo = Font(name="Arial", size=13, bold=True, color="FFFFFF")
        fill_titulo = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
        font_sec = Font(name="Arial", size=11, bold=True, color="FFFFFF")
        fill_sec_res = PatternFill(start_color="385723", end_color="385723", fill_type="solid")
        fill_sec_mov = PatternFill(start_color="2F5597", end_color="2F5597", fill_type="solid")
        font_sub = Font(name="Arial", size=10, bold=True, color="000000")
        fill_sub_res = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        fill_sub_mov = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
        font_bold = Font(name="Arial", size=10, bold=True)

        ws.cell(row=1, column=1, value=f"ESTADO DE CUENTA DE PRÉSTAMOS - {self.proveedor_cc_nombre.upper()}").font = font_titulo
        ws.cell(row=1, column=1).fill = fill_titulo
        ws.cell(row=1, column=1).alignment = Alignment(horizontal="center", vertical="center")
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=9)
        ws.row_dimensions[1].height = 26

        ws.append([])
        ws.append(["Fecha Emisión:", datetime.datetime.now().strftime("%d-%m-%Y %H:%M"), "Filtro Ítem:", self.cmb_filtro_item_cc.get()])
        ws.cell(row=3, column=1).font = font_bold
        ws.cell(row=3, column=3).font = font_bold
        ws.append([])

        # Sección 1: Resumen por ítem
        row_sec_res = 5
        ws.cell(row=row_sec_res, column=1, value="1. RESUMEN DE SALDOS POR ÍTEM").font = font_sec
        ws.cell(row=row_sec_res, column=1).fill = fill_sec_res
        ws.merge_cells(start_row=row_sec_res, start_column=1, end_row=row_sec_res, end_column=4)

        current_row = row_sec_res + 1
        headers_res = ["Ítem", "Total Prestado", "Total Devuelto", "Saldo Pendiente"]
        ws.append(headers_res)
        for col_idx in range(1, 5):
            ws.cell(row=current_row, column=col_idx).font = font_sub
            ws.cell(row=current_row, column=col_idx).fill = fill_sub_res
        current_row += 1

        sum_p = sum_d = sum_s = 0
        for r in self.resumen_cc_actual:
            ws.append([r["item"], r["prestado"], r["devuelto"], r["saldo"]])
            sum_p += r["prestado"]
            sum_d += r["devuelto"]
            sum_s += r["saldo"]
            current_row += 1

        ws.append(["TOTAL GENERAL", sum_p, sum_d, sum_s])
        for col_idx in range(1, 5):
            ws.cell(row=current_row, column=col_idx).font = font_bold
        current_row += 2

        # Sección 2: Movimientos
        row_sec_mov = current_row
        ws.cell(row=row_sec_mov, column=1, value="2. DETALLE DE MOVIMIENTOS").font = font_sec
        ws.cell(row=row_sec_mov, column=1).fill = fill_sec_mov
        ws.merge_cells(start_row=row_sec_mov, start_column=1, end_row=row_sec_mov, end_column=9)
        current_row += 1

        headers_mov = ["ID", "Fecha / Hora", "Comprobante", "Ítem", "Tipo", "Prestado (+)", "Devuelto (-)", "Saldo Ítem", "Observaciones"]
        ws.append(headers_mov)
        for col_idx in range(1, 10):
            ws.cell(row=current_row, column=col_idx).font = font_sub
            ws.cell(row=current_row, column=col_idx).fill = fill_sub_mov
        current_row += 1

        for item in filas:
            v = self.tree_cc.item(item, "values")
            ws.append([
                int(v[0]),
                v[1],
                v[2],
                v[3],
                v[4],
                int(v[5]) if v[5] else 0,
                int(v[6]) if v[6] else 0,
                int(v[7]) if v[7] else 0,
                v[8]
            ])
            current_row += 1

        # Ancho automático
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                if cell.row in (1, row_sec_res, row_sec_mov):
                    continue
                if cell.value is not None:
                    max_len = max(max_len, len(str(cell.value)))
            ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

        try:
            wb.save(filepath)
            messagebox.showinfo("Éxito", f"Archivo Excel exportado correctamente:\n{filepath}")
            try:
                os.startfile(filepath)
            except AttributeError:
                pass
        except Exception as e:
            messagebox.showerror("Error al guardar", f"No se pudo guardar el archivo Excel:\n{e}")

    def _abrir_saldos_globales(self):
        SaldosGlobalesModal(self.parent, self.db)

    # =========================================================================
    # SOLAPA 2: REGISTRAR PRÉSTAMO
    # =========================================================================
    def _build_tab_prestamo(self):
        # Cabecera
        frame_cab = ctk.CTkFrame(self.tab_prestamo, fg_color="#f8f9fa", corner_radius=6)
        frame_cab.pack(fill="x", padx=10, pady=(8, 6))

        row0 = ctk.CTkFrame(frame_cab, fg_color="transparent")
        row0.pack(fill="x", padx=10, pady=(8, 4))

        ctk.CTkLabel(row0, text="Proveedor:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(0, 6))
        self.ent_buscar_prov_prest = ctk.CTkEntry(row0, placeholder_text="Buscar proveedor...", width=170)
        self.ent_buscar_prov_prest.pack(side="left", padx=4)
        self.ent_buscar_prov_prest.bind("<Return>", lambda e: self._buscar_proveedores_prest())

        ctk.CTkButton(
            row0, text="🔍", width=38, fg_color="#8cb04e", hover_color="#7ba23c",
            text_color="black", command=self._buscar_proveedores_prest
        ).pack(side="left", padx=3)

        self.cmb_prov_prest = ctk.CTkComboBox(
            row0, width=230, values=["Seleccione proveedor..."], command=self._on_prov_prest_selected
        )
        self.cmb_prov_prest.pack(side="left", padx=4)

        ctk.CTkLabel(row0, text="Fecha:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(14, 4))
        self.ent_fecha_prest = ctk.CTkEntry(row0, width=92, placeholder_text="DD-MM-YYYY")
        self.ent_fecha_prest.pack(side="left", padx=2)

        ctk.CTkLabel(row0, text="Hora:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(6, 2))
        self.cmb_hora_prest = ctk.CTkComboBox(row0, values=self.horas_validas, width=60, state="readonly")
        self.cmb_hora_prest.pack(side="left", padx=2)

        ctk.CTkLabel(row0, text="Min:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(4, 2))
        self.cmb_min_prest = ctk.CTkComboBox(row0, values=self.minutos_validas, width=60, state="readonly")
        self.cmb_min_prest.pack(side="left", padx=2)

        row1 = ctk.CTkFrame(frame_cab, fg_color="transparent")
        row1.pack(fill="x", padx=10, pady=(4, 8))

        ctk.CTkLabel(row1, text="N° Comprobante / Remito:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(0, 6))
        self.ent_comp_prest = ctk.CTkEntry(row1, placeholder_text="Ej: REM-0001", width=150)
        self.ent_comp_prest.pack(side="left", padx=4)

        ctk.CTkLabel(row1, text="Observaciones:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(16, 6))
        self.ent_obs_prest = ctk.CTkEntry(row1, placeholder_text="Ej: Retira chofer / Destino chacra...")
        self.ent_obs_prest.pack(side="left", fill="x", expand=True, padx=4)

        # Panel agregar ítem
        frame_add = ctk.CTkFrame(self.tab_prestamo, fg_color="#edf2f7", corner_radius=6)
        frame_add.pack(fill="x", padx=10, pady=(0, 8))

        ctk.CTkLabel(frame_add, text="Ítem a Prestar:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(12, 6), pady=8)
        self.cmb_item_prest = ctk.CTkComboBox(frame_add, values=[], width=200, state="readonly")
        self.cmb_item_prest.pack(side="left", padx=4, pady=8)

        ctk.CTkLabel(frame_add, text="Cantidad:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(12, 6), pady=8)
        self.ent_cant_prest = ctk.CTkEntry(frame_add, width=90, placeholder_text="Ej: 50")
        self.ent_cant_prest.pack(side="left", padx=4, pady=8)
        self.ent_cant_prest.bind("<Return>", lambda e: self._agregar_item_prestamo())

        ctk.CTkButton(
            frame_add, text="➕ Agregar Ítem", fg_color="#27ae60", hover_color="#1e8449",
            text_color="white", font=("Arial", 12, "bold"), width=130,
            command=self._agregar_item_prestamo
        ).pack(side="left", padx=(12, 6), pady=8)

        ctk.CTkButton(
            frame_add, text="❌ Quitar Seleccionado", fg_color="#e74c3c", hover_color="#c0392b",
            text_color="white", font=("Arial", 12, "bold"), width=150,
            command=self._quitar_item_prestamo
        ).pack(side="left", padx=4, pady=8)

        # Grilla de ítems a prestar
        frame_tbl = ctk.CTkFrame(self.tab_prestamo, fg_color="transparent")
        frame_tbl.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        cols_p = ("iditem", "item", "cantidad")
        self.tree_prest = ttk.Treeview(frame_tbl, columns=cols_p, show="headings", selectmode="browse")
        self.tree_prest.heading("iditem", text="ID Ítem")
        self.tree_prest.heading("item", text="Artículo / Ítem")
        self.tree_prest.heading("cantidad", text="Cantidad a Prestar")

        self.tree_prest.column("iditem", anchor="center", width=80)
        self.tree_prest.column("item", anchor="w", width=340)
        self.tree_prest.column("cantidad", anchor="e", width=150)

        scroll_p = ttk.Scrollbar(frame_tbl, orient="vertical", command=self.tree_prest.yview)
        self.tree_prest.configure(yscrollcommand=scroll_p.set)
        scroll_p.pack(side="right", fill="y")
        self.tree_prest.pack(fill="both", expand=True)

        # Pie
        frame_foot = ctk.CTkFrame(self.tab_prestamo, fg_color="#d6e4f0", height=46)
        frame_foot.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_total_prest_form = ctk.CTkLabel(
            frame_foot, text="TOTAL A PRESTAR: 0 unidades", font=("Arial", 14, "bold"), text_color="#1a5276"
        )
        self.lbl_total_prest_form.pack(side="left", padx=18, pady=8)

        ctk.CTkButton(
            frame_foot, text="💾 Registrar Préstamo", fg_color="#2980b9", hover_color="#1f618d",
            text_color="white", font=("Arial", 13, "bold"), height=36, width=185,
            command=self.guardar_prestamo
        ).pack(side="right", padx=14, pady=6)

    def _buscar_proveedores_prest(self):
        texto = self.ent_buscar_prov_prest.get().strip()
        try:
            filas = self._consultar_proveedores(texto)
            self.mapa_prov_prest = {f"{r[1]} (ID: {r[0]})": (r[0], r[1]) for r in filas}
            opciones = list(self.mapa_prov_prest.keys())
            self.cmb_prov_prest.configure(values=opciones if opciones else ["Sin resultados"])
            self.cmb_prov_prest.set("Seleccione proveedor...")
        except Exception as e:
            messagebox.showerror("Error", f"Error al cargar proveedores:\n{e}")

    def _on_prov_prest_selected(self, choice):
        if hasattr(self, "mapa_prov_prest") and choice in self.mapa_prov_prest:
            self.proveedor_prest_id, self.proveedor_prest_nombre = self.mapa_prov_prest[choice]

    def _agregar_item_prestamo(self):
        item_nom = self.cmb_item_prest.get()
        cant_str = self.ent_cant_prest.get().strip()

        if item_nom not in self.mapa_items_nombre_id:
            messagebox.showwarning("Atención", "Seleccione un ítem válido de la lista.")
            return False

        if not cant_str.isdigit() or int(cant_str) <= 0:
            messagebox.showwarning("Atención", "Ingrese una cantidad entera mayor a 0.")
            return False

        id_it = self.mapa_items_nombre_id[item_nom]
        cant = int(cant_str)

        # Si el ítem ya está en la grilla, sumamos cantidades para mantener prolijidad
        for row_id in self.tree_prest.get_children():
            vals = self.tree_prest.item(row_id, "values")
            if int(vals[0]) == id_it:
                nueva_cant = int(vals[2]) + cant
                self.tree_prest.item(row_id, values=(id_it, item_nom, nueva_cant))
                self.ent_cant_prest.delete(0, "end")
                self._recalcular_total_prestamo_form()
                return True

        self.tree_prest.insert("", "end", values=(id_it, item_nom, cant))
        self.ent_cant_prest.delete(0, "end")
        self._recalcular_total_prestamo_form()
        return True

    def _quitar_item_prestamo(self):
        sel = self.tree_prest.selection()
        if sel:
            self.tree_prest.delete(sel[0])
            self._recalcular_total_prestamo_form()

    def _recalcular_total_prestamo_form(self):
        total = sum(int(self.tree_prest.item(r, "values")[2]) for r in self.tree_prest.get_children())
        self.lbl_total_prest_form.configure(text=f"TOTAL A PRESTAR: {total:,} unidades")

    def guardar_prestamo(self):
        if not self.proveedor_prest_id:
            messagebox.showwarning("Atención", "Seleccione un proveedor para registrar el préstamo.")
            return

        # Si la grilla está vacía pero el usuario cargó cantidad en el campo, lo agregamos automáticamente
        if not self.tree_prest.get_children() and self.ent_cant_prest.get().strip():
            if not self._agregar_item_prestamo():
                return

        items_a_guardar = self.tree_prest.get_children()
        if not items_a_guardar:
            messagebox.showwarning("Atención", "Agregue al menos un ítem para prestar.")
            return

        fecha_sql = self._convertir_fecha_sql(
            self.ent_fecha_prest.get().strip(),
            self.cmb_hora_prest.get(),
            self.cmb_min_prest.get()
        )
        if not fecha_sql:
            messagebox.showerror("Fecha Inválida", "Verifique la fecha del préstamo (formato DD-MM-YYYY).")
            return

        comprobante = self.ent_comp_prest.get().strip() or None
        observaciones = self.ent_obs_prest.get().strip() or None

        try:
            query = """
                INSERT INTO prestamos_proveedores
                (idproveedor, iditem, fecha, comprobante, tipo, prestado, devuelto, observaciones, liquidado, idusuario)
                VALUES (%s, %s, %s, %s, 'PRESTAMO', %s, 0, %s, 0, %s)
            """
            for row_id in items_a_guardar:
                vals = self.tree_prest.item(row_id, "values")
                id_it = int(vals[0])
                cant = int(vals[2])
                self.db.execute_non_query(
                    query,
                    (self.proveedor_prest_id, id_it, fecha_sql, comprobante, cant, observaciones, self.current_user_id)
                )

            messagebox.showinfo("Éxito", f"Préstamo registrado correctamente para {self.proveedor_prest_nombre}.")

            for row_id in items_a_guardar:
                self.tree_prest.delete(row_id)
            self.ent_comp_prest.delete(0, "end")
            self.ent_obs_prest.delete(0, "end")
            self.ent_cant_prest.delete(0, "end")
            self._recalcular_total_prestamo_form()
            self._setear_fechas_actuales()

            if self.proveedor_cc_id == self.proveedor_prest_id:
                self.cargar_ctacte_prestamos()
            if self.proveedor_dev_id == self.proveedor_prest_id:
                self._cargar_pendientes_devolucion()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo registrar el préstamo:\n{e}")

    # =========================================================================
    # SOLAPA 3: REGISTRAR DEVOLUCIÓN
    # =========================================================================
    def _build_tab_devolucion(self):
        # Cabecera
        frame_cab = ctk.CTkFrame(self.tab_devolucion, fg_color="#f8f9fa", corner_radius=6)
        frame_cab.pack(fill="x", padx=10, pady=(8, 6))

        row0 = ctk.CTkFrame(frame_cab, fg_color="transparent")
        row0.pack(fill="x", padx=10, pady=(8, 4))

        ctk.CTkLabel(row0, text="Proveedor:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(0, 6))
        self.ent_buscar_prov_dev = ctk.CTkEntry(row0, placeholder_text="Buscar proveedor...", width=170)
        self.ent_buscar_prov_dev.pack(side="left", padx=4)
        self.ent_buscar_prov_dev.bind("<Return>", lambda e: self._buscar_proveedores_dev())

        ctk.CTkButton(
            row0, text="🔍", width=38, fg_color="#8cb04e", hover_color="#7ba23c",
            text_color="black", command=self._buscar_proveedores_dev
        ).pack(side="left", padx=3)

        self.cmb_prov_dev = ctk.CTkComboBox(
            row0, width=230, values=["Seleccione proveedor..."], command=self._on_prov_dev_selected
        )
        self.cmb_prov_dev.pack(side="left", padx=4)

        ctk.CTkLabel(row0, text="Fecha:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(14, 4))
        self.ent_fecha_dev = ctk.CTkEntry(row0, width=92, placeholder_text="DD-MM-YYYY")
        self.ent_fecha_dev.pack(side="left", padx=2)

        ctk.CTkLabel(row0, text="Hora:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(6, 2))
        self.cmb_hora_dev = ctk.CTkComboBox(row0, values=self.horas_validas, width=60, state="readonly")
        self.cmb_hora_dev.pack(side="left", padx=2)

        ctk.CTkLabel(row0, text="Min:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(4, 2))
        self.cmb_min_dev = ctk.CTkComboBox(row0, values=self.minutos_validas, width=60, state="readonly")
        self.cmb_min_dev.pack(side="left", padx=2)

        row1 = ctk.CTkFrame(frame_cab, fg_color="transparent")
        row1.pack(fill="x", padx=10, pady=(4, 8))

        ctk.CTkLabel(row1, text="N° Comprobante / Remito:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(0, 6))
        self.ent_comp_dev = ctk.CTkEntry(row1, placeholder_text="Ej: DEV-0001", width=150)
        self.ent_comp_dev.pack(side="left", padx=4)

        ctk.CTkLabel(row1, text="Observaciones:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(16, 6))
        self.ent_obs_dev = ctk.CTkEntry(row1, placeholder_text="Ej: Devueltas en buen estado / Entrega parcial...")
        self.ent_obs_dev.pack(side="left", fill="x", expand=True, padx=4)

        # Panel de pendientes actuales del proveedor (click para precargar devolución)
        frame_pend = ctk.CTkFrame(self.tab_devolucion, fg_color="#fff9eb", corner_radius=6, border_width=1, border_color="#f0d9a7")
        frame_pend.pack(fill="x", padx=10, pady=(0, 6))

        ctk.CTkLabel(
            frame_pend,
            text="Artículos actualmente adeudados por el proveedor (haga clic en una fila para precargar la devolución):",
            font=("Arial", 11, "bold"), text_color="#7d5a10"
        ).pack(anchor="w", padx=10, pady=(5, 2))

        frame_tbl_pend = ctk.CTkFrame(frame_pend, fg_color="transparent")
        frame_tbl_pend.pack(fill="x", padx=10, pady=(0, 6))

        cols_pend = ("iditem", "item", "prestado", "devuelto", "pendiente")
        self.tree_pend_dev = ttk.Treeview(frame_tbl_pend, columns=cols_pend, show="headings", height=3, selectmode="browse")
        self.tree_pend_dev.heading("iditem", text="ID")
        self.tree_pend_dev.heading("item", text="Ítem")
        self.tree_pend_dev.heading("prestado", text="Prestado")
        self.tree_pend_dev.heading("devuelto", text="Devuelto")
        self.tree_pend_dev.heading("pendiente", text="Pendiente de Devolución")

        self.tree_pend_dev.column("iditem", anchor="center", width=55)
        self.tree_pend_dev.column("item", anchor="w", width=220)
        self.tree_pend_dev.column("prestado", anchor="e", width=95)
        self.tree_pend_dev.column("devuelto", anchor="e", width=95)
        self.tree_pend_dev.column("pendiente", anchor="e", width=165)

        scroll_pend = ttk.Scrollbar(frame_tbl_pend, orient="vertical", command=self.tree_pend_dev.yview)
        self.tree_pend_dev.configure(yscrollcommand=scroll_pend.set)
        scroll_pend.pack(side="right", fill="y")
        self.tree_pend_dev.pack(fill="x", expand=True)
        self.tree_pend_dev.bind("<<TreeviewSelect>>", self._on_pendiente_dev_click)

        # Barra de carga de ítem devuelto
        frame_add_d = ctk.CTkFrame(self.tab_devolucion, fg_color="#edf2f7", corner_radius=6)
        frame_add_d.pack(fill="x", padx=10, pady=(0, 6))

        ctk.CTkLabel(frame_add_d, text="Ítem Devuelto:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(12, 6), pady=8)
        self.cmb_item_dev = ctk.CTkComboBox(
            frame_add_d, values=[], width=185, state="readonly",
            command=lambda _: self._actualizar_label_adeuda_dev()
        )
        self.cmb_item_dev.pack(side="left", padx=4, pady=8)

        self.lbl_adeuda_item_dev = ctk.CTkLabel(
            frame_add_d, text="Adeuda: 0", font=("Arial", 12, "bold"), text_color="#b03a2e"
        )
        self.lbl_adeuda_item_dev.pack(side="left", padx=(8, 10), pady=8)

        ctk.CTkLabel(frame_add_d, text="Cant. Devuelta:", font=("Arial", 12, "bold"), text_color="black").pack(side="left", padx=(4, 6), pady=8)
        self.ent_cant_dev = ctk.CTkEntry(frame_add_d, width=85, placeholder_text="Ej: 20")
        self.ent_cant_dev.pack(side="left", padx=4, pady=8)
        self.ent_cant_dev.bind("<Return>", lambda e: self._agregar_item_devolucion())

        ctk.CTkButton(
            frame_add_d, text="➕ Agregar a Devolución", fg_color="#27ae60", hover_color="#1e8449",
            text_color="white", font=("Arial", 12, "bold"), width=165,
            command=self._agregar_item_devolucion
        ).pack(side="left", padx=(10, 6), pady=8)

        ctk.CTkButton(
            frame_add_d, text="❌ Quitar", fg_color="#e74c3c", hover_color="#c0392b",
            text_color="white", font=("Arial", 12, "bold"), width=90,
            command=self._quitar_item_devolucion
        ).pack(side="left", padx=4, pady=8)

        # Grilla de ítems a devolver
        frame_tbl_d = ctk.CTkFrame(self.tab_devolucion, fg_color="transparent")
        frame_tbl_d.pack(fill="both", expand=True, padx=10, pady=(0, 8))

        cols_d = ("iditem", "item", "cantidad", "saldo_restante")
        self.tree_dev = ttk.Treeview(frame_tbl_d, columns=cols_d, show="headings", selectmode="browse")
        self.tree_dev.heading("iditem", text="ID Ítem")
        self.tree_dev.heading("item", text="Artículo / Ítem")
        self.tree_dev.heading("cantidad", text="Cant. Devuelta")
        self.tree_dev.heading("saldo_restante", text="Saldo Restante Estimado")

        self.tree_dev.column("iditem", anchor="center", width=80)
        self.tree_dev.column("item", anchor="w", width=290)
        self.tree_dev.column("cantidad", anchor="e", width=130)
        self.tree_dev.column("saldo_restante", anchor="e", width=160)

        scroll_d = ttk.Scrollbar(frame_tbl_d, orient="vertical", command=self.tree_dev.yview)
        self.tree_dev.configure(yscrollcommand=scroll_d.set)
        scroll_d.pack(side="right", fill="y")
        self.tree_dev.pack(fill="both", expand=True)

        # Pie
        frame_foot_d = ctk.CTkFrame(self.tab_devolucion, fg_color="#d6e4f0", height=46)
        frame_foot_d.pack(fill="x", padx=10, pady=(0, 6))

        self.lbl_total_dev_form = ctk.CTkLabel(
            frame_foot_d, text="TOTAL A DEVOLVER: 0 unidades", font=("Arial", 14, "bold"), text_color="#1e8449"
        )
        self.lbl_total_dev_form.pack(side="left", padx=18, pady=8)

        ctk.CTkButton(
            frame_foot_d, text="💾 Registrar Devolución", fg_color="#27ae60", hover_color="#1e8449",
            text_color="white", font=("Arial", 13, "bold"), height=36, width=190,
            command=self.guardar_devolucion
        ).pack(side="right", padx=14, pady=6)

    def _buscar_proveedores_dev(self):
        texto = self.ent_buscar_prov_dev.get().strip()
        try:
            filas = self._consultar_proveedores(texto)
            self.mapa_prov_dev = {f"{r[1]} (ID: {r[0]})": (r[0], r[1]) for r in filas}
            opciones = list(self.mapa_prov_dev.keys())
            self.cmb_prov_dev.configure(values=opciones if opciones else ["Sin resultados"])
            self.cmb_prov_dev.set("Seleccione proveedor...")
        except Exception as e:
            messagebox.showerror("Error", f"Error al cargar proveedores:\n{e}")

    def _on_prov_dev_selected(self, choice):
        if hasattr(self, "mapa_prov_dev") and choice in self.mapa_prov_dev:
            self.proveedor_dev_id, self.proveedor_dev_nombre = self.mapa_prov_dev[choice]
            for r in self.tree_dev.get_children():
                self.tree_dev.delete(r)
            self._recalcular_total_dev_form()
            self._cargar_pendientes_devolucion()

    def _cargar_pendientes_devolucion(self):
        for r in self.tree_pend_dev.get_children():
            self.tree_pend_dev.delete(r)
        self.pendientes_dev_map = {}

        if not self.proveedor_dev_id or not self.db:
            self._actualizar_label_adeuda_dev()
            return

        try:
            query = """
                SELECT i.id, i.nombre, COALESCE(SUM(p.prestado), 0), COALESCE(SUM(p.devuelto), 0)
                FROM prestamos_proveedores p
                JOIN items_prestamo i ON p.iditem = i.id
                WHERE p.idproveedor = %s AND p.liquidado = 0
                GROUP BY i.id, i.nombre
                ORDER BY i.nombre ASC
            """
            filas = self.db.execute_query(query, (self.proveedor_dev_id,)) or []
            for r in filas:
                id_it, nom_it, tot_p, tot_d = r[0], r[1], int(r[2] or 0), int(r[3] or 0)
                pend = tot_p - tot_d
                self.pendientes_dev_map[id_it] = pend
                if pend > 0:
                    self.tree_pend_dev.insert("", "end", values=(id_it, nom_it, tot_p, tot_d, pend))
        except Exception as e:
            print(f"Error al cargar pendientes de devolución: {e}")

        self._actualizar_label_adeuda_dev()

    def _actualizar_label_adeuda_dev(self):
        if not hasattr(self, "lbl_adeuda_item_dev"):
            return
        item_nom = self.cmb_item_dev.get()
        id_it = self.mapa_items_nombre_id.get(item_nom)
        adeuda = self.pendientes_dev_map.get(id_it, 0) if id_it is not None else 0
        self.lbl_adeuda_item_dev.configure(
            text=f"Adeuda: {adeuda}",
            text_color="#b03a2e" if adeuda > 0 else "#1e8449"
        )

    def _on_pendiente_dev_click(self, event):
        sel = self.tree_pend_dev.selection()
        if not sel:
            return
        vals = self.tree_pend_dev.item(sel[0], "values")
        nom_it = vals[1]
        pend = vals[4]
        if nom_it in self.mapa_items_nombre_id:
            self.cmb_item_dev.set(nom_it)
            self._actualizar_label_adeuda_dev()
            self.ent_cant_dev.delete(0, "end")
            self.ent_cant_dev.insert(0, str(pend))

    def _agregar_item_devolucion(self):
        if not self.proveedor_dev_id:
            messagebox.showwarning("Atención", "Seleccione un proveedor primero.")
            return False

        item_nom = self.cmb_item_dev.get()
        cant_str = self.ent_cant_dev.get().strip()

        if item_nom not in self.mapa_items_nombre_id:
            messagebox.showwarning("Atención", "Seleccione un ítem válido.")
            return False

        if not cant_str.isdigit() or int(cant_str) <= 0:
            messagebox.showwarning("Atención", "Ingrese una cantidad entera mayor a 0.")
            return False

        id_it = self.mapa_items_nombre_id[item_nom]
        cant = int(cant_str)
        adeuda_actual = self.pendientes_dev_map.get(id_it, 0)

        # Calcular cuánto ya estaba staged en la grilla para este mismo ítem
        ya_en_grilla = 0
        fila_existente = None
        for row_id in self.tree_dev.get_children():
            vals = self.tree_dev.item(row_id, "values")
            if int(vals[0]) == id_it:
                ya_en_grilla = int(vals[2])
                fila_existente = row_id
                break

        total_devolver_item = ya_en_grilla + cant
        if total_devolver_item > adeuda_actual:
            continuar = messagebox.askyesno(
                "Atención - Cantidad Excedida",
                f"El proveedor '{self.proveedor_dev_nombre}' actualmente adeuda {adeuda_actual} unidad(es) de '{item_nom}'.\n"
                f"Con esta carga estaría devolviendo {total_devolver_item} unidad(es) (excedente de {total_devolver_item - adeuda_actual}).\n\n"
                "¿Desea agregar esta devolución igualmente?",
                icon="warning"
            )
            if not continuar:
                return False

        saldo_restante = adeuda_actual - total_devolver_item
        if fila_existente:
            self.tree_dev.item(fila_existente, values=(id_it, item_nom, total_devolver_item, saldo_restante))
        else:
            self.tree_dev.insert("", "end", values=(id_it, item_nom, total_devolver_item, saldo_restante))

        self.ent_cant_dev.delete(0, "end")
        self._recalcular_total_dev_form()
        return True

    def _quitar_item_devolucion(self):
        sel = self.tree_dev.selection()
        if sel:
            self.tree_dev.delete(sel[0])
            self._recalcular_total_dev_form()

    def _recalcular_total_dev_form(self):
        total = sum(int(self.tree_dev.item(r, "values")[2]) for r in self.tree_dev.get_children())
        self.lbl_total_dev_form.configure(text=f"TOTAL A DEVOLVER: {total:,} unidades")

    def guardar_devolucion(self):
        if not self.proveedor_dev_id:
            messagebox.showwarning("Atención", "Seleccione un proveedor para registrar la devolución.")
            return

        if not self.tree_dev.get_children() and self.ent_cant_dev.get().strip():
            if not self._agregar_item_devolucion():
                return

        items_a_guardar = self.tree_dev.get_children()
        if not items_a_guardar:
            messagebox.showwarning("Atención", "Agregue al menos un ítem devuelto.")
            return

        fecha_sql = self._convertir_fecha_sql(
            self.ent_fecha_dev.get().strip(),
            self.cmb_hora_dev.get(),
            self.cmb_min_dev.get()
        )
        if not fecha_sql:
            messagebox.showerror("Fecha Inválida", "Verifique la fecha de devolución (formato DD-MM-YYYY).")
            return

        comprobante = self.ent_comp_dev.get().strip() or None
        observaciones = self.ent_obs_dev.get().strip() or None

        try:
            query = """
                INSERT INTO prestamos_proveedores
                (idproveedor, iditem, fecha, comprobante, tipo, prestado, devuelto, observaciones, liquidado, idusuario)
                VALUES (%s, %s, %s, %s, 'DEVOLUCION', 0, %s, %s, 0, %s)
            """
            for row_id in items_a_guardar:
                vals = self.tree_dev.item(row_id, "values")
                id_it = int(vals[0])
                cant = int(vals[2])
                self.db.execute_non_query(
                    query,
                    (self.proveedor_dev_id, id_it, fecha_sql, comprobante, cant, observaciones, self.current_user_id)
                )

            messagebox.showinfo("Éxito", f"Devolución registrada correctamente para {self.proveedor_dev_nombre}.")

            for row_id in items_a_guardar:
                self.tree_dev.delete(row_id)
            self.ent_comp_dev.delete(0, "end")
            self.ent_obs_dev.delete(0, "end")
            self.ent_cant_dev.delete(0, "end")
            self._recalcular_total_dev_form()
            self._setear_fechas_actuales()

            self._cargar_pendientes_devolucion()
            if self.proveedor_cc_id == self.proveedor_dev_id:
                self.cargar_ctacte_prestamos()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo registrar la devolución:\n{e}")

    # =========================================================================
    # SOLAPA 4: ABM DE ÍTEMS PRESTABLES
    # =========================================================================
    def _build_tab_items(self):
        # Panel izquierdo: Formulario
        frame_form = ctk.CTkFrame(self.tab_items, width=320, fg_color="#f8f9fa", corner_radius=8, border_width=1, border_color="#e9ecef")
        frame_form.pack(side="left", fill="y", padx=12, pady=12)
        frame_form.pack_propagate(False)

        ctk.CTkLabel(frame_form, text="ÍTEMS PRESTABLES", font=("Arial", 16, "bold"), text_color="#4d5433").pack(pady=(18, 12), padx=15, anchor="w")

        ctk.CTkLabel(frame_form, text="Nombre del Ítem:", font=("Arial", 12, "bold"), text_color="black").pack(pady=(8, 2), padx=15, anchor="w")
        self.ent_item_nombre = ctk.CTkEntry(frame_form, width=285, height=34, placeholder_text="Ej: Bolsas, Ponchadas, Bolsones...")
        self.ent_item_nombre.pack(padx=15, pady=(0, 10))

        ctk.CTkLabel(frame_form, text="Descripción (opcional):", font=("Arial", 12, "bold"), text_color="black").pack(pady=(4, 2), padx=15, anchor="w")
        self.ent_item_desc = ctk.CTkEntry(frame_form, width=285, height=34, placeholder_text="Detalle o aclaración...")
        self.ent_item_desc.pack(padx=15, pady=(0, 18))

        self.btn_guardar_item = ctk.CTkButton(
            frame_form, text="GUARDAR ÍTEM", fg_color="#4d5433", hover_color="#3b4026",
            text_color="white", font=("Arial", 13, "bold"), height=38, command=self._guardar_item
        )
        self.btn_guardar_item.pack(fill="x", padx=15, pady=5)

        ctk.CTkButton(
            frame_form, text="CANCELAR", fg_color="#e2e6ea", hover_color="#dae0e5",
            text_color="black", font=("Arial", 13, "bold"), height=34, command=self._limpiar_form_item
        ).pack(fill="x", padx=15, pady=5)

        ctk.CTkButton(
            frame_form, text="ELIMINAR / DESACTIVAR", fg_color="#dc3545", hover_color="#bd2130",
            text_color="white", font=("Arial", 13, "bold"), height=34, command=self._eliminar_item
        ).pack(fill="x", padx=15, pady=(18, 5))

        # Panel derecho: Grilla
        frame_tbl = ctk.CTkFrame(self.tab_items, fg_color="white")
        frame_tbl.pack(side="right", fill="both", expand=True, padx=(0, 12), pady=12)

        cols = ("id", "nombre", "descripcion", "fecha_alta")
        self.tree_items = ttk.Treeview(frame_tbl, columns=cols, show="headings", selectmode="browse")
        self.tree_items.heading("id", text="ID")
        self.tree_items.heading("nombre", text="ÍTEM")
        self.tree_items.heading("descripcion", text="DESCRIPCIÓN")
        self.tree_items.heading("fecha_alta", text="FECHA ALTA")

        self.tree_items.column("id", width=60, anchor="center")
        self.tree_items.column("nombre", width=180, anchor="w")
        self.tree_items.column("descripcion", width=280, anchor="w")
        self.tree_items.column("fecha_alta", width=140, anchor="center")

        scroll_i = ttk.Scrollbar(frame_tbl, orient="vertical", command=self.tree_items.yview)
        self.tree_items.configure(yscrollcommand=scroll_i.set)
        scroll_i.pack(side="right", fill="y")
        self.tree_items.pack(side="left", fill="both", expand=True)
        self.tree_items.bind("<<TreeviewSelect>>", self._on_item_seleccionado)

    def _refrescar_grilla_items(self):
        if not hasattr(self, "tree_items"):
            return
        for r in self.tree_items.get_children():
            self.tree_items.delete(r)
        for id_it, nombre, desc, f_alta in self.items_activos:
            f_str = f_alta.strftime("%d-%m-%Y %H:%M") if isinstance(f_alta, datetime.datetime) else str(f_alta or "-")
            self.tree_items.insert("", "end", values=(id_it, nombre, desc, f_str))

    def _on_item_seleccionado(self, event):
        sel = self.tree_items.selection()
        if not sel:
            return
        vals = self.tree_items.item(sel[0], "values")
        self.item_selected_id = int(vals[0])
        self.ent_item_nombre.delete(0, "end")
        self.ent_item_nombre.insert(0, vals[1])
        self.ent_item_desc.delete(0, "end")
        self.ent_item_desc.insert(0, vals[2])
        self.btn_guardar_item.configure(text="ACTUALIZAR ÍTEM", fg_color="#8cb04e", hover_color="#769641", text_color="black")

    def _limpiar_form_item(self):
        self.item_selected_id = None
        self.ent_item_nombre.delete(0, "end")
        self.ent_item_desc.delete(0, "end")
        self.btn_guardar_item.configure(text="GUARDAR ÍTEM", fg_color="#4d5433", hover_color="#3b4026", text_color="white")
        self.tree_items.selection_remove(self.tree_items.selection())

    def _guardar_item(self):
        nombre = self.ent_item_nombre.get().strip()
        desc = self.ent_item_desc.get().strip() or None

        if not nombre:
            messagebox.showwarning("Atención", "El nombre del ítem es obligatorio.")
            return

        if len(nombre) > 100:
            messagebox.showwarning("Atención", "El nombre del ítem no puede superar los 100 caracteres.")
            return

        try:
            if self.item_selected_id is None:
                # Verificar si ya existe (activo o inactivo)
                existe = self.db.execute_query(
                    "SELECT id, activo FROM items_prestamo WHERE LOWER(nombre) = LOWER(%s)", (nombre,)
                )
                if existe:
                    id_ex, activo_ex = existe[0]
                    if activo_ex == 1:
                        messagebox.showwarning("Duplicado", f"Ya existe un ítem activo llamado '{nombre}'.")
                        return
                    self.db.execute_non_query(
                        "UPDATE items_prestamo SET nombre = %s, descripcion = %s, activo = 1 WHERE id = %s",
                        (nombre, desc, id_ex)
                    )
                    msg = f"Ítem '{nombre}' reactivado correctamente."
                else:
                    self.db.execute_non_query(
                        "INSERT INTO items_prestamo (nombre, descripcion, activo) VALUES (%s, %s, 1)",
                        (nombre, desc)
                    )
                    msg = f"Ítem '{nombre}' creado correctamente."
            else:
                duplicado = self.db.execute_query(
                    "SELECT id FROM items_prestamo WHERE LOWER(nombre) = LOWER(%s) AND id <> %s",
                    (nombre, self.item_selected_id)
                )
                if duplicado:
                    messagebox.showwarning("Duplicado", f"Ya existe otro ítem llamado '{nombre}'.")
                    return
                self.db.execute_non_query(
                    "UPDATE items_prestamo SET nombre = %s, descripcion = %s WHERE id = %s",
                    (nombre, desc, self.item_selected_id)
                )
                msg = "Ítem actualizado correctamente."

            self._limpiar_form_item()
            self._cargar_items_activos()
            messagebox.showinfo("Éxito", msg)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el ítem:\n{e}")

    def _eliminar_item(self):
        if self.item_selected_id is None:
            messagebox.showwarning("Atención", "Seleccione un ítem de la lista para eliminar o desactivar.")
            return

        try:
            usos = self.db.execute_query(
                "SELECT COUNT(*) FROM prestamos_proveedores WHERE iditem = %s", (self.item_selected_id,)
            )
            cant_usos = usos[0][0] if usos else 0

            if cant_usos > 0:
                if not messagebox.askyesno(
                    "Confirmar Desactivación",
                    f"Este ítem tiene {cant_usos} movimiento(s) histórico(s).\n"
                    "Se desactivará para que no aparezca en nuevas cargas pero se conservará el historial.\n¿Continuar?"
                ):
                    return
                self.db.execute_non_query("UPDATE items_prestamo SET activo = 0 WHERE id = %s", (self.item_selected_id,))
                msg = "Ítem desactivado correctamente (historial conservado)."
            else:
                if not messagebox.askyesno("Confirmar Baja", "¿Está seguro de eliminar permanentemente este ítem?"):
                    return
                self.db.execute_non_query("DELETE FROM items_prestamo WHERE id = %s", (self.item_selected_id,))
                msg = "Ítem eliminado correctamente."

            self._limpiar_form_item()
            self._cargar_items_activos()
            messagebox.showinfo("Éxito", msg)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo eliminar el ítem:\n{e}")


class SaldosGlobalesModal(ctk.CTkToplevel):
    """Ventana resumen con todos los proveedores que tienen artículos pendientes de devolución."""

    def __init__(self, parent, db_connection):
        super().__init__(parent)
        self.db = db_connection
        self.datos_globales = []

        self.title("Saldos Globales de Préstamos Pendientes")
        self.geometry("760x480")
        self.configure(fg_color="white")
        self.grab_set()

        ctk.CTkLabel(
            self, text="RESUMEN GLOBAL - ARTÍCULOS PENDIENTES POR PROVEEDOR",
            font=("Arial", 15, "bold"), text_color="#1a5276"
        ).pack(pady=(12, 4))
        ctk.CTkLabel(
            self, text="Proveedores con saldo abierto distinto de cero en préstamos de artículos.",
            font=("Arial", 11), text_color="gray"
        ).pack(pady=(0, 8))

        frame_tbl = ctk.CTkFrame(self, fg_color="transparent")
        frame_tbl.pack(fill="both", expand=True, padx=16, pady=6)

        cols = ("proveedor", "item", "prestado", "devuelto", "pendiente")
        self.tree = ttk.Treeview(frame_tbl, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("proveedor", text="Proveedor")
        self.tree.heading("item", text="Ítem")
        self.tree.heading("prestado", text="Prestado")
        self.tree.heading("devuelto", text="Devuelto")
        self.tree.heading("pendiente", text="Saldo Pendiente")

        self.tree.column("proveedor", anchor="w", width=250)
        self.tree.column("item", anchor="w", width=160)
        self.tree.column("prestado", anchor="e", width=95)
        self.tree.column("devuelto", anchor="e", width=95)
        self.tree.column("pendiente", anchor="e", width=115)

        scroll_y = ttk.Scrollbar(frame_tbl, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)

        frame_bot = ctk.CTkFrame(self, fg_color="transparent")
        frame_bot.pack(fill="x", padx=16, pady=(6, 12))

        self.lbl_resumen = ctk.CTkLabel(frame_bot, text="Total pendiente global: 0 unid.", font=("Arial", 12, "bold"), text_color="#1a5276")
        self.lbl_resumen.pack(side="left")

        ctk.CTkButton(
            frame_bot, text="Cerrar", fg_color="#6c757d", hover_color="#5a6268",
            text_color="white", width=90, command=self.destroy
        ).pack(side="right", padx=(6, 0))

        ctk.CTkButton(
            frame_bot, text="📊 Exportar Excel", fg_color="#107c41", hover_color="#0b582e",
            text_color="white", font=("Arial", 12, "bold"), width=140,
            command=self._exportar_excel
        ).pack(side="right", padx=6)

        self._cargar_datos()

    def _cargar_datos(self):
        try:
            query = """
                SELECT pr.proveedor, i.nombre,
                       COALESCE(SUM(p.prestado), 0) AS tot_prest,
                       COALESCE(SUM(p.devuelto), 0) AS tot_dev,
                       COALESCE(SUM(p.prestado), 0) - COALESCE(SUM(p.devuelto), 0) AS saldo
                FROM prestamos_proveedores p
                JOIN proveedores pr ON p.idproveedor = pr.id
                JOIN items_prestamo i ON p.iditem = i.id
                WHERE p.liquidado = 0
                GROUP BY pr.id, pr.proveedor, i.id, i.nombre
                HAVING saldo <> 0
                ORDER BY pr.proveedor ASC, i.nombre ASC
            """
            filas = self.db.execute_query(query) or []
            self.datos_globales = filas
            total_pend = 0
            for f in filas:
                saldo = int(f[4] or 0)
                total_pend += saldo
                self.tree.insert("", "end", values=(f[0], f[1], int(f[2] or 0), int(f[3] or 0), saldo))
            self.lbl_resumen.configure(text=f"Total pendiente global: {total_pend:,} unidades ({len(filas)} líneas)")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudieron cargar los saldos globales:\n{e}", parent=self)

    def _exportar_excel(self):
        if not self.datos_globales:
            messagebox.showinfo("Exportar", "No hay saldos pendientes para exportar.", parent=self)
            return
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill
            from openpyxl.utils import get_column_letter
        except ImportError:
            messagebox.showerror("Error", "Falta la librería openpyxl.", parent=self)
            return

        filepath = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Archivos de Excel", "*.xlsx")],
            title="Guardar saldos globales de préstamos...",
            initialfile="Saldos_Globales_Prestamos.xlsx",
            parent=self
        )
        if not filepath:
            return

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Saldos Pendientes"

        font_h = Font(bold=True, color="FFFFFF")
        fill_h = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")

        headers = ["Proveedor", "Ítem", "Prestado", "Devuelto", "Saldo Pendiente"]
        ws.append(headers)
        for idx in range(1, 6):
            ws.cell(row=1, column=idx).font = font_h
            ws.cell(row=1, column=idx).fill = fill_h

        for f in self.datos_globales:
            ws.append([f[0], f[1], int(f[2] or 0), int(f[3] or 0), int(f[4] or 0)])

        for col in ws.columns:
            col_l = get_column_letter(col[0].column)
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[col_l].width = max(max_len + 3, 12)

        try:
            wb.save(filepath)
            messagebox.showinfo("Éxito", f"Reporte global exportado:\n{filepath}", parent=self)
            try:
                os.startfile(filepath)
            except AttributeError:
                pass
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el archivo:\n{e}", parent=self)
