import datetime
from tkinter import messagebox, ttk, PhotoImage  # Añadido PhotoImage nativo
import customtkinter as ctk
import pymysql

# Configuración estética global (Tema oscuro y moderno)
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class DatabaseContext:
    """Manejador estático de la configuración de conexión a MySQL"""

    config = {}

    @classmethod
    def get_connection(cls):
        return pymysql.connect(
            host=cls.config.get("host", "localhost"),
            user=cls.config.get("user", "root"),
            password=cls.config.get("password", ""),
            database=cls.config.get("database", ""),
            cursorclass=pymysql.cursors.DictCursor,
        )


class LoginWindow(ctk.CTk):
    """Pantalla inicial de Login para configurar la conexión a MySQL"""

    def __init__(self, on_success_callback):
        super().__init__()
        self.on_success_callback = on_success_callback

        self.title("Acceso al Sistema de Control de Impresión")
        
        # Centrar la pantalla de login dinámicamente según la resolución del monitor
        width_window = 400
        height_window = 500
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        pos_x = int((screen_width / 2) - (width_window / 2))
        pos_y = int((screen_height / 2) - (height_window / 2))
        
        self.geometry(f"{width_window}x{height_window}+{pos_x}+{pos_y}")
        self.resizable(False, False)

        # Contenedor Principal Centrado
        self.frame = ctk.CTkFrame(self, corner_radius=15)
        self.frame.pack(pady=40, padx=40, fill="both", expand=True)

        self.title_label = ctk.CTkLabel(
            self.frame,
            text="Conexión MySQL",
            font=ctk.CTkFont(size=24, weight="bold"),
        )
        self.title_label.pack(pady=(30, 20))

        # Campos de entrada de datos
        self.entry_host = ctk.CTkEntry(
            self.frame, placeholder_text="Host (ej. localhost)", width=240
        )
        self.entry_host.insert(0, "localhost")
        self.entry_host.pack(pady=10)

        self.entry_user = ctk.CTkEntry(
            self.frame, placeholder_text="Usuario", width=240
        )
        self.entry_user.insert(0, "root")
        self.entry_user.pack(pady=10)

        self.entry_pass = ctk.CTkEntry(
            self.frame, placeholder_text="Contraseña", show="*", width=240
        )
        self.entry_pass.pack(pady=10)

        self.entry_db = ctk.CTkEntry(
            self.frame, placeholder_text="Base de Datos", width=240
        )
        self.entry_db.pack(pady=10)

        # Botón Conectar
        self.btn_connect = ctk.CTkButton(
            self.frame,
            text="Conectar",
            command=self.attempt_login,
            font=ctk.CTkFont(weight="bold"),
        )
        self.btn_connect.pack(pady=(30, 20))

    def attempt_login(self):
        config = {
            "host": self.entry_host.get(),
            "user": self.entry_user.get(),
            "password": self.entry_pass.get(),
            "database": self.entry_db.get(),
        }

        try:
            conn = pymysql.connect(
                host=config["host"],
                user=config["user"],
                password=config["password"],
                database=config["database"],
            )
            conn.close()
            DatabaseContext.config = config
        except Exception as e:
            messagebox.showerror(
                "Error de Conexión",
                f"No se pudo conectar a la base de datos:\n{e}",
            )
            return

        self.destroy()
        self.on_success_callback()


class MainWindow(ctk.CTk):
    """Ventana Principal con menú lateral de navegación"""

    def __init__(self):
        super().__init__()

        self.title("Panel de Control de Impresiones")
        
        # Forzar que la ventana principal aparezca maximizada desde el inicio
        self.after(0, lambda: self.state("zoomed"))
        self.minsize(1000, 600)

        # GENERACIÓN DE ICONOS DE COLOR REAL (Corregido usando PhotoImage nativo de tkinter)
        self.icons = {}
        colores_estado = {
            "impreso": "#2ecc71",       # Verde OK
            "bloqueado": "#e74c3c",      # Rojo Cancelado
            "pin_incorrecto": "#f1c40f", # Amarillo PIN
            "pendiente": "#3498db",      # Azul Espera
            "defecto": "#7f8c8d"         # Gris
        }
        
        # Generamos bloques limpios de color real de 12x12 píxeles
        for key, color in colores_estado.items():
            img = PhotoImage(width=12, height=12)
            img.tk.call(img, "put", color, "-to", 0, 0, 12, 12)
            self.icons[key] = img

        # Configurar Estilos Nativos para corregir el fondo del Treeview a modo Oscuro
        style = ttk.Style()
        style.theme_use("default")
        
        style.configure("Treeview",
                        background="#2a2a2a",
                        foreground="#ffffff",
                        rowheight=28,
                        fieldbackground="#2a2a2a",
                        bordercolor="#1e1e1e",
                        borderwidth=0)
        style.map("Treeview", background=[("selected", "#1f538d")])
        
        style.configure("Treeview.Heading",
                        background="#333333",
                        foreground="#ffffff",
                        relief="flat")
        style.map("Treeview.Heading", background=[("active", "#444444")])

        # Configurar Grid Layout (Columna 0 para menú, Columna 1 para pantallas)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- MENÚ LATERAL ---
        self.sidebar_frame = ctk.CTkFrame(self, width=220, corner_radius=0)
        self.sidebar_frame.grid(row=0, column=0, sticky="nsew")
        self.sidebar_frame.grid_rowconfigure(5, weight=1)

        self.logo_label = ctk.CTkLabel(
            self.sidebar_frame,
            text="Print Manager",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.logo_label.grid(row=0, column=0, padx=20, pady=30)

        # Botones del menú lateral
        self.btn_log = ctk.CTkButton(
            self.sidebar_frame,
            text="Log Impresiones",
            fg_color="transparent",
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            anchor="w",
            command=self.show_log_view,
        )
        self.btn_log.grid(row=1, column=0, padx=20, pady=10, sticky="ew")

        self.btn_restricciones = ctk.CTkButton(
            self.sidebar_frame,
            text="Establecer Restricciones",
            fg_color="transparent",
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            anchor="w",
            command=self.show_restricciones_view,
        )
        self.btn_restricciones.grid(
            row=2, column=0, padx=20, pady=10, sticky="ew"
        )

        self.btn_usuarios = ctk.CTkButton(
            self.sidebar_frame,
            text="Gestión de Usuarios",
            fg_color="transparent",
            text_color=("gray10", "gray90"),
            hover_color=("gray70", "gray30"),
            anchor="w",
            command=self.show_usuarios_view,
        )
        self.btn_usuarios.grid(row=3, column=0, padx=20, pady=10, sticky="ew")

        self.btn_salir = ctk.CTkButton(
            self.sidebar_frame,
            text="Salir",
            fg_color="#d9534f",
            hover_color="#c9302c",
            command=self.quit,
        )
        self.btn_salir.grid(row=6, column=0, padx=20, pady=20, sticky="ew")

        # --- CONTENEDOR CENTRAL DE VISTAS ---
        self.content_frame = ctk.CTkFrame(
            self, fg_color="transparent", corner_radius=0
        )
        self.content_frame.grid(row=0, column=1, sticky="nsew", padx=20, pady=20)

        self.current_view = None
        self.show_log_view()

    def clear_content_frame(self):
        if self.current_view is not None:
            self.current_view.destroy()

    def set_active_button(self, active_button):
        for btn in [self.btn_log, self.btn_restricciones, self.btn_usuarios]:
            btn.configure(fg_color="transparent")
        active_button.configure(fg_color=("gray80", "gray25"))

    def show_log_view(self):
        self.set_active_button(self.btn_log)
        self.clear_content_frame()
        self.current_view = LogImpresionesView(self.content_frame, self.icons)
        self.current_view.pack(fill="both", expand=True)

    def show_restricciones_view(self):
        self.set_active_button(self.btn_restricciones)
        self.clear_content_frame()
        self.current_view = RestriccionesView(self.content_frame)
        self.current_view.pack(fill="both", expand=True)

    def show_usuarios_view(self):
        self.set_active_button(self.btn_usuarios)
        self.clear_content_frame()
        self.current_view = UsuariosView(self.content_frame)
        self.current_view.pack(fill="both", expand=True)


# =============================================================================
# VISTA 1: LOG IMPRESIONES (Con columna de árbol nativo para imágenes en color)
# =============================================================================
class LogImpresionesView(ctk.CTkFrame):

    def __init__(self, parent, icons):
        super().__init__(parent, fg_color="transparent")
        self.icons = icons

        lbl = ctk.CTkLabel(
            self, text="Log de Impresiones", font=ctk.CTkFont(size=18, weight="bold")
        )
        lbl.pack(anchor="w", pady=(0, 10))

        # Panel Superior de Filtros
        filter_box = ctk.CTkFrame(self)
        filter_box.pack(fill="x", pady=10, padx=5)

        # Filtros
        self.f_impresora = ctk.CTkEntry(filter_box, placeholder_text="Filtro Impresora", width=140)
        self.f_impresora.grid(row=0, column=0, padx=10, pady=10)

        self.f_usuario = ctk.CTkEntry(filter_box, placeholder_text="Filtro Usuario", width=140)
        self.f_usuario.grid(row=0, column=1, padx=10, pady=10)

        self.f_hostname = ctk.CTkEntry(filter_box, placeholder_text="Filtro Hostname", width=140)
        self.f_hostname.grid(row=0, column=2, padx=10, pady=10)

        self.f_estado = ctk.CTkComboBox(
            filter_box,
            values=["TODOS", "pendiente", "impreso", "bloqueado", "pin_incorrecto"],
            width=140,
        )
        self.f_estado.grid(row=0, column=3, padx=10, pady=10)

        self.f_desde = ctk.CTkEntry(filter_box, placeholder_text="Desde (AAAA-MM-DD)", width=150)
        self.f_desde.grid(row=1, column=0, padx=10, pady=10)

        self.f_hasta = ctk.CTkEntry(filter_box, placeholder_text="Hasta (AAAA-MM-DD)", width=150)
        self.f_hasta.grid(row=1, column=1, padx=10, pady=10)

        self.btn_buscar = ctk.CTkButton(filter_box, text="Buscar / Refrescar", command=self.cargar_datos)
        self.btn_buscar.grid(row=1, column=2, columnspan=2, padx=10, pady=10, sticky="ew")

        # Configuración de la Tabla utilizando la estructura de Árbol Nativo (columna #0) para la Imagen
        table_frame = ctk.CTkFrame(self)
        table_frame.pack(fill="both", expand=True, pady=10)

        columns = (
            "codigo",
            "fecha",
            "impresora",
            "empleado",
            "ip",
            "hostname",
            "usuario",
            "titulo",
            "paginas",
            "estado",
        )
        
        self.tree = ttk.Treeview(table_frame, columns=columns, show="tree headings")

        # Configuración de la columna oculta del árbol (alojará el cuadro de color real)
        self.tree.heading("#0", text="ST")
        self.tree.column("#0", width=45, anchor="center", stretch=False)

        for col in columns:
            self.tree.heading(col, text=col.capitalize())
            self.tree.column(col, width=105, anchor="center")

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.cargar_datos()

    def cargar_datos(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

        query = "SELECT * FROM impresiones_log WHERE 1=1"
        params = []

        if self.f_impresora.get():
            query += " AND impresora LIKE %s"
            params.append(f"%{self.f_impresora.get()}%")
        if self.f_usuario.get():
            query += " AND usuario LIKE %s"
            params.append(f"%{self.f_usuario.get()}%")
        if self.f_hostname.get():
            query += " AND hostname LIKE %s"
            params.append(f"%{self.f_hostname.get()}%")
        if self.f_estado.get() and self.f_estado.get() != "TODOS":
            query += " AND estado = %s"
            params.append(self.f_estado.get())

        if self.f_desde.get():
            query += " AND fecha >= %s"
            params.append(self.f_desde.get())
        if self.f_hasta.get():
            query += " AND fecha <= %s"
            params.append(self.f_hasta.get() + " 23:59:59")

        query += " ORDER BY fecha DESC"

        try:
            conn = DatabaseContext.get_connection()
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                for row in cursor.fetchall():
                    estado_str = row["estado"]
                    
                    # Seleccionamos la imagen a color real generada nativamente
                    img_color = self.icons.get(estado_str, self.icons["defecto"])

                    self.tree.insert(
                        "",
                        "end",
                        image=img_color,
                        values=(
                            row["codigo"],
                            row["fecha"],
                            row["impresora"],
                            row["empleado"],
                            row["ip"],
                            row["hostname"],
                            row["usuario"],
                            row["titulo"],
                            row["paginas"],
                            row["estado"],
                        ),
                    )
            conn.close()
        except Exception as e:
            messagebox.showerror("Error", f"Error al cargar logs: {e}")


# =============================================================================
# VISTA 2: GESTIÓN DE RESTRICCIONES (TABLA: impresiones_restricciones)
# =============================================================================
class RestriccionesView(ctk.CTkFrame):

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.selected_codigo = None

        form_frame = ctk.CTkFrame(self, width=300)
        form_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        ctk.CTkLabel(form_frame, text="Restricción", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)

        self.cmb_tipo_rest = ctk.CTkComboBox(form_frame, values=["diaria", "semanal", "mensual", "anual"], width=200)
        self.cmb_tipo_rest.pack(pady=5)

        self.cmb_tipo_elem = ctk.CTkComboBox(form_frame, values=["ip", "hostname", "usuario", "empleado"], width=200)
        self.cmb_tipo_elem.pack(pady=5)

        self.ent_impresora = ctk.CTkEntry(form_frame, placeholder_text="Impresora / Coincidencia", width=200)
        self.ent_impresora.pack(pady=5)

        self.ent_elemento = ctk.CTkEntry(form_frame, placeholder_text="Valor del Elemento", width=200)
        self.ent_elemento.pack(pady=5)

        self.ent_cantidad = ctk.CTkEntry(form_frame, placeholder_text="Cantidad Máx. Páginas", width=200)
        self.ent_cantidad.pack(pady=5)

        self.btn_save = ctk.CTkButton(form_frame, text="Guardar Cambios / Nuevo", command=self.guardar_registro)
        self.btn_save.pack(pady=15, padx=20, fill="x")

        self.btn_delete = ctk.CTkButton(form_frame, text="Eliminar Registro", fg_color="#d9534f", hover_color="#c9302c", command=self.borrar_registro)
        self.btn_delete.pack(pady=5, padx=20, fill="x")

        self.btn_clear = ctk.CTkButton(form_frame, text="Limpiar Entrada", fg_color="gray", command=self.limpiar_campos)
        self.btn_clear.pack(pady=5, padx=20, fill="x")

        table_frame = ctk.CTkFrame(self)
        table_frame.grid(row=0, column=1, sticky="nsew")

        columns = ("codigo", "tipo_restriccion", "tipo_elemento", "impresora", "elemento", "cantidad")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")

        for col in columns:
            self.tree.heading(col, text=col.replace("_", " ").capitalize())
            self.tree.column(col, anchor="center", width=100)

        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_row_select)

        self.cargar_tabla()

    def cargar_tabla(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        try:
            conn = DatabaseContext.get_connection()
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM impresiones_restricciones")
                for row in cursor.fetchall():
                    self.tree.insert(
                        "",
                        "end",
                        values=(row["codigo"], row["tipo_restriccion"], row["tipo_elemento"], row["impresora"], row["elemento"], row["cantidad"]),
                    )
            conn.close()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def on_row_select(self, event):
        selected = self.tree.focus()
        if not selected:
            return
        vals = self.tree.item(selected, "values")
        self.selected_codigo = vals[0]

        self.cmb_tipo_rest.set(vals[1])
        self.cmb_tipo_elem.set(vals[2])
        self.ent_impresora.delete(0, "end")
        self.ent_impresora.insert(0, vals[3])
        self.ent_elemento.delete(0, "end")
        self.ent_elemento.insert(0, vals[4])
        self.ent_cantidad.delete(0, "end")
        self.ent_cantidad.insert(0, vals[5])

    def guardar_registro(self):
        t_rest, t_elem, imp, elem, cant = self.cmb_tipo_rest.get(), self.cmb_tipo_elem.get(), self.ent_impresora.get(), self.ent_elemento.get(), self.ent_cantidad.get()

        if not imp or not elem or not cant:
            messagebox.showwarning("Campos vacíos", "Completa todos los campos.")
            return

        conn = DatabaseContext.get_connection()
        with conn.cursor() as cursor:
            if self.selected_codigo is None:
                sql = "INSERT INTO impresiones_restricciones (tipo_restriccion, tipo_elemento, impresora, elemento, cantidad) VALUES (%s, %s, %s, %s, %s)"
                cursor.execute(sql, (t_rest, t_elem, imp, elem, cant))
            else:
                sql = "UPDATE impresiones_restricciones SET tipo_restriccion=%s, tipo_elemento=%s, impresora=%s, elemento=%s, cantidad=%s WHERE codigo=%s"
                cursor.execute(sql, (t_rest, t_elem, imp, elem, cant, self.selected_codigo))
        conn.commit()
        conn.close()
        self.limpiar_campos()
        self.cargar_tabla()

    def borrar_registro(self):
        if self.selected_codigo is None:
            return
        if messagebox.askyesno("Confirmar", "¿Eliminar la restricción seleccionada?"):
            conn = DatabaseContext.get_connection()
            with conn.cursor() as cursor:
                cursor.execute("DELETE FROM impresiones_restricciones WHERE codigo=%s", (self.selected_codigo,))
            conn.commit()
            conn.close()
            self.limpiar_campos()
            self.cargar_tabla()

    def limpiar_campos(self):
        self.selected_codigo = None
        self.ent_impresora.delete(0, "end")
        self.ent_elemento.delete(0, "end")
        self.ent_cantidad.delete(0, "end")


# =============================================================================
# VISTA 3: GESTIÓN DE USUARIOS (TABLA: usuarios)
# =============================================================================
class UsuariosView(ctk.CTkFrame):

    def __init__(self, parent):
        super().__init__(parent, fg_color="transparent")

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.selected_codigo = None

        form_frame = ctk.CTkFrame(self, width=300)
        form_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        ctk.CTkLabel(form_frame, text="Usuario del Sistema", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)

        self.ent_nombre = ctk.CTkEntry(form_frame, placeholder_text="Nombre Completo", width=200)
        self.ent_nombre.pack(pady=10)

        self.ent_pin = ctk.CTkEntry(form_frame, placeholder_text="PIN de Acceso", width=200)
        self.ent_pin.pack(pady=10)

        self.btn_save = ctk.CTkButton(form_frame, text="Guardar / Actualizar", command=self.guardar_registro)
        self.btn_save.pack(pady=15, padx=20, fill="x")

        self.btn_delete = ctk.CTkButton(form_frame, text="Eliminar Usuario", fg_color="#d9534f", hover_color="#c9302c", command=self.borrar_registro)
        self.btn_delete.pack(pady=5, padx=20, fill="x")

        self.btn_clear = ctk.CTkButton(form_frame, text="Limpiar Formulario", fg_color="gray", command=self.limpiar_campos)
        self.btn_clear.pack(pady=5, padx=20, fill="x")

        table_frame = ctk.CTkFrame(self)
        table_frame.grid(row=0, column=1, sticky="nsew")

        columns = ("codigo", "nombre", "pin")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")

        for col in columns:
            self.tree.heading(col, text=col.capitalize())
            self.tree.column(col, anchor="center")

        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_row_select)

        self.cargar_tabla()

    def cargar_tabla(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        try:
            conn = DatabaseContext.get_connection()
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM usuarios")
                for row in cursor.fetchall():
                    self.tree.insert("", "end", values=(row["codigo"], row["nombre"], row["pin"]))
            conn.close()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def on_row_select(self, event):
        selected = self.tree.focus()
        if not selected:
            return
        vals = self.tree.item(selected, "values")
        self.selected_codigo = vals[0]
        self.ent_nombre.delete(0, "end")
        self.ent_nombre.insert(0, vals[1])
        self.ent_pin.delete(0, "end")
        self.ent_pin.insert(0, vals[2])

    def guardar_registro(self):
        nom, pin = self.ent_nombre.get(), self.ent_pin.get()
        if not nom or not pin:
            messagebox.showwarning("Campos vacíos", "Por favor completa el nombre y PIN.")
            return

        try:
            conn = DatabaseContext.get_connection()
            with conn.cursor() as cursor:
                if self.selected_codigo is None:
                    cursor.execute("INSERT INTO usuarios (nombre, pin) VALUES (%s, %s)", (nom, pin))
                else:
                    cursor.execute("UPDATE usuarios SET nombre=%s, pin=%s WHERE codigo=%s", (nom, pin, self.selected_codigo))
            conn.commit()
            conn.close()
            self.limpiar_campos()
            self.cargar_tabla()
        except Exception as e:
            messagebox.showerror("Error", f"Error de escritura en BD:\n{e}")

    def borrar_registro(self):
        if self.selected_codigo is None:
            return
        if messagebox.askyesno("Confirmar", "¿Eliminar definitivamente este usuario?"):
            conn = DatabaseContext.get_connection()
            with conn.cursor() as cursor:
                cursor.execute("DELETE FROM usuarios WHERE codigo=%s", (self.selected_codigo,))
            conn.commit()
            conn.close()
            self.limpiar_campos()
            self.cargar_tabla()

    def limpiar_campos(self):
        self.selected_codigo = None
        self.ent_nombre.delete(0, "end")
        self.ent_pin.delete(0, "end")


def launch_main_app():
    main_app = MainWindow()
    main_app.mainloop()


if __name__ == "__main__":
    login_view = LoginWindow(on_success_callback=launch_main_app)
    login_view.mainloop()
