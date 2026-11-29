import json
import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import unicodedata

# Paleta Osborne / Terminal Âmbar Retrô
BG_MAIN = "#0D0905"
BG_PANEL = "#171008"
BG_INPUT = "#21160B"
BG_ACTIVE = "#3B2610"
FG_AMBER = "#FF9900"
FG_BRIGHT = "#FFC266"
FG_DIM = "#A66300"
BORDER_AMBER = "#CC7A00"
COLOR_OK = "#66FF66"
COLOR_ALERT = "#FF4500"

FONT_JSON_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Alfabeto90.json")

# Grade do editor ortogonal: X em passos de 0.25 (0..1), Y em passos de 1/6 (0..1, mais -1/6 e 7/6 para acentos)
GRID_X_STEPS = [0.0, 0.25, 0.5, 0.75, 1.0]
GRID_Y_STEPS = [round(i / 6.0, 4) for i in range(-1, 8)]

# Fonte base ortogonal 90° (segmentos estritamente horizontais ou verticais)
DEFAULT_GLYPHS_90 = {
    "A": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)], [(0.0, 0.5), (1.0, 0.5)]],
    "B": [[(0.0, 0.0), (0.0, 1.0), (0.75, 1.0), (0.75, 0.5), (0.0, 0.5)], [(0.75, 0.5), (1.0, 0.5), (1.0, 0.0), (0.0, 0.0)]],
    "C": [[(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)]],
    "D": [[(0.0, 0.0), (0.0, 1.0), (0.75, 1.0), (0.75, 0.8333), (1.0, 0.8333), (1.0, 0.1667), (0.75, 0.1667), (0.75, 0.0), (0.0, 0.0)]],
    "E": [[(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)], [(0.0, 0.5), (0.75, 0.5)]],
    "F": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0)], [(0.0, 0.5), (0.75, 0.5)]],
    "G": [[(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.5, 0.5)]],
    "H": [[(0.0, 0.0), (0.0, 1.0)], [(1.0, 0.0), (1.0, 1.0)], [(0.0, 0.5), (1.0, 0.5)]],
    "I": [[(0.25, 1.0), (0.75, 1.0)], [(0.5, 1.0), (0.5, 0.0)], [(0.25, 0.0), (0.75, 0.0)]],
    "J": [[(0.25, 1.0), (1.0, 1.0)], [(0.75, 1.0), (0.75, 0.0), (0.0, 0.0), (0.0, 0.3333)]],
    "K": [[(0.0, 0.0), (0.0, 1.0)], [(1.0, 1.0), (1.0, 0.6667), (0.5, 0.6667), (0.5, 0.5), (0.0, 0.5)], [(0.5, 0.5), (0.5, 0.3333), (1.0, 0.3333), (1.0, 0.0)]],
    "L": [[(0.0, 1.0), (0.0, 0.0), (1.0, 0.0)]],
    "M": [[(0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.5)], [(0.5, 1.0), (1.0, 1.0), (1.0, 0.0)]],
    "N": [[(0.0, 0.0), (0.0, 1.0), (0.5, 1.0), (0.5, 0.0), (1.0, 0.0), (1.0, 1.0)]],
    "O": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]],
    "P": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.5), (0.0, 0.5)]],
    "Q": [[(0.0, 0.1667), (0.0, 1.0), (1.0, 1.0), (1.0, 0.1667), (0.0, 0.1667)], [(0.75, 0.3333), (0.75, 0.0), (1.0, 0.0)]],
    "R": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.5), (0.0, 0.5)], [(0.5, 0.5), (0.5, 0.3333), (1.0, 0.3333), (1.0, 0.0)]],
    "S": [[(1.0, 1.0), (0.0, 1.0), (0.0, 0.5), (1.0, 0.5), (1.0, 0.0), (0.0, 0.0)]],
    "T": [[(0.0, 1.0), (1.0, 1.0)], [(0.5, 1.0), (0.5, 0.0)]],
    "U": [[(0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]],
    "V": [[(0.0, 1.0), (0.0, 0.3333), (0.25, 0.3333), (0.25, 0.0), (0.75, 0.0), (0.75, 0.3333), (1.0, 0.3333), (1.0, 1.0)]],
    "W": [[(0.0, 1.0), (0.0, 0.0), (0.5, 0.0), (0.5, 0.5)], [(0.5, 0.0), (1.0, 0.0), (1.0, 1.0)]],
    "X": [[(0.0, 1.0), (0.0, 0.6667), (0.5, 0.6667), (0.5, 0.3333), (1.0, 0.3333), (1.0, 0.0)], [(1.0, 1.0), (1.0, 0.6667), (0.5, 0.6667)], [(0.5, 0.3333), (0.0, 0.3333), (0.0, 0.0)]],
    "Y": [[(0.0, 1.0), (0.0, 0.5), (1.0, 0.5), (1.0, 1.0)], [(0.5, 0.5), (0.5, 0.0)]],
    "Z": [[(0.0, 1.0), (1.0, 1.0), (1.0, 0.5), (0.0, 0.5), (0.0, 0.0), (1.0, 0.0)]],

    "0": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], [(0.25, 0.3333), (0.75, 0.3333), (0.75, 0.6667)]],
    "1": [[(0.25, 0.8333), (0.5, 0.8333), (0.5, 1.0), (0.5, 0.0)], [(0.25, 0.0), (0.75, 0.0)]],
    "2": [[(0.0, 1.0), (1.0, 1.0), (1.0, 0.5), (0.0, 0.5), (0.0, 0.0), (1.0, 0.0)]],
    "3": [[(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], [(0.25, 0.5), (1.0, 0.5)]],
    "4": [[(0.0, 1.0), (0.0, 0.5), (1.0, 0.5)], [(0.75, 1.0), (0.75, 0.0)]],
    "5": [[(1.0, 1.0), (0.0, 1.0), (0.0, 0.5), (1.0, 0.5), (1.0, 0.0), (0.0, 0.0)]],
    "6": [[(1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.0, 0.5)]],
    "7": [[(0.0, 1.0), (1.0, 1.0), (1.0, 0.5), (0.5, 0.5), (0.5, 0.0)]],
    "8": [[(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)], [(0.0, 0.5), (1.0, 0.5)]],
    "9": [[(1.0, 0.5), (0.0, 0.5), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)]],

    ".": [[(0.5, 0.0), (0.5, 0.1667)]],
    ",": [[(0.5, 0.1667), (0.5, -0.1667), (0.25, -0.1667)]],
    ":": [[(0.5, 0.6667), (0.5, 0.8333)], [(0.5, 0.1667), (0.5, 0.3333)]],
    ";": [[(0.5, 0.6667), (0.5, 0.8333)], [(0.5, 0.1667), (0.5, -0.1667), (0.25, -0.1667)]],
    "!": [[(0.5, 1.0), (0.5, 0.3333)], [(0.5, 0.1667), (0.5, 0.0)]],
    "?": [[(0.0, 0.8333), (0.0, 1.0), (1.0, 1.0), (1.0, 0.5), (0.5, 0.5), (0.5, 0.3333)], [(0.5, 0.1667), (0.5, 0.0)]],
    "-": [[(0.25, 0.5), (0.75, 0.5)]],
    "_": [[(0.0, 0.0), (1.0, 0.0)]],
    "+": [[(0.25, 0.5), (0.75, 0.5)], [(0.5, 0.8333), (0.5, 0.1667)]],
    "=": [[(0.25, 0.6667), (0.75, 0.6667)], [(0.25, 0.3333), (0.75, 0.3333)]],
    "/": [[(0.0, 0.0), (0.0, 0.3333), (0.5, 0.3333), (0.5, 0.6667), (1.0, 0.6667), (1.0, 1.0)]],
    "(": [[(0.75, 1.0), (0.25, 1.0), (0.25, 0.0), (0.75, 0.0)]],
    ")": [[(0.25, 1.0), (0.75, 1.0), (0.75, 0.0), (0.25, 0.0)]],
    "[": [[(0.75, 1.0), (0.25, 1.0), (0.25, 0.0), (0.75, 0.0)]],
    "]": [[(0.25, 1.0), (0.75, 1.0), (0.75, 0.0), (0.25, 0.0)]],
    "'": [[(0.5, 1.0), (0.5, 0.6667)]],
    '"': [[(0.25, 1.0), (0.25, 0.6667)], [(0.75, 1.0), (0.75, 0.6667)]],
    "#": [[(0.25, 0.0), (0.25, 1.0)], [(0.75, 0.0), (0.75, 1.0)], [(0.0, 0.6667), (1.0, 0.6667)], [(0.0, 0.3333), (1.0, 0.3333)]],
    "@": [[(0.75, 0.3333), (0.25, 0.3333), (0.25, 0.6667), (0.75, 0.6667), (0.75, 0.3333), (1.0, 0.3333), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0), (1.0, 0.0)]],
    "<": [[(0.75, 0.8333), (0.75, 0.6667), (0.25, 0.6667), (0.25, 0.3333), (0.75, 0.3333), (0.75, 0.1667)]],
    ">": [[(0.25, 0.8333), (0.25, 0.6667), (0.75, 0.6667), (0.75, 0.3333), (0.25, 0.3333), (0.25, 0.1667)]],
}

DIACRITICS_90 = {
    "\u0301": [[(0.5, 1.1667), (0.75, 1.1667)]],                                             # Agudo
    "\u0300": [[(0.25, 1.1667), (0.5, 1.1667)]],                                             # Crase
    "\u0302": [[(0.25, 1.1667), (0.75, 1.1667)]],                                            # Circunflexo
    "\u0303": [[(0.25, 1.1667), (0.5, 1.1667)], [(0.5, 1.1667), (0.75, 1.1667)]],            # Til
    "\u0308": [[(0.25, 1.1667), (0.25, 1.1667)], [(0.75, 1.1667), (0.75, 1.1667)]],          # Trema
    "\u0327": [[(0.5, 0.0), (0.5, -0.1667), (0.25, -0.1667)]],                               # Cedilha
}


class TextoPlotterApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MACAMANDI TEXTO // GERADOR & EDITOR DE GLIFOS 90° v2.0")
        self.geometry("800x560")
        self.minsize(720, 500)
        self.configure(bg=BG_MAIN)

        self.font_path = FONT_JSON_DEFAULT
        self.glyphs = self.load_or_init_font(self.font_path)
        self.polylines_mm = []

        # Parâmetros da mesa e layout
        self.bed_w_var = tk.StringVar(value="60.0")
        self.bed_h_var = tk.StringVar(value="60.0")
        self.margin_var = tk.StringVar(value="5.0")

        self.char_h_var = tk.DoubleVar(value=7.0)
        self.char_ratio_var = tk.DoubleVar(value=0.65)
        self.spacing_var = tk.DoubleVar(value=0.35)
        self.line_gap_var = tk.DoubleVar(value=1.5)

        self.align_var = tk.StringVar(value="CENTRO")
        self.valign_var = tk.StringVar(value="MEIO")
        self.border_var = tk.BooleanVar(value=False)
        self.auto_wrap_var = tk.BooleanVar(value=True)

        self.stats_var = tk.StringVar(value="DIGITE SEU TEXTO PARA GERAR O G-CODE")
        self.font_file_var = tk.StringVar(value=os.path.basename(self.font_path))
        self._debounce_id = None

        # Estado do Editor de Glifos 90°
        self.edit_char_var = tk.StringVar(value="M")
        self.new_char_var = tk.StringVar(value="")
        self.edit_strokes = []       # Traços fechados do glifo atual
        self.active_stroke = []      # Traço sendo desenhado no momento
        self.hover_node = None
        self.editor_status_var = tk.StringVar(
            value="CLIQUE NOS NÓS DA GRADE (TRAVA EM 90°). BOTÃO DIREITO ENCERRA O TRAÇO."
        )

        self.setup_styles()
        self.build_ui()
        self.load_glyph_into_editor("M")
        self.update_text_geometry()

    # --- PERSISTÊNCIA DA FONTE JSON ---
    def clone_default_glyphs(self):
        cloned = {}
        for k, strokes in DEFAULT_GLYPHS_90.items():
            cloned[k] = [[(float(x), float(y)) for x, y in s] for s in strokes]
        return cloned

    def load_or_init_font(self, path):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                loaded = {}
                for k, strokes in raw.items():
                    loaded[k] = [[(float(pt[0]), float(pt[1])) for pt in s] for s in strokes]
                if loaded:
                    return loaded
            except Exception:
                pass

        data = self.clone_default_glyphs()
        self.save_font_to_path(path, data)
        return data

    def save_font_to_path(self, path, data=None):
        target = data if data is not None else self.glyphs
        serializable = {
            k: [[[round(x, 4), round(y, 4)] for x, y in s] for s in strokes]
            for k, strokes in sorted(target.items())
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(serializable, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            messagebox.showerror("Erro ao salvar JSON", str(e))
            return False

    # --- ESTILO OSBORNE ---
    def setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure(
            "Osborne.TNotebook",
            background=BG_MAIN,
            borderwidth=1,
            tabmargins=[2, 2, 2, 0],
        )
        style.configure(
            "Osborne.TNotebook.Tab",
            background=BG_PANEL,
            foreground=FG_DIM,
            font=("Courier New", 9, "bold"),
            padding=[10, 4],
            borderwidth=1,
        )
        style.map(
            "Osborne.TNotebook.Tab",
            background=[("selected", BG_ACTIVE)],
            foreground=[("selected", FG_BRIGHT)],
        )

    def make_btn(self, parent, text, cmd, highlight=False, width=None):
        btn = tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=BG_ACTIVE if highlight else BG_INPUT,
            fg=FG_BRIGHT if highlight else FG_AMBER,
            activebackground=FG_AMBER,
            activeforeground=BG_MAIN,
            font=("Courier New", 8, "bold"),
            relief="ridge",
            bd=1,
            highlightbackground=BORDER_AMBER,
            cursor="hand2",
            padx=6,
            pady=3,
        )
        if width:
            btn.configure(width=width)
        return btn

    def build_ui(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self.notebook = ttk.Notebook(self, style="Osborne.TNotebook")
        self.notebook.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)

        tab_text = tk.Frame(self.notebook, bg=BG_MAIN)
        tab_editor = tk.Frame(self.notebook, bg=BG_MAIN)

        self.notebook.add(tab_text, text="[ 01 // GERADOR DE TEXTO ]")
        self.notebook.add(tab_editor, text="[ 02 // EDITOR DE GLIFOS 90° ]")

        self.build_tab_text(tab_text)
        self.build_tab_editor(tab_editor)

    # =========================================================================
    # ABA 1: GERADOR DE TEXTO
    # =========================================================================
    def build_tab_text(self, parent):
        parent.grid_columnconfigure(1, weight=1)
        parent.grid_rowconfigure(0, weight=1)

        left = tk.Frame(
            parent, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        left.grid(row=0, column=0, sticky="ns", padx=(4, 3), pady=4)

        # Caixa de texto
        txt_box = tk.LabelFrame(
            left,
            text=" TEXTO PARA PLOTAR ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        txt_box.pack(fill="x", padx=6, pady=(6, 3))

        self.text_widget = tk.Text(
            txt_box,
            height=4,
            width=28,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            insertbackground=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            relief="sunken",
            bd=1,
            wrap="word",
        )
        self.text_widget.pack(fill="x", padx=5, pady=5)
        self.text_widget.insert("1.0", "MACAMANDI\nPLOTTER\n2026")
        self.text_widget.bind("<KeyRelease>", lambda _e: self.schedule_update())

        # Banco de fonte JSON
        font_box = tk.LabelFrame(
            left,
            text=" BANCO DE ALFABETO (.JSON) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        font_box.pack(fill="x", padx=6, pady=3)

        row_f = tk.Frame(font_box, bg=BG_PANEL)
        row_f.pack(fill="x", padx=4, pady=4)

        tk.Label(
            row_f,
            textvariable=self.font_file_var,
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            font=("Courier New", 8),
            anchor="w",
            padx=4,
            pady=2,
            relief="sunken",
            bd=1,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.make_btn(row_f, "ABRIR JSON", self.browse_font_json).pack(side="right")

        # Dimensões da mesa
        dim_box = tk.LabelFrame(
            left,
            text=" MESA & MARGEM (MM) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        dim_box.pack(fill="x", padx=6, pady=3)

        row_d = tk.Frame(dim_box, bg=BG_PANEL)
        row_d.pack(fill="x", padx=4, pady=4)
        for lbl, var in [("X:", self.bed_w_var), ("Y:", self.bed_h_var), ("M:", self.margin_var)]:
            tk.Label(
                row_d, text=lbl, bg=BG_PANEL, fg=FG_AMBER, font=("Courier New", 8, "bold")
            ).pack(side="left")
            e = tk.Entry(
                row_d,
                textvariable=var,
                bg=BG_INPUT,
                fg=FG_BRIGHT,
                insertbackground=FG_BRIGHT,
                font=("Courier New", 8, "bold"),
                width=5,
                justify="center",
                relief="sunken",
                bd=1,
            )
            e.pack(side="left", padx=(1, 4))
            e.bind("<Return>", lambda _e: self.schedule_update())

        # Tipografia e Espaçamento
        typo_box = tk.LabelFrame(
            left,
            text=" TIPOGRAFIA & PROPORÇÃO ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        typo_box.pack(fill="x", padx=6, pady=3)

        self.add_slider(typo_box, "ALTURA LETRA (mm):", self.char_h_var, 3.0, 22.0, 0.5)
        self.add_slider(typo_box, "LARGURA / ALTURA:", self.char_ratio_var, 0.4, 1.2, 0.05)
        self.add_slider(typo_box, "ESPAÇO ENTRE LETRAS:", self.spacing_var, 0.15, 1.0, 0.05)
        self.add_slider(typo_box, "ENTRELINHA:", self.line_gap_var, 1.1, 2.5, 0.1)

        # Alinhamento
        align_box = tk.LabelFrame(
            left,
            text=" ALINHAMENTO & OPÇÕES ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        align_box.pack(fill="x", padx=6, pady=3)

        row_al = tk.Frame(align_box, bg=BG_PANEL)
        row_al.pack(fill="x", padx=4, pady=2)
        tk.Label(
            row_al, text="HORIZ:", bg=BG_PANEL, fg=FG_AMBER, font=("Courier New", 7, "bold")
        ).pack(side="left")
        for val in ["ESQ", "CENTRO", "DIR"]:
            tk.Radiobutton(
                row_al,
                text=val,
                variable=self.align_var,
                value=val,
                command=self.schedule_update,
                bg=BG_PANEL,
                fg=FG_BRIGHT,
                selectcolor=BG_INPUT,
                activebackground=BG_PANEL,
                activeforeground=FG_AMBER,
                font=("Courier New", 7, "bold"),
                cursor="hand2",
            ).pack(side="left", padx=3)

        row_va = tk.Frame(align_box, bg=BG_PANEL)
        row_va.pack(fill="x", padx=4, pady=2)
        tk.Label(
            row_va, text="VERT :", bg=BG_PANEL, fg=FG_AMBER, font=("Courier New", 7, "bold")
        ).pack(side="left")
        for val in ["TOPO", "MEIO", "BASE"]:
            tk.Radiobutton(
                row_va,
                text=val,
                variable=self.valign_var,
                value=val,
                command=self.schedule_update,
                bg=BG_PANEL,
                fg=FG_BRIGHT,
                selectcolor=BG_INPUT,
                activebackground=BG_PANEL,
                activeforeground=FG_AMBER,
                font=("Courier New", 7, "bold"),
                cursor="hand2",
            ).pack(side="left", padx=2)

        row_chk = tk.Frame(align_box, bg=BG_PANEL)
        row_chk.pack(fill="x", padx=4, pady=(1, 3))
        tk.Checkbutton(
            row_chk,
            text="QUEBRA AUTO",
            variable=self.auto_wrap_var,
            command=self.schedule_update,
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_AMBER,
            font=("Courier New", 7, "bold"),
            cursor="hand2",
        ).pack(side="left")

        tk.Checkbutton(
            row_chk,
            text="MOLDURA",
            variable=self.border_var,
            command=self.schedule_update,
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_AMBER,
            font=("Courier New", 7, "bold"),
            cursor="hand2",
        ).pack(side="right")

        btn_save = self.make_btn(
            left, "SALVAR .GCODE", self.export_gcode, highlight=True
        )
        btn_save.configure(fg=COLOR_OK)
        btn_save.pack(fill="x", padx=6, pady=(4, 6))

        # Painel Direito: Preview
        right = tk.Frame(
            parent, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        right.grid(row=0, column=1, sticky="nsew", padx=(3, 4), pady=4)
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            right,
            bg=BG_MAIN,
            highlightthickness=1,
            highlightbackground=BORDER_AMBER,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 3))
        self.canvas.bind("<Configure>", lambda _e: self.redraw_canvas())

        tk.Label(
            right,
            textvariable=self.stats_var,
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            anchor="w",
            padx=6,
            pady=3,
            relief="sunken",
            bd=1,
        ).grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))

    # =========================================================================
    # ABA 2: EDITOR DE GLIFOS 90°
    # =========================================================================
    def build_tab_editor(self, parent):
        parent.grid_columnconfigure(1, weight=1)
        parent.grid_rowconfigure(0, weight=1)

        left = tk.Frame(
            parent, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        left.grid(row=0, column=0, sticky="ns", padx=(4, 3), pady=4)

        # Seleção de caractere
        sel_box = tk.LabelFrame(
            left,
            text=" SELECIONAR CARACTERE ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        sel_box.pack(fill="x", padx=6, pady=(6, 3))

        self.char_listbox = tk.Listbox(
            sel_box,
            height=11,
            width=26,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            selectbackground=FG_AMBER,
            selectforeground=BG_MAIN,
            font=("Courier New", 9, "bold"),
            relief="sunken",
            bd=1,
            exportselection=False,
        )
        self.char_listbox.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        self.char_listbox.bind("<<ListboxSelect>>", self.on_select_glyph_list)

        sb = tk.Scrollbar(
            sel_box,
            command=self.char_listbox.yview,
            bg=BG_PANEL,
            troughcolor=BG_MAIN,
            activebackground=FG_AMBER,
        )
        sb.pack(side="right", fill="y", padx=(2, 5), pady=5)
        self.char_listbox.configure(yscrollcommand=sb.set)
        self.populate_char_list()

        # Adicionar novo caractere/símbolo
        new_box = tk.LabelFrame(
            left,
            text=" CRIAR NOVO GLIFO (1 CHAR) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        new_box.pack(fill="x", padx=6, pady=3)

        row_n = tk.Frame(new_box, bg=BG_PANEL)
        row_n.pack(fill="x", padx=5, pady=4)
        e_new = tk.Entry(
            row_n,
            textvariable=self.new_char_var,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            insertbackground=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            width=6,
            justify="center",
            relief="sunken",
            bd=1,
        )
        e_new.pack(side="left", padx=(0, 6))
        self.make_btn(row_n, "+ CRIAR / EDITAR", self.create_or_open_char).pack(
            side="left", fill="x", expand=True
        )

        # Ferramentas de desenho ortogonal
        draw_box = tk.LabelFrame(
            left,
            text=" FERRAMENTAS DE TRAÇO 90° ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        draw_box.pack(fill="x", padx=6, pady=3)

        self.make_btn(
            draw_box, "NOVO TRAÇO (BOTÃO DIR.)", self.finish_active_stroke
        ).pack(fill="x", padx=5, pady=(5, 2))
        self.make_btn(
            draw_box, "DESFAZER ÚLTIMO PONTO", self.undo_editor_point
        ).pack(fill="x", padx=5, pady=2)
        self.make_btn(
            draw_box, "LIMPAR GRADE", self.clear_editor_glyph
        ).pack(fill="x", padx=5, pady=2)
        self.make_btn(
            draw_box, "RESTAURAR PADRÃO 90°", self.reset_current_glyph
        ).pack(fill="x", padx=5, pady=(2, 5))

        # Salvar no JSON
        btn_save_glyph = self.make_btn(
            left, "SALVAR GLIFO NO JSON", self.save_current_glyph, highlight=True
        )
        btn_save_glyph.configure(fg=COLOR_OK)
        btn_save_glyph.pack(fill="x", padx=6, pady=(4, 2))

        self.make_btn(
            left, "SALVAR FONTE COMO...", self.save_font_as
        ).pack(fill="x", padx=6, pady=(2, 6))

        # Painel Direito: Grade CAD 90°
        right = tk.Frame(
            parent, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        right.grid(row=0, column=1, sticky="nsew", padx=(3, 4), pady=4)
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        self.editor_canvas = tk.Canvas(
            right,
            bg=BG_MAIN,
            highlightthickness=1,
            highlightbackground=BORDER_AMBER,
            cursor="crosshair",
        )
        self.editor_canvas.grid(row=0, column=0, sticky="nsew", padx=6, pady=(6, 3))
        self.editor_canvas.bind("<Configure>", lambda _e: self.redraw_editor())
        self.editor_canvas.bind("<Motion>", self.on_editor_motion)
        self.editor_canvas.bind("<Button-1>", self.on_editor_left_click)
        self.editor_canvas.bind("<Button-3>", lambda _e: self.finish_active_stroke())

        tk.Label(
            right,
            textvariable=self.editor_status_var,
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            anchor="w",
            padx=6,
            pady=3,
            relief="sunken",
            bd=1,
        ).grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))

    # --- LÓGICA DO EDITOR DE GLIFOS ---
    def populate_char_list(self, select_ch=None):
        self.char_listbox.delete(0, "end")
        keys = sorted(self.glyphs.keys())
        for idx, k in enumerate(keys):
            n_strokes = len(self.glyphs[k])
            self.char_listbox.insert("end", f"  '{k}'   ({n_strokes} traço{'s' if n_strokes != 1 else ''})")
            if select_ch and k == select_ch:
                self.char_listbox.selection_set(idx)
                self.char_listbox.see(idx)

    def on_select_glyph_list(self, _event=None):
        sel = self.char_listbox.curselection()
        if not sel:
            return
        text = self.char_listbox.get(sel[0]).strip()
        if len(text) >= 3 and text.startswith("'"):
            ch = text[1]
            self.load_glyph_into_editor(ch)

    def load_glyph_into_editor(self, ch):
        self.edit_char_var.set(ch)
        strokes = self.glyphs.get(ch, [])
        self.edit_strokes = [[(float(x), float(y)) for x, y in s] for s in strokes]
        self.active_stroke = []
        self.editor_status_var.set(
            f"EDITANDO '{ch}' | {len(self.edit_strokes)} TRAÇO(S) | CLIQUE PARA DESENHAR (90°)"
        )
        self.redraw_editor()

    def create_or_open_char(self):
        raw = self.new_char_var.get().strip().upper()
        if not raw:
            return
        ch = raw[0]
        self.new_char_var.set("")
        if ch not in self.glyphs:
            self.glyphs[ch] = []
            self.save_font_to_path(self.font_path)
        self.populate_char_list(select_ch=ch)
        self.load_glyph_into_editor(ch)

    def editor_metrics(self):
        c = self.editor_canvas
        w = max(200, c.winfo_width())
        h = max(200, c.winfo_height())
        # Caixa visual cobre X:[0..1] e Y:[-1/6 .. 7/6] (total 8/6 = 1.3333 de altura)
        span_y = 8.0 / 6.0
        pad = 36
        scale = min((w - 2 * pad) / 1.0, (h - 2 * pad) / span_y)
        ox = (w - 1.0 * scale) / 2.0
        oy = (h - span_y * scale) / 2.0
        y_top_val = 7.0 / 6.0
        return w, h, ox, oy, scale, y_top_val

    def norm_to_editor_px(self, nx, ny):
        _w, _h, ox, oy, scale, y_top = self.editor_metrics()
        return ox + nx * scale, oy + (y_top - ny) * scale

    def snap_to_grid(self, px, py):
        _w, _h, ox, oy, scale, y_top = self.editor_metrics()
        raw_x = (px - ox) / max(1.0, scale)
        raw_y = y_top - (py - oy) / max(1.0, scale)

        nx = min(GRID_X_STEPS, key=lambda gx: abs(gx - raw_x))
        ny = min(GRID_Y_STEPS, key=lambda gy: abs(gy - raw_y))

        # Trava estrita em 90° em relação ao último ponto do traço ativo
        if self.active_stroke:
            lx, ly = self.active_stroke[-1]
            if abs(nx - lx) >= abs(ny - ly):
                ny = ly
            else:
                nx = lx

        return nx, ny

    def on_editor_motion(self, event):
        self.hover_node = self.snap_to_grid(event.x, event.y)
        self.redraw_editor()

    def on_editor_left_click(self, event):
        nx, ny = self.snap_to_grid(event.x, event.y)
        if not self.active_stroke:
            self.active_stroke = [(nx, ny)]
        else:
            lx, ly = self.active_stroke[-1]
            if abs(nx - lx) > 1e-4 or abs(ny - ly) > 1e-4:
                self.active_stroke.append((nx, ny))
        self.redraw_editor()

    def finish_active_stroke(self):
        if len(self.active_stroke) >= 2:
            self.edit_strokes.append(list(self.active_stroke))
        self.active_stroke = []
        self.redraw_editor()

    def undo_editor_point(self):
        if self.active_stroke:
            self.active_stroke.pop()
        elif self.edit_strokes:
            last = self.edit_strokes.pop()
            if len(last) > 2:
                self.active_stroke = last[:-1]
        self.redraw_editor()

    def clear_editor_glyph(self):
        self.edit_strokes = []
        self.active_stroke = []
        self.redraw_editor()

    def reset_current_glyph(self):
        ch = self.edit_char_var.get()
        if ch in DEFAULT_GLYPHS_90:
            self.edit_strokes = [[(float(x), float(y)) for x, y in s] for s in DEFAULT_GLYPHS_90[ch]]
            self.active_stroke = []
            self.redraw_editor()
        else:
            messagebox.showinfo("Caractere customizado", f"'{ch}' não possui modelo padrão.")

    def save_current_glyph(self):
        self.finish_active_stroke()
        ch = self.edit_char_var.get()
        self.glyphs[ch] = [[(x, y) for x, y in s] for s in self.edit_strokes]
        if self.save_font_to_path(self.font_path):
            self.populate_char_list(select_ch=ch)
            self.update_text_geometry()
            self.editor_status_var.set(
                f"GLIFO '{ch}' SALVO EM {os.path.basename(self.font_path)}!"
            )

    def save_font_as(self):
        self.finish_active_stroke()
        path = filedialog.asksaveasfilename(
            title="Salvar Alfabeto JSON",
            initialfile="Alfabeto90_custom.json",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if not path:
            return
        if self.save_font_to_path(path):
            self.font_path = path
            self.font_file_var.set(os.path.basename(path))
            messagebox.showinfo("Sucesso", f"Alfabeto salvo em {os.path.basename(path)}!")

    def browse_font_json(self):
        path = filedialog.askopenfilename(
            title="Carregar Alfabeto JSON",
            filetypes=[("JSON", "*.json"), ("Todos", "*.*")],
        )
        if not path:
            return
        loaded = self.load_or_init_font(path)
        if loaded:
            self.font_path = path
            self.glyphs = loaded
            self.font_file_var.set(os.path.basename(path))
            self.populate_char_list(select_ch=self.edit_char_var.get())
            self.load_glyph_into_editor(self.edit_char_var.get())
            self.update_text_geometry()

    def redraw_editor(self):
        c = self.editor_canvas
        c.delete("all")
        w, _h, _ox, _oy, _scale, _yt = self.editor_metrics()

        # Caixa principal do caractere (0..1 x 0..1) e linha de base
        bx0, by0 = self.norm_to_editor_px(0.0, 1.0)
        bx1, by1 = self.norm_to_editor_px(1.0, 0.0)
        c.create_rectangle(bx0, by0, bx1, by1, outline=BORDER_AMBER, width=2)

        # Guias auxiliares (meia altura e área de acentos)
        _, y_mid = self.norm_to_editor_px(0.0, 0.5)
        c.create_line(bx0, y_mid, bx1, y_mid, fill="#3B2610", dash=(4, 4))

        _, y_acc = self.norm_to_editor_px(0.0, 7.0 / 6.0)
        _, y_des = self.norm_to_editor_px(0.0, -1.0 / 6.0)
        c.create_rectangle(bx0, y_acc, bx1, y_des, outline="#291A0B", dash=(2, 4))

        c.create_text(bx1 + 6, by0, text="TOPO", fill=FG_DIM, anchor="w", font=("Courier New", 7))
        c.create_text(bx1 + 6, by1, text="BASE", fill=FG_DIM, anchor="w", font=("Courier New", 7))

        # Nós clicáveis da grade
        for gx in GRID_X_STEPS:
            for gy in GRID_Y_STEPS:
                px, py = self.norm_to_editor_px(gx, gy)
                c.create_oval(px - 3, py - 3, px + 3, py + 3, fill="#4A2E12", outline="")

        # Traços já fechados do caractere
        for idx, stroke in enumerate(self.edit_strokes):
            if len(stroke) >= 2:
                coords = []
                for nx, ny in stroke:
                    px, py = self.norm_to_editor_px(nx, ny)
                    coords.extend([px, py])
                c.create_line(coords, fill=FG_BRIGHT, width=3)
                sx, sy = self.norm_to_editor_px(stroke[0][0], stroke[0][1])
                c.create_oval(sx - 4, sy - 4, sx + 4, sy + 4, outline=COLOR_OK, width=2)
                c.create_text(sx - 8, sy - 8, text=str(idx + 1), fill=COLOR_OK, font=("Courier New", 7, "bold"))

        # Traço ativo em edição
        if self.active_stroke:
            coords = []
            for nx, ny in self.active_stroke:
                px, py = self.norm_to_editor_px(nx, ny)
                coords.extend([px, py])
            if len(coords) >= 4:
                c.create_line(coords, fill=COLOR_OK, width=3)
            sx, sy = self.norm_to_editor_px(self.active_stroke[0][0], self.active_stroke[0][1])
            c.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, fill=COLOR_OK, outline="")

        # Prévia do próximo segmento 90° até o cursor
        if self.hover_node:
            hx, hy = self.norm_to_editor_px(self.hover_node[0], self.hover_node[1])
            if self.active_stroke:
                lx, ly = self.norm_to_editor_px(self.active_stroke[-1][0], self.active_stroke[-1][1])
                c.create_line(lx, ly, hx, hy, fill=COLOR_OK, dash=(3, 3), width=2)
            c.create_oval(hx - 5, hy - 5, hx + 5, hy + 5, outline=FG_BRIGHT, width=2)

        ch = self.edit_char_var.get()
        c.create_text(
            w / 2, 16, text=f"GLIFO ATIVO: '{ch}'", fill=FG_BRIGHT, font=("Courier New", 10, "bold")
        )

    # =========================================================================
    # LÓGICA DO GERADOR DE TEXTO
    # =========================================================================
    def add_slider(self, parent, label, var, frm, to, res):
        tk.Label(
            parent,
            text=label,
            bg=BG_PANEL,
            fg=FG_AMBER,
            font=("Courier New", 7, "bold"),
            anchor="w",
        ).pack(fill="x", padx=6, pady=(1, 0))

        tk.Scale(
            parent,
            variable=var,
            from_=frm,
            to=to,
            resolution=res,
            orient="horizontal",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            troughcolor=BG_INPUT,
            activebackground=FG_AMBER,
            highlightthickness=0,
            font=("Courier New", 7),
            sliderlength=14,
            length=210,
            command=lambda _v: self.schedule_update(),
        ).pack(fill="x", padx=6, pady=(0, 1))

    def schedule_update(self):
        if self._debounce_id is not None:
            self.after_cancel(self._debounce_id)
        self._debounce_id = self.after(40, self.update_text_geometry)

    def parse_float(self, raw, fallback):
        try:
            return float(str(raw).replace(",", "."))
        except ValueError:
            return fallback

    def get_char_strokes(self, ch):
        if ch == " ":
            return []
        upper_ch = ch.upper()
        if upper_ch in self.glyphs:
            return [list(s) for s in self.glyphs[upper_ch]]

        decomposed = unicodedata.normalize("NFD", upper_ch)
        base_ch = decomposed[0]
        strokes = [list(s) for s in self.glyphs.get(base_ch, self.glyphs.get("?", []))]
        for mark in decomposed[1:]:
            if mark in DIACRITICS_90:
                strokes.extend([list(s) for s in DIACRITICS_90[mark]])
        return strokes

    def wrap_lines(self, raw_lines, max_cols):
        if not self.auto_wrap_var.get() or max_cols < 1:
            return raw_lines

        wrapped = []
        for line in raw_lines:
            if not line:
                wrapped.append("")
                continue
            words = line.split(" ")
            cur = ""
            for w in words:
                while len(w) > max_cols:
                    if cur:
                        wrapped.append(cur)
                        cur = ""
                    wrapped.append(w[:max_cols])
                    w = w[max_cols:]
                if not cur:
                    cur = w
                elif len(cur) + 1 + len(w) <= max_cols:
                    cur += " " + w
                else:
                    wrapped.append(cur)
                    cur = w
            wrapped.append(cur)
        return wrapped

    def update_text_geometry(self):
        self._debounce_id = None
        bed_w = max(10.0, self.parse_float(self.bed_w_var.get(), 60.0))
        bed_h = max(10.0, self.parse_float(self.bed_h_var.get(), 60.0))
        margin = max(0.0, min(bed_w * 0.4, self.parse_float(self.margin_var.get(), 5.0)))

        usable_w = max(5.0, bed_w - 2.0 * margin)
        usable_h = max(5.0, bed_h - 2.0 * margin)

        char_h = float(self.char_h_var.get())
        char_w = char_h * float(self.char_ratio_var.get())
        step_x = char_w * (1.0 + float(self.spacing_var.get()))
        step_y = char_h * float(self.line_gap_var.get())

        raw_text = self.text_widget.get("1.0", "end-1c")
        raw_lines = [l.rstrip() for l in raw_text.split("\n")]
        max_cols = max(1, int((usable_w + char_w * float(self.spacing_var.get())) / max(0.5, step_x)))
        lines = self.wrap_lines(raw_lines, max_cols)

        total_h = char_h + max(0, len(lines) - 1) * step_y
        valign = self.valign_var.get()
        if valign == "TOPO":
            top_y = bed_h - margin
        elif valign == "BASE":
            top_y = margin + total_h
        else:
            top_y = margin + (usable_h + total_h) / 2.0

        align = self.align_var.get()
        polylines = []
        overflow = False

        if self.border_var.get():
            polylines.append([
                (margin, margin),
                (bed_w - margin, margin),
                (bed_w - margin, bed_h - margin),
                (margin, bed_h - margin),
                (margin, margin),
            ])

        for row_idx, line in enumerate(lines):
            if not line:
                continue
            line_w = len(line) * char_w + max(0, len(line) - 1) * (char_w * float(self.spacing_var.get()))
            if line_w > usable_w + 0.1:
                overflow = True

            if align == "ESQ":
                start_x = margin
            elif align == "DIR":
                start_x = bed_w - margin - line_w
            else:
                start_x = margin + (usable_w - line_w) / 2.0

            base_y = top_y - (row_idx + 1) * char_h - row_idx * (step_y - char_h)
            if base_y < margin - 0.1 or (base_y + char_h) > (bed_h - margin + 0.1):
                overflow = True

            for col_idx, ch in enumerate(line):
                gx0 = start_x + col_idx * step_x
                strokes = self.get_char_strokes(ch)
                for stroke in strokes:
                    pts_mm = []
                    for nx, ny in stroke:
                        xm = max(0.0, min(bed_w, gx0 + nx * char_w))
                        ym = max(0.0, min(bed_h, base_y + ny * char_h))
                        pts_mm.append((xm, ym))
                    if len(pts_mm) >= 2:
                        polylines.append(pts_mm)

        self.polylines_mm = polylines
        total_dist = sum(
            math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1])
            for p in polylines
            for i in range(1, len(p))
        )
        aviso = " [!] TEXTO PASSA DA MARGEM" if overflow else ""
        self.stats_var.set(
            f"LINHAS: {len(lines)} | TRAÇOS: {len(polylines)} | PERCURSO: {total_dist:.1f} mm{aviso}"
        )
        self.redraw_canvas()

    def redraw_canvas(self):
        c = self.canvas
        c.delete("all")
        w = max(140, c.winfo_width())
        h = max(140, c.winfo_height())

        bed_w = max(10.0, self.parse_float(self.bed_w_var.get(), 60.0))
        bed_h = max(10.0, self.parse_float(self.bed_h_var.get(), 60.0))
        margin = max(0.0, self.parse_float(self.margin_var.get(), 5.0))

        pad = 18
        scale = min((w - 2 * pad) / bed_w, (h - 2 * pad) / bed_h)
        ox = (w - bed_w * scale) / 2.0
        oy = (h - bed_h * scale) / 2.0

        def to_px(xm, ym):
            return ox + xm * scale, oy + (bed_h - ym) * scale

        x0, y0 = to_px(0, bed_h)
        x1, y1 = to_px(bed_w, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=BORDER_AMBER, width=1)

        mx0, my0 = to_px(margin, bed_h - margin)
        mx1, my1 = to_px(bed_w - margin, margin)
        c.create_rectangle(mx0, my0, mx1, my1, outline="#3B2610", dash=(3, 3), width=1)

        prev_x, prev_y = 0.0, 0.0
        for poly in self.polylines_mm:
            p_start = to_px(poly[0][0], poly[0][1])
            p_prev = to_px(prev_x, prev_y)
            c.create_line(
                p_prev[0], p_prev[1], p_start[0], p_start[1],
                fill="#2E1D0C", dash=(2, 3), width=1
            )

            coords = []
            for xm, ym in poly:
                px, py = to_px(xm, ym)
                coords.extend([px, py])
            if len(coords) >= 4:
                c.create_line(coords, fill=FG_BRIGHT, width=2)

            prev_x, prev_y = poly[-1]

    def export_gcode(self):
        if not self.polylines_mm:
            messagebox.showinfo("Texto vazio", "Digite algum texto antes de salvar.")
            return

        path = filedialog.asksaveasfilename(
            title="Salvar G-Code do Texto",
            initialfile="texto_plotter.gcode",
            defaultextension=".gcode",
            filetypes=[("G-Code", "*.gcode"), ("Todos os arquivos", "*.*")],
        )
        if not path:
            return

        lines = [
            "; --- MACAMANDI TEXTO VETORIAL 90 GRAUS ---",
            "G21 ; Milimetros",
            "G90 ; Absoluto",
            "ZU",
        ]

        for poly in self.polylines_mm:
            if len(poly) < 2:
                continue
            x0, y0 = poly[0]
            lines.append(f"G0 X{x0:.1f} Y{y0:.1f}")
            lines.append("ZD")
            for xm, ym in poly[1:]:
                lines.append(f"G1 X{xm:.1f} Y{ym:.1f}")
            lines.append("ZU")

        lines.append("G0 X0.0 Y0.0 ; Retorna para a origem")

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            messagebox.showinfo("Sucesso", f"G-Code salvo com {len(self.polylines_mm)} traços!")
        except Exception as e:
            messagebox.showerror("Erro ao salvar", str(e))


if __name__ == "__main__":
    app = TextoPlotterApp()
    app.mainloop()
