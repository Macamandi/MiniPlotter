"""
Interface Gráfica de Controle e Supervisão para Mini Plotter CNC (2 Eixos + Z)
Plataforma Host: Desktop / Sistemas Embarcados (Python 3 + Tkinter + PySerial)

Arquitetura e Funcionalidades:
- Comunicação Serial Assíncrona: Thread dedicada de leitura com sincronização por
  confirmação ('ok') entre cada bloco G-Code enviado ao microcontrolador.
- Persistência de Configuração: Armazena porta serial, inversões lógicas de eixos,
  limites físicos em milímetros, leituras brutas de ADC e preferências de mesa no
  arquivo local 'PlotterConf.json'.
- Modo Arcade (Jog Manual): Controle direto dos motores DC via teclado com filtro
  contra auto-repetição de teclas e parada imediata ao soltar.
- Compilador e Pré-visualização de G-Code: Realiza leitura em duas passadas para
  cálculo de caixa delimitadora (bounding box), ajuste proporcional automático à
  área útil, espelhamento de coordenadas e renderização vetorial em tempo real.
"""

import json
import os
import re
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    serial = None


# ==============================================================================
# CONFIGURAÇÕES PADRÃO E PERSISTÊNCIA LOCAL
# ==============================================================================

CONF_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PlotterConf.json")

DEFAULT_CONF = {
    "port": "/dev/ttyACM0",
    "baudrate": 115200,
    "inv_x": False,
    "inv_y": False,
    "inv_z": False,
    "max_mm_x": 60.0,
    "max_mm_y": 60.0,
    "min_adc_x": 338,
    "max_adc_x": 60038,
    "min_adc_y": 202,
    "max_adc_y": 59800,
    "margin_mm": 5.0,
    "fit_to_bed": True,
    "mirror_x": True,
    "mirror_y": False,
}

# Paleta de Cores da Interface (Tema Terminal Âmbar de Alto Contraste)
BG_MAIN = "#0D0905"
BG_PANEL = "#171008"
BG_INPUT = "#21160B"
BG_ACTIVE = "#3B2610"
FG_AMBER = "#FF9900"
FG_BRIGHT = "#FFC266"
FG_DIM = "#A66300"
BORDER_AMBER = "#CC7A00"
COLOR_ALERT = "#FF4500"
COLOR_OK = "#66FF66"


# ==============================================================================
# CLASSE PRINCIPAL DA INTERFACE GRÁFICA
# ==============================================================================

class PlotterOsborneGUI(tk.Tk):
    """Janela principal de operação, calibração, terminal serial e execução G-Code."""

    def __init__(self):
        super().__init__()

        self.title("MINI PLOTTER CNC // TERMINAL DE CONTROLE v1.8")
        self.geometry("620x490")
        self.minsize(560, 440)
        self.configure(bg=BG_MAIN)

        self.conf = self.load_conf()
        self.ser = None
        self.reader_running = False
        self.reader_thread = None

        # Variáveis de estado da calibração e conexão
        self.arcade_mode = tk.BooleanVar(value=False)
        self.inv_x_var = tk.BooleanVar(value=bool(self.conf.get("inv_x", False)))
        self.inv_y_var = tk.BooleanVar(value=bool(self.conf.get("inv_y", False)))
        self.inv_z_var = tk.BooleanVar(value=bool(self.conf.get("inv_z", False)))

        self.port_var = tk.StringVar(value=str(self.conf.get("port", "/dev/ttyACM0")))
        self.max_x_var = tk.StringVar(value=str(self.conf.get("max_mm_x", 60.0)))
        self.max_y_var = tk.StringVar(value=str(self.conf.get("max_mm_y", 60.0)))
        self.status_conn_var = tk.StringVar(value="OFFLINE")
        self.telemetry_var = tk.StringVar(value="TELEMETRIA: AGUARDANDO STATUS...")
        self.adc_summary_var = tk.StringVar(value=self.format_adc_summary())

        # Variáveis da aba de terminal e histórico de comandos
        self.cmd_input_var = tk.StringVar()
        self.autoscroll_var = tk.BooleanVar(value=True)
        self.cmd_history = []
        self.history_idx = -1

        # Variáveis da aba de carregamento e execução de G-Code
        self.gcode_file_var = tk.StringVar(value="Nenhum arquivo carregado")
        self.fit_bed_var = tk.BooleanVar(value=bool(self.conf.get("fit_to_bed", True)))
        self.mirror_x_var = tk.BooleanVar(value=bool(self.conf.get("mirror_x", True)))
        self.mirror_y_var = tk.BooleanVar(value=bool(self.conf.get("mirror_y", False)))
        self.margin_var = tk.StringVar(value=str(self.conf.get("margin_mm", 5.0)))
        self.gcode_progress_var = tk.StringVar(value="AGUARDANDO ARQUIVO .GCODE")

        self.raw_gcode_lines = []
        # Estrutura de cada operação compilada: (comando_serial, preview_x_mm, preview_y_mm, caneta_abaixada)
        self.compiled_ops = []
        self.job_running = False
        self.job_paused = False
        self.job_stop_flag = False
        self.ack_event = threading.Event()

        # Conjunto de teclas atualmente pressionadas para evitar repetição contínua no modo manual
        self.pressed_keys = set()

        self.setup_styles()
        self.build_ui()
        self.bind_keyboard_events()
        self.refresh_ports()

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    # ==========================================================================
    # GERENCIAMENTO DE CONFIGURAÇÃO JSON
    # ==========================================================================

    def load_conf(self):
        """Carrega os parâmetros salvos em PlotterConf.json mesclando com os padrões."""
        if os.path.exists(CONF_FILE):
            try:
                with open(CONF_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                merged = DEFAULT_CONF.copy()
                merged.update(data)
                return merged
            except Exception:
                pass
        return DEFAULT_CONF.copy()

    def parse_float(self, raw, fallback):
        """Converte string numérica (com vírgula ou ponto) para float de forma segura."""
        try:
            return float(str(raw).replace(",", "."))
        except ValueError:
            return fallback

    def save_conf(self):
        """Persiste as configurações atuais da interface no arquivo PlotterConf.json."""
        max_x = self.parse_float(self.max_x_var.get(), self.conf.get("max_mm_x", 60.0))
        max_y = self.parse_float(self.max_y_var.get(), self.conf.get("max_mm_y", 60.0))
        margin = self.parse_float(self.margin_var.get(), self.conf.get("margin_mm", 5.0))

        self.conf.update({
            "port": self.port_var.get().strip() or "/dev/ttyACM0",
            "baudrate": 115200,
            "inv_x": self.inv_x_var.get(),
            "inv_y": self.inv_y_var.get(),
            "inv_z": self.inv_z_var.get(),
            "max_mm_x": max_x,
            "max_mm_y": max_y,
            "min_adc_x": self.conf.get("min_adc_x"),
            "max_adc_x": self.conf.get("max_adc_x"),
            "min_adc_y": self.conf.get("min_adc_y"),
            "max_adc_y": self.conf.get("max_adc_y"),
            "margin_mm": margin,
            "fit_to_bed": self.fit_bed_var.get(),
            "mirror_x": self.mirror_x_var.get(),
            "mirror_y": self.mirror_y_var.get(),
        })
        try:
            with open(CONF_FILE, "w", encoding="utf-8") as f:
                json.dump(self.conf, f, indent=4, ensure_ascii=False)
            self.adc_summary_var.set(self.format_adc_summary())
        except Exception as e:
            self.log_msg(f"[ERRO JSON] Falha ao salvar PlotterConf.json: {e}", tag="alert")

    def format_adc_summary(self):
        """Formata a faixa calibrada dos conversores ADC para exibição na aba de setup."""
        mn_x = self.conf.get("min_adc_x")
        mx_x = self.conf.get("max_adc_x")
        mn_y = self.conf.get("min_adc_y")
        mx_y = self.conf.get("max_adc_y")
        return f"ADC X[{mn_x}..{mx_x}] | Y[{mn_y}..{mx_y}]"

    # ==========================================================================
    # ESTILIZAÇÃO E CONSTRUÇÃO DOS COMPONENTES GRÁFICOS
    # ==========================================================================

    def setup_styles(self):
        """Configura os estilos visuais dos widgets ttk (abas e combobox)."""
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
            padding=[8, 4],
            borderwidth=1,
        )
        style.map(
            "Osborne.TNotebook.Tab",
            background=[("selected", BG_ACTIVE)],
            foreground=[("selected", FG_BRIGHT)],
        )

        style.configure(
            "Osborne.TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_PANEL,
            foreground=FG_BRIGHT,
            arrowcolor=FG_AMBER,
            bordercolor=BORDER_AMBER,
        )

    def make_btn(self, parent, text, cmd, width=None, highlight=False):
        """Cria um botão padronizado com borda em relevo e cursor interativo."""
        bg = BG_ACTIVE if highlight else BG_INPUT
        fg = FG_BRIGHT if highlight else FG_AMBER
        btn = tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=FG_AMBER,
            activeforeground=BG_MAIN,
            font=("Courier New", 8, "bold"),
            relief="ridge",
            bd=1,
            highlightbackground=BORDER_AMBER,
            cursor="hand2",
            padx=5,
            pady=2,
        )
        if width:
            btn.configure(width=width)
        return btn

    def build_ui(self):
        """Monta a barra superior de conexão e o sistema de abas principais."""
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Barra superior de seleção de porta e status da conexão serial
        top_frame = tk.Frame(
            self, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        top_frame.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 3))
        top_frame.grid_columnconfigure(1, weight=1)

        tk.Label(
            top_frame,
            text="PORTA:",
            bg=BG_PANEL,
            fg=FG_AMBER,
            font=("Courier New", 9, "bold"),
        ).grid(row=0, column=0, padx=(6, 4), pady=5)

        self.port_combo = ttk.Combobox(
            top_frame,
            textvariable=self.port_var,
            style="Osborne.TCombobox",
            font=("Courier New", 9),
            width=16,
        )
        self.port_combo.grid(row=0, column=1, sticky="ew", pady=5)

        self.make_btn(top_frame, "↻", self.refresh_ports, width=2).grid(
            row=0, column=2, padx=3, pady=5
        )

        self.btn_connect = self.make_btn(
            top_frame, "CONECTAR", self.toggle_connection, width=11, highlight=True
        )
        self.btn_connect.grid(row=0, column=3, padx=3, pady=5)

        self.lbl_status = tk.Label(
            top_frame,
            textvariable=self.status_conn_var,
            bg=BG_MAIN,
            fg=COLOR_ALERT,
            font=("Courier New", 9, "bold"),
            width=9,
            relief="sunken",
            bd=1,
        )
        self.lbl_status.grid(row=0, column=4, padx=(3, 6), pady=5)

        # Notebook principal com três modos de operação
        self.notebook = ttk.Notebook(self, style="Osborne.TNotebook")
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=6, pady=(3, 6))

        tab_setup = tk.Frame(self.notebook, bg=BG_MAIN)
        tab_cmd = tk.Frame(self.notebook, bg=BG_MAIN)
        tab_gcode = tk.Frame(self.notebook, bg=BG_MAIN)

        self.notebook.add(tab_setup, text="[ 01 // SETUP & ARCADE ]")
        self.notebook.add(tab_cmd, text="[ 02 // TERMINAL ]")
        self.notebook.add(tab_gcode, text="[ 03 // G-CODE & DESENHO ]")

        self.build_tab_setup(tab_setup)
        self.build_tab_cmd(tab_cmd)
        self.build_tab_gcode(tab_gcode)

        self.log_msg("Sistema pronto. Config carregada de PlotterConf.json.", tag="sys")

    def build_tab_setup(self, parent):
        """Constrói a aba 01: inversão de motores, calibração de curso e modo manual."""
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        # Painel esquerdo: inversão lógica de sentido dos eixos X, Y e Z
        inv_box = tk.LabelFrame(
            parent,
            text=" INVERSÃO DE EIXOS ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            bd=1,
            relief="ridge",
        )
        inv_box.grid(row=0, column=0, sticky="nsew", padx=(4, 3), pady=4)
        inv_box.grid_columnconfigure(1, weight=1)

        self.btn_inv_x = self.make_btn(
            inv_box, "", lambda: self.toggle_axis_inv("X"), width=18
        )
        self.btn_inv_x.grid(row=0, column=0, columnspan=2, sticky="ew", padx=6, pady=(6, 3))

        self.btn_inv_y = self.make_btn(
            inv_box, "", lambda: self.toggle_axis_inv("Y"), width=18
        )
        self.btn_inv_y.grid(row=1, column=0, columnspan=2, sticky="ew", padx=6, pady=3)

        self.btn_inv_z = self.make_btn(
            inv_box, "", lambda: self.toggle_axis_inv("Z"), width=18
        )
        self.btn_inv_z.grid(row=2, column=0, columnspan=2, sticky="ew", padx=6, pady=3)

        self.make_btn(
            inv_box, "APLICAR INVERSÕES", self.sync_inversions_to_pico
        ).grid(row=3, column=0, columnspan=2, sticky="ew", padx=6, pady=(4, 6))

        self.update_inv_buttons()

        # Painel direito: calibração dos limites físicos (ADC -> mm) e telemetria
        lim_box = tk.LabelFrame(
            parent,
            text=" LIMITES DE CURSO (MM) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            bd=1,
            relief="ridge",
        )
        lim_box.grid(row=0, column=1, sticky="nsew", padx=(3, 4), pady=4)
        lim_box.grid_columnconfigure(1, weight=1)

        self.make_btn(
            lim_box, "SETXMIN", lambda: self.send_cmd("SETXMIN", save=True), width=8
        ).grid(row=0, column=0, padx=(6, 3), pady=(6, 3), sticky="ew")

        entry_x = tk.Entry(
            lim_box,
            textvariable=self.max_x_var,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            insertbackground=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            width=6,
            justify="center",
            relief="sunken",
            bd=1,
        )
        entry_x.grid(row=0, column=1, padx=3, pady=(6, 3), sticky="ew")

        self.make_btn(
            lim_box, "SETXMAX", lambda: self.send_max_limit("X"), width=8
        ).grid(row=0, column=2, padx=(3, 6), pady=(6, 3), sticky="ew")

        self.make_btn(
            lim_box, "SETYMIN", lambda: self.send_cmd("SETYMIN", save=True), width=8
        ).grid(row=1, column=0, padx=(6, 3), pady=3, sticky="ew")

        entry_y = tk.Entry(
            lim_box,
            textvariable=self.max_y_var,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            insertbackground=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            width=6,
            justify="center",
            relief="sunken",
            bd=1,
        )
        entry_y.grid(row=1, column=1, padx=3, pady=3, sticky="ew")

        self.make_btn(
            lim_box, "SETYMAX", lambda: self.send_max_limit("Y"), width=8
        ).grid(row=1, column=2, padx=(3, 6), pady=3, sticky="ew")

        self.make_btn(
            lim_box, "LER STATUS", lambda: self.send_cmd("STATUS")
        ).grid(row=2, column=0, columnspan=2, padx=(6, 3), pady=(4, 4), sticky="ew")

        btn_stop = self.make_btn(
            lim_box, "STOP [S]", self.emergency_stop, highlight=True
        )
        btn_stop.configure(fg=COLOR_ALERT)
        btn_stop.grid(row=2, column=2, padx=(3, 6), pady=(4, 4), sticky="ew")

        tk.Label(
            lim_box,
            textvariable=self.adc_summary_var,
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            font=("Courier New", 7, "bold"),
            anchor="w",
            padx=4,
            pady=2,
            relief="sunken",
            bd=1,
        ).grid(row=3, column=0, columnspan=3, padx=6, pady=(0, 3), sticky="ew")

        tk.Label(
            lim_box,
            textvariable=self.telemetry_var,
            bg=BG_MAIN,
            fg=FG_AMBER,
            font=("Courier New", 7),
            anchor="w",
            padx=4,
            pady=2,
            relief="sunken",
            bd=1,
        ).grid(row=4, column=0, columnspan=3, padx=6, pady=(0, 5), sticky="ew")

        # Painel inferior: controle manual contínuo por teclado (Modo Arcade)
        arcade_box = tk.LabelFrame(
            parent,
            text=" CONTROLE MANUAL // MODO ARCADE ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            bd=1,
            relief="ridge",
        )
        arcade_box.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=4, pady=(2, 4))
        arcade_box.grid_columnconfigure(0, weight=1)

        self.btn_arcade = tk.Button(
            arcade_box,
            text="[ MODO ARCADE: DESATIVADO ] - CLIQUE PARA HABILITAR TECLADO",
            command=self.toggle_arcade_mode,
            bg=BG_INPUT,
            fg=FG_AMBER,
            activebackground=FG_AMBER,
            activeforeground=BG_MAIN,
            font=("Courier New", 9, "bold"),
            relief="ridge",
            bd=2,
            cursor="hand2",
            pady=4,
        )
        self.btn_arcade.grid(row=0, column=0, sticky="ew", padx=8, pady=(4, 2))

        self.lbl_arcade_hint = tk.Label(
            arcade_box,
            text="SETAS: X/Y (Soltar = STOP) | ESPAÇO: Segurar = Descer (ZD) / Soltar = Subir (ZU) | ESC: STOP",
            bg=BG_PANEL,
            fg=FG_DIM,
            font=("Courier New", 8),
            wraplength=540,
            justify="center",
        )
        self.lbl_arcade_hint.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 4))

    def build_tab_cmd(self, parent):
        """Constrói a aba 02: monitor serial bidirecional e injeção direta de comandos."""
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(0, weight=1)

        log_box = tk.LabelFrame(
            parent,
            text=" LOG SERIAL DETALHADO (HOST <-> PICO) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            bd=1,
            relief="ridge",
        )
        log_box.grid(row=0, column=0, sticky="nsew", padx=4, pady=(4, 3))
        log_box.grid_rowconfigure(0, weight=1)
        log_box.grid_columnconfigure(0, weight=1)

        self.log_text = tk.Text(
            log_box,
            bg=BG_MAIN,
            fg=FG_AMBER,
            font=("Courier New", 8),
            relief="sunken",
            bd=1,
            state="disabled",
            wrap="word",
        )
        self.log_text.grid(row=0, column=0, sticky="nsew", padx=(5, 0), pady=5)

        scrollbar = tk.Scrollbar(
            log_box,
            command=self.log_text.yview,
            bg=BG_PANEL,
            troughcolor=BG_MAIN,
            activebackground=FG_AMBER,
        )
        scrollbar.grid(row=0, column=1, sticky="ns", padx=(2, 5), pady=5)
        self.log_text.configure(yscrollcommand=scrollbar.set)

        self.log_text.tag_configure("host", foreground=FG_BRIGHT)
        self.log_text.tag_configure("pico", foreground=FG_AMBER)
        self.log_text.tag_configure("alert", foreground=COLOR_ALERT)
        self.log_text.tag_configure("sys", foreground=FG_DIM)

        tools_row = tk.Frame(parent, bg=BG_MAIN)
        tools_row.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 3))

        self.make_btn(tools_row, "STATUS", lambda: self.send_cmd("STATUS")).pack(
            side="left", padx=(0, 3)
        )
        self.make_btn(tools_row, "ZU", lambda: self.send_cmd("ZU")).pack(
            side="left", padx=2
        )
        self.make_btn(tools_row, "ZD", lambda: self.send_cmd("ZD")).pack(
            side="left", padx=2
        )
        self.make_btn(tools_row, "G0 X30 Y30", lambda: self.send_cmd("G0 X30 Y30")).pack(
            side="left", padx=2
        )

        btn_stop = self.make_btn(tools_row, "STOP [S]", self.emergency_stop, highlight=True)
        btn_stop.configure(fg=COLOR_ALERT)
        btn_stop.pack(side="left", padx=4)

        self.make_btn(tools_row, "LIMPAR LOG", self.clear_log).pack(
            side="right", padx=(3, 0)
        )

        tk.Checkbutton(
            tools_row,
            text="AUTO-SCROLL",
            variable=self.autoscroll_var,
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            selectcolor=BG_INPUT,
            activebackground=BG_MAIN,
            activeforeground=FG_AMBER,
            font=("Courier New", 7, "bold"),
            cursor="hand2",
        ).pack(side="right", padx=4)

        input_box = tk.LabelFrame(
            parent,
            text=" INJETAR COMANDO G-CODE / SERIAL (ENTER PARA ENVIAR | ↑↓ HISTÓRICO) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        input_box.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 4))
        input_box.grid_columnconfigure(1, weight=1)

        tk.Label(
            input_box,
            text="CMD >",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
        ).grid(row=0, column=0, padx=(6, 4), pady=5)

        self.cmd_entry = tk.Entry(
            input_box,
            textvariable=self.cmd_input_var,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            insertbackground=FG_BRIGHT,
            font=("Courier New", 9, "bold"),
            relief="sunken",
            bd=1,
        )
        self.cmd_entry.grid(row=0, column=1, sticky="ew", pady=5)
        self.cmd_entry.bind("<Return>", self.on_send_manual_cmd)
        self.cmd_entry.bind("<Up>", self.on_history_up)
        self.cmd_entry.bind("<Down>", self.on_history_down)

        self.make_btn(
            input_box, "ENVIAR", self.on_send_manual_cmd, width=9, highlight=True
        ).grid(row=0, column=2, padx=(4, 6), pady=5)

    def build_tab_gcode(self, parent):
        """Constrói a aba 03: carregamento de G-Code, preview da mesa e controle de impressão."""
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=0)
        parent.grid_rowconfigure(1, weight=1)

        # Barra superior de seleção de arquivo G-Code
        file_bar = tk.LabelFrame(
            parent,
            text=" ARQUIVO G-CODE (.GCODE / .NC / .TXT) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        file_bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=4, pady=(4, 3))
        file_bar.grid_columnconfigure(1, weight=1)

        self.make_btn(
            file_bar, "ABRIR G-CODE", self.browse_gcode_file, width=13, highlight=True
        ).grid(row=0, column=0, padx=(6, 4), pady=4)

        tk.Label(
            file_bar,
            textvariable=self.gcode_file_var,
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            font=("Courier New", 8),
            anchor="w",
            padx=6,
            pady=3,
            relief="sunken",
            bd=1,
        ).grid(row=0, column=1, sticky="ew", padx=(0, 6), pady=4)

        # Canvas de pré-visualização da área útil da mesa
        preview_box = tk.LabelFrame(
            parent,
            text=" PREVIEW DA MESA (60x60 MM) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        preview_box.grid(row=1, column=0, sticky="nsew", padx=(4, 3), pady=3)
        preview_box.grid_rowconfigure(0, weight=1)
        preview_box.grid_columnconfigure(0, weight=1)

        self.preview_canvas = tk.Canvas(
            preview_box,
            bg=BG_MAIN,
            highlightthickness=1,
            highlightbackground=BORDER_AMBER,
        )
        self.preview_canvas.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        self.preview_canvas.bind("<Configure>", lambda _e: self.redraw_preview())

        # Painel lateral de transformação geométrica e controle de execução
        ctrl_box = tk.LabelFrame(
            parent,
            text=" EXECUÇÃO & MESA ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        ctrl_box.grid(row=1, column=1, sticky="nsew", padx=(3, 4), pady=3)

        tk.Checkbutton(
            ctrl_box,
            text="AJUSTAR NA MESA",
            variable=self.fit_bed_var,
            command=self.recompile_gcode,
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_AMBER,
            font=("Courier New", 8, "bold"),
            cursor="hand2",
        ).pack(anchor="w", padx=6, pady=(4, 1))

        mirror_row = tk.Frame(ctrl_box, bg=BG_PANEL)
        mirror_row.pack(fill="x", padx=6, pady=1)

        tk.Checkbutton(
            mirror_row,
            text="ESPELHAR X",
            variable=self.mirror_x_var,
            command=self.recompile_gcode,
            bg=BG_PANEL,
            fg=FG_AMBER,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_BRIGHT,
            font=("Courier New", 7, "bold"),
            cursor="hand2",
        ).pack(side="left")

        tk.Checkbutton(
            mirror_row,
            text="ESPELHAR Y",
            variable=self.mirror_y_var,
            command=self.recompile_gcode,
            bg=BG_PANEL,
            fg=FG_AMBER,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_BRIGHT,
            font=("Courier New", 7, "bold"),
            cursor="hand2",
        ).pack(side="right")

        margin_row = tk.Frame(ctrl_box, bg=BG_PANEL)
        margin_row.pack(fill="x", padx=6, pady=2)
        tk.Label(
            margin_row,
            text="MARGEM (mm):",
            bg=BG_PANEL,
            fg=FG_AMBER,
            font=("Courier New", 8),
        ).pack(side="left")

        e_margin = tk.Entry(
            margin_row,
            textvariable=self.margin_var,
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            insertbackground=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            width=5,
            justify="center",
            relief="sunken",
            bd=1,
        )
        e_margin.pack(side="right")
        e_margin.bind("<Return>", lambda _e: self.recompile_gcode())

        self.make_btn(
            ctrl_box, "RECALCULAR PREVIEW", self.recompile_gcode, width=21
        ).pack(fill="x", padx=6, pady=(2, 6))

        self.btn_start_job = self.make_btn(
            ctrl_box, "▶ INICIAR DESENHO", self.start_gcode_job, width=21, highlight=True
        )
        self.btn_start_job.configure(fg=COLOR_OK)
        self.btn_start_job.pack(fill="x", padx=6, pady=2)

        self.btn_pause_job = self.make_btn(
            ctrl_box, "⏸ PAUSAR", self.toggle_pause_job, width=21
        )
        self.btn_pause_job.pack(fill="x", padx=6, pady=2)

        btn_abort = self.make_btn(
            ctrl_box, "■ PARAR TUDO [S]", self.abort_gcode_job, width=21, highlight=True
        )
        btn_abort.configure(fg=COLOR_ALERT)
        btn_abort.pack(fill="x", padx=6, pady=2)

        self.make_btn(
            ctrl_box, "HOME (X0 Y0)", lambda: self.send_cmd("G0 X0 Y0"), width=21
        ).pack(fill="x", padx=6, pady=(6, 4))

        # Barra de progresso e status da execução
        tk.Label(
            parent,
            textvariable=self.gcode_progress_var,
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            anchor="w",
            padx=6,
            pady=3,
            relief="sunken",
            bd=1,
        ).grid(row=2, column=0, columnspan=2, sticky="ew", padx=4, pady=(0, 4))

    # ==========================================================================
    # PARSER, ENQUADRAMENTO E RENDERIZAÇÃO DE G-CODE
    # ==========================================================================

    def browse_gcode_file(self):
        """Abre diálogo de seleção de arquivo e dispara a compilação das coordenadas."""
        path = filedialog.askopenfilename(
            title="Selecionar arquivo G-Code",
            filetypes=[
                ("Arquivos G-Code", "*.gcode *.nc *.gc *.ngc *.txt"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                self.raw_gcode_lines = f.readlines()
            self.gcode_file_var.set(os.path.basename(path))
            self.recompile_gcode()
        except Exception as e:
            messagebox.showerror("Erro ao abrir arquivo", str(e))

    def map_to_hardware_coords(self, vx, vy, max_x, max_y):
        """Aplica espelhamento opcional e limita as coordenadas ao curso físico da mesa."""
        hx = (max_x - vx) if self.mirror_x_var.get() else vx
        hy = (max_y - vy) if self.mirror_y_var.get() else vy
        hx = max(0.0, min(max_x, round(hx, 1)))
        hy = max(0.0, min(max_y, round(hy, 1)))
        return hx, hy

    def recompile_gcode(self):
        """
        Processa o arquivo G-Code em duas etapas:
        1. Extrai movimentos lineares (G0/G1) e comandos de caneta (ZU/ZD/M3/M5/Z)
           para determinar os limites (bounding box) do desenho.
        2. Normaliza e escala os pontos para caberem na mesa respeitando a margem,
           gerando tanto as coordenadas visuais do preview quanto os comandos seriais.
        """
        self.save_conf()
        if not self.raw_gcode_lines:
            return

        max_x = self.parse_float(self.max_x_var.get(), 60.0)
        max_y = self.parse_float(self.max_y_var.get(), 60.0)
        margin = max(0.0, min(15.0, self.parse_float(self.margin_var.get(), 5.0)))

        # 1ª passada: interpretação lexical e cálculo dos extremos X/Y
        raw_moves = []
        cur_x, cur_y = 0.0, 0.0
        pen_down = False
        xs, ys = [], []

        for line in self.raw_gcode_lines:
            clean = line.split(";")[0].split("(")[0].strip().upper()
            if not clean:
                continue

            if clean.startswith("M3") or clean == "ZD":
                if not pen_down:
                    pen_down = True
                    raw_moves.append(("ZD", cur_x, cur_y, pen_down))
                continue
            elif clean.startswith("M5") or clean == "ZU":
                if pen_down:
                    pen_down = False
                    raw_moves.append(("ZU", cur_x, cur_y, pen_down))
                continue

            tokens = clean.split()
            cmd = tokens[0]
            if cmd not in ("G0", "G00", "G1", "G01"):
                continue

            new_x, new_y = cur_x, cur_y
            new_z = None
            has_xy = False

            for tok in tokens[1:]:
                if tok.startswith("X"):
                    try:
                        new_x = float(tok[1:])
                        has_xy = True
                    except ValueError:
                        pass
                elif tok.startswith("Y"):
                    try:
                        new_y = float(tok[1:])
                        has_xy = True
                    except ValueError:
                        pass
                elif tok.startswith("Z"):
                    try:
                        new_z = float(tok[1:])
                    except ValueError:
                        pass

            # Compatibilidade com G-Codes padrão que controlam a caneta via eixo Z numérico
            if new_z is not None:
                want_down = new_z <= 0.0
                if want_down != pen_down:
                    pen_down = want_down
                    raw_moves.append(("ZD" if pen_down else "ZU", cur_x, cur_y, pen_down))

            if has_xy and (abs(new_x - cur_x) > 0.05 or abs(new_y - cur_y) > 0.05):
                cur_x, cur_y = new_x, new_y
                xs.append(cur_x)
                ys.append(cur_y)
                g_type = "G1" if pen_down else "G0"
                raw_moves.append((g_type, cur_x, cur_y, pen_down))

        if not xs or not ys:
            self.compiled_ops = []
            self.gcode_progress_var.set("NENHUM MOVIMENTO X/Y ENCONTRADO NO ARQUIVO")
            self.redraw_preview()
            return

        min_rx, max_rx = min(xs), max(xs)
        min_ry, max_ry = min(ys), max(ys)
        span_x = max(0.001, max_rx - min_rx)
        span_y = max(0.001, max_ry - min_ry)

        usable_x = max(10.0, max_x - 2.0 * margin)
        usable_y = max(10.0, max_y - 2.0 * margin)

        if self.fit_bed_var.get():
            scale = min(usable_x / span_x, usable_y / span_y)
            off_x = margin + (usable_x - span_x * scale) / 2.0
            off_y = margin + (usable_y - span_y * scale) / 2.0
        else:
            scale = 1.0
            off_x = 0.0
            off_y = 0.0

        # 2ª passada: geração da fila final de instruções para o microcontrolador
        self.compiled_ops = [("ZU", 0.0, 0.0, False)]
        for op, rx, ry, p_down in raw_moves:
            if op in ("ZU", "ZD"):
                if self.compiled_ops[-1][0] != op:
                    vx = self.compiled_ops[-1][1]
                    vy = self.compiled_ops[-1][2]
                    self.compiled_ops.append((op, vx, vy, p_down))
            else:
                if self.fit_bed_var.get():
                    vx = off_x + (rx - min_rx) * scale
                    vy = off_y + (ry - min_ry) * scale
                else:
                    vx = rx
                    vy = ry
                vx = max(0.0, min(max_x, round(vx, 1)))
                vy = max(0.0, min(max_y, round(vy, 1)))

                hx, hy = self.map_to_hardware_coords(vx, vy, max_x, max_y)
                self.compiled_ops.append((f"{op} X{hx:.1f} Y{hy:.1f}", vx, vy, p_down))

        if self.compiled_ops[-1][0] != "ZU":
            self.compiled_ops.append(("ZU", 0.0, 0.0, False))
        self.compiled_ops.append(("G0 X0.0 Y0.0", 0.0, 0.0, False))

        mirror_tags = []
        if self.mirror_x_var.get():
            mirror_tags.append("MIRROR-X")
        if self.mirror_y_var.get():
            mirror_tags.append("MIRROR-Y")
        m_info = f" | {'+'.join(mirror_tags)}" if mirror_tags else ""

        self.gcode_progress_var.set(
            f"PRONTO: {len(self.compiled_ops)} CMD | ESCALA: {scale:.2f}x{m_info}"
        )
        self.redraw_preview(done_idx=0)

    def redraw_preview(self, done_idx=0):
        """Desenha a grade milimetrada da mesa e os vetores de deslocamento e traço."""
        c = self.preview_canvas
        c.delete("all")
        w = max(120, c.winfo_width())
        h = max(120, c.winfo_height())

        max_x = max(1.0, self.parse_float(self.max_x_var.get(), 60.0))
        max_y = max(1.0, self.parse_float(self.max_y_var.get(), 60.0))

        pad = 14
        scale = min((w - 2 * pad) / max_x, (h - 2 * pad) / max_y)
        ox = (w - max_x * scale) / 2.0
        oy = (h - max_y * scale) / 2.0

        def to_px(xm, ym):
            px = ox + xm * scale
            py = oy + (max_y - ym) * scale
            return px, py

        # Moldura da mesa e subdivisões a cada 10 mm
        x0, y0 = to_px(0, max_y)
        x1, y1 = to_px(max_x, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=BORDER_AMBER, width=1)

        for gx in range(10, int(max_x), 10):
            px, _ = to_px(gx, 0)
            c.create_line(px, y0, px, y1, fill="#1E140A", dash=(2, 4))
        for gy in range(10, int(max_y), 10):
            _, py = to_px(0, gy)
            c.create_line(x0, py, x1, py, fill="#1E140A", dash=(2, 4))

        if not self.compiled_ops:
            c.create_text(
                w / 2,
                h / 2,
                text="Carregue um .gcode\npara visualizar",
                fill=FG_DIM,
                font=("Courier New", 8),
                justify="center",
            )
            return

        prev_x, prev_y = 0.0, 0.0
        for idx, (cmd, vx, vy, pen_down) in enumerate(self.compiled_ops):
            if cmd.startswith(("G0", "G1")):
                p0 = to_px(prev_x, prev_y)
                p1 = to_px(vx, vy)
                if pen_down:
                    # Traços já executados ficam em verde; pendentes ficam em âmbar
                    color = COLOR_OK if idx <= done_idx else FG_AMBER
                    c.create_line(p0[0], p0[1], p1[0], p1[1], fill=color, width=2)
                else:
                    c.create_line(
                        p0[0], p0[1], p1[0], p1[1], fill="#4A2E12", dash=(2, 3), width=1
                    )
                prev_x, prev_y = vx, vy

    # ==========================================================================
    # EXECUÇÃO SINCRONIZADA DO TRABALHO G-CODE (WORKER THREAD)
    # ==========================================================================

    def start_gcode_job(self):
        """Valida conexão e inicia a thread de envio sequencial de comandos G-Code."""
        if not (self.ser and self.ser.is_open):
            messagebox.showwarning("Plotter Offline", "Conecte ao Pico antes de iniciar.")
            return

        if not self.compiled_ops:
            messagebox.showinfo("Sem G-Code", "Carregue um arquivo .gcode primeiro.")
            return

        if self.job_running:
            self.job_paused = False
            self.btn_pause_job.configure(text="⏸ PAUSAR")
            return

        if self.arcade_mode.get():
            self.toggle_arcade_mode()

        self.job_running = True
        self.job_paused = False
        self.job_stop_flag = False
        threading.Thread(target=self.run_gcode_worker, daemon=True).start()

    def toggle_pause_job(self):
        """Alterna entre pausa e retomada durante a execução de um trabalho."""
        if not self.job_running:
            return
        self.job_paused = not self.job_paused
        if self.job_paused:
            self.btn_pause_job.configure(text="▶ CONTINUAR")
            self.gcode_progress_var.set("DESENHO PAUSADO PELO OPERADOR")
        else:
            self.btn_pause_job.configure(text="⏸ PAUSAR")

    def abort_gcode_job(self):
        """Cancela imediatamente o trabalho em andamento, para os motores e eleva a caneta."""
        self.job_stop_flag = True
        self.job_paused = False
        self.ack_event.set()
        self.emergency_stop()
        self.send_cmd("ZU")

    def run_gcode_worker(self):
        """
        Envia cada instrução compilada aguardando o reconhecimento ('ok') do firmware
        antes de avançar para o próximo segmento.
        """
        total = len(self.compiled_ops)
        self.after(0, self.log_msg, f"Iniciando trabalho G-Code ({total} passos)...", "sys")

        for idx, (cmd, _vx, _vy, _pen) in enumerate(self.compiled_ops):
            while self.job_paused and not self.job_stop_flag:
                time.sleep(0.05)

            if self.job_stop_flag:
                break

            self.ack_event.clear()
            ok_send = self.send_cmd(cmd)
            if not ok_send:
                break

            self.after(
                0,
                self.gcode_progress_var.set,
                f"EXECUTANDO [{idx + 1}/{total}]: {cmd}",
            )
            self.after(0, self.redraw_preview, idx)

            got_ack = self.ack_event.wait(timeout=15.0)
            if not got_ack and not self.job_stop_flag:
                self.after(
                    0,
                    self.log_msg,
                    f"[TIMEOUT] Pico não respondeu 'ok' para '{cmd}'. Abortando.",
                    "alert",
                )
                break

            time.sleep(0.03)

        aborted = self.job_stop_flag
        self.job_running = False
        self.job_paused = False
        self.job_stop_flag = False
        self.after(0, self.btn_pause_job.configure, {"text": "⏸ PAUSAR"})

        if aborted:
            self.after(0, self.gcode_progress_var.set, "TRABALHO INTERROMPIDO")
        else:
            self.after(0, self.gcode_progress_var.set, "DESENHO CONCLUÍDO COM SUCESSO!")
            self.after(0, self.log_msg, "Trabalho G-Code finalizado!", "sys")

    # ==========================================================================
    # TERMINAL MANUAL E HISTÓRICO DE COMANDOS
    # ==========================================================================

    def on_send_manual_cmd(self, _event=None):
        """Envia o comando digitado no campo do terminal e registra no histórico."""
        raw = self.cmd_input_var.get().strip()
        if not raw:
            return "break"

        if self.arcade_mode.get():
            self.toggle_arcade_mode()

        if not self.cmd_history or self.cmd_history[-1] != raw:
            self.cmd_history.append(raw)
        self.history_idx = len(self.cmd_history)

        self.cmd_input_var.set("")
        self.send_cmd(raw)
        return "break"

    def on_history_up(self, _event):
        """Navega para comandos anteriores no histórico do terminal."""
        if self.arcade_mode.get() or not self.cmd_history:
            return
        self.history_idx = max(0, self.history_idx - 1)
        self.cmd_input_var.set(self.cmd_history[self.history_idx])
        self.cmd_entry.icursor("end")
        return "break"

    def on_history_down(self, _event):
        """Navega para comandos mais recentes no histórico do terminal."""
        if self.arcade_mode.get() or not self.cmd_history:
            return
        self.history_idx = min(len(self.cmd_history), self.history_idx + 1)
        if self.history_idx == len(self.cmd_history):
            self.cmd_input_var.set("")
        else:
            self.cmd_input_var.set(self.cmd_history[self.history_idx])
            self.cmd_entry.icursor("end")
        return "break"

    def clear_log(self):
        """Limpa o histórico visual da janela de log serial."""
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    # ==========================================================================
    # COMUNICAÇÃO SERIAL E INTERPRETAÇÃO DE TELEMETRIA
    # ==========================================================================

    def refresh_ports(self):
        """Lista as portas seriais disponíveis no sistema operacional."""
        ports = ["/dev/ttyACM0", "/dev/ttyACM1", "/dev/ttyUSB0"]
        if serial is not None:
            detected = [p.device for p in serial.tools.list_ports.comports()]
            for d in detected:
                if d not in ports:
                    ports.insert(0, d)
        self.port_combo["values"] = ports

    def toggle_connection(self):
        """Alterna entre conectar e desconectar da porta serial selecionada."""
        if self.ser and self.ser.is_open:
            self.disconnect_serial()
        else:
            self.connect_serial()

    def connect_serial(self):
        """Abre a conexão serial a 115200 bps e inicia a thread de escuta."""
        if serial is None:
            messagebox.showerror(
                "PySerial ausente",
                "Instale a biblioteca pyserial:\npip install pyserial",
            )
            return

        port = self.port_var.get().strip()
        if not port:
            return

        try:
            self.ser = serial.Serial(port, 115200, timeout=0.1)
            time.sleep(0.4)
            self.reader_running = True
            self.reader_thread = threading.Thread(target=self.read_serial_loop, daemon=True)
            self.reader_thread.start()

            self.status_conn_var.set("ONLINE")
            self.lbl_status.configure(fg=COLOR_OK)
            self.btn_connect.configure(text="DESCONECTAR")
            self.save_conf()
            self.log_msg(f"Conectado em {port} @ 115200 bps.", tag="sys")

            self.after(300, self.sync_inversions_to_pico)
        except Exception as e:
            self.log_msg(f"[ERRO SERIAL] Não foi possível abrir {port}: {e}", tag="alert")

    def disconnect_serial(self):
        """Encerra a thread de leitura, envia parada de segurança e fecha a porta serial."""
        self.job_stop_flag = True
        self.ack_event.set()
        self.reader_running = False
        if self.ser:
            try:
                if self.ser.is_open:
                    self.ser.write(b"S\n")
                    self.ser.close()
            except Exception:
                pass
        self.ser = None
        self.status_conn_var.set("OFFLINE")
        self.lbl_status.configure(fg=COLOR_ALERT)
        self.btn_connect.configure(text="CONECTAR")
        self.log_msg("Conexão serial encerrada.", tag="sys")

    def read_serial_loop(self):
        """Loop contínuo em background que lê respostas do microcontrolador."""
        while self.reader_running and self.ser and self.ser.is_open:
            try:
                line = self.ser.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    if line.lower().startswith("ok"):
                        self.ack_event.set()
                    self.after(0, self.handle_serial_line, line)
            except Exception:
                if self.reader_running:
                    self.after(0, self.disconnect_serial)
                break

    def parse_and_store_adc(self, line):
        """Captura valores de calibração ADC retornados pelo firmware e salva no JSON."""
        updated = False

        m_xmin = re.search(r"ZERO X calibrado!\s*\(ADC:\s*(\d+)", line, re.IGNORECASE)
        if m_xmin:
            self.conf["min_adc_x"] = int(m_xmin.group(1))
            updated = True

        m_xmax = re.search(r"TOPO X calibrado!\s*\(ADC:\s*(\d+)", line, re.IGNORECASE)
        if m_xmax:
            self.conf["max_adc_x"] = int(m_xmax.group(1))
            updated = True

        m_ymin = re.search(r"ZERO Y calibrado!\s*\(ADC:\s*(\d+)", line, re.IGNORECASE)
        if m_ymin:
            self.conf["min_adc_y"] = int(m_ymin.group(1))
            updated = True

        m_ymax = re.search(r"TOPO Y calibrado!\s*\(ADC:\s*(\d+)", line, re.IGNORECASE)
        if m_ymax:
            self.conf["max_adc_y"] = int(m_ymax.group(1))
            updated = True

        if updated:
            self.save_conf()

    def handle_serial_line(self, line):
        """Atualiza a barra de telemetria e exibe a resposta recebida no log."""
        if "X_ADC:" in line or "Y_ADC:" in line:
            self.telemetry_var.set(line)
        self.parse_and_store_adc(line)
        self.log_msg(f"PICO > {line}", tag="pico")

    def send_cmd(self, cmd, save=False, silent=False):
        """Transmite uma linha de comando ASCII terminada em '\\n' pela porta serial."""
        if save:
            self.save_conf()

        if not (self.ser and self.ser.is_open):
            if not silent:
                self.log_msg(f"[OFFLINE] Comando '{cmd}' não enviado.", tag="alert")
            return False

        try:
            self.ser.write((cmd.strip() + "\n").encode("utf-8"))
            if not silent:
                self.after(0, self.log_msg, f"HOST > {cmd}", "host")
            return True
        except Exception as e:
            self.after(0, self.log_msg, f"[ERRO ENVIO] {e}", "alert")
            return False

    # ==========================================================================
    # CALIBRAÇÃO, INVERSÃO DE EIXOS E MODO ARCADE
    # ==========================================================================

    def update_inv_buttons(self):
        """Atualiza os rótulos dos botões de inversão conforme o estado atual."""
        self.btn_inv_x.configure(
            text=f"EIXO X: {'INVERTIDO' if self.inv_x_var.get() else 'NORMAL'}"
        )
        self.btn_inv_y.configure(
            text=f"EIXO Y: {'INVERTIDO' if self.inv_y_var.get() else 'NORMAL'}"
        )
        self.btn_inv_z.configure(
            text=f"EIXO Z: {'INVERTIDO' if self.inv_z_var.get() else 'NORMAL'}"
        )

    def toggle_axis_inv(self, axis):
        """Inverte o sentido lógico de um eixo individual e salva no JSON."""
        if axis == "X":
            self.inv_x_var.set(not self.inv_x_var.get())
            self.send_cmd("INVX")
        elif axis == "Y":
            self.inv_y_var.set(not self.inv_y_var.get())
            self.send_cmd("INVY")
        elif axis == "Z":
            self.inv_z_var.set(not self.inv_z_var.get())
            self.send_cmd("INVZ")

        self.update_inv_buttons()
        self.save_conf()

    def sync_inversions_to_pico(self):
        """Sincroniza com o microcontrolador as inversões salvas no arquivo JSON."""
        self.save_conf()
        if not (self.ser and self.ser.is_open):
            self.log_msg("[OFFLINE] Conecte ao Pico para aplicar inversões.", tag="alert")
            return

        applied = []
        if self.inv_x_var.get():
            self.send_cmd("INVX")
            applied.append("X")
        if self.inv_y_var.get():
            self.send_cmd("INVY")
            applied.append("Y")
        if self.inv_z_var.get():
            self.send_cmd("INVZ")
            applied.append("Z")

        if applied:
            self.log_msg(f"Inversões sincronizadas do JSON: {', '.join(applied)}", tag="sys")
        else:
            self.log_msg("Todos os eixos em sentido NORMAL conforme JSON.", tag="sys")

    def send_max_limit(self, axis):
        """Envia o comando de calibração de fim de curso máximo (SETXMAX / SETYMAX)."""
        raw = self.max_x_var.get() if axis == "X" else self.max_y_var.get()
        val = self.parse_float(raw, -1.0)
        if val <= 0:
            self.log_msg(f"[ERRO] Valor inválido para curso máximo de {axis}: '{raw}'", tag="alert")
            return

        if axis == "X":
            self.max_x_var.set(f"{val:.1f}")
            self.send_cmd(f"SETXMAX {val:.1f}", save=True)
        else:
            self.max_y_var.set(f"{val:.1f}")
            self.send_cmd(f"SETYMAX {val:.1f}", save=True)

    def emergency_stop(self):
        """Aciona parada imediata de todos os atuadores."""
        self.pressed_keys.clear()
        self.send_cmd("S")

    def toggle_arcade_mode(self):
        """Habilita ou desabilita o controle direto pelos direcionais do teclado."""
        novo_estado = not self.arcade_mode.get()
        self.arcade_mode.set(novo_estado)
        self.pressed_keys.clear()

        if novo_estado:
            self.focus_set()
            self.btn_arcade.configure(
                text="[ MODO ARCADE: ATIVO ] - USE SETAS E ESPAÇO!",
                bg=FG_AMBER,
                fg=BG_MAIN,
            )
            self.lbl_arcade_hint.configure(fg=FG_BRIGHT)
            self.log_msg("Modo Arcade ATIVADO. Setas movem X/Y, Espaço baixa/sobe Z.", tag="sys")
        else:
            self.emergency_stop()
            self.btn_arcade.configure(
                text="[ MODO ARCADE: DESATIVADO ] - CLIQUE PARA HABILITAR TECLADO",
                bg=BG_INPUT,
                fg=FG_AMBER,
            )
            self.lbl_arcade_hint.configure(fg=FG_DIM)
            self.log_msg("Modo Arcade DESATIVADO.", tag="sys")

    def bind_keyboard_events(self):
        """Associa eventos globais de pressionamento e liberação de teclas."""
        self.bind_all("<KeyPress>", self.on_key_press)
        self.bind_all("<KeyRelease>", self.on_key_release)

    def on_key_press(self, event):
        """Trata pressionamento de teclas no modo manual (ignorando auto-repeat do SO)."""
        key = event.keysym

        if key == "Escape":
            self.emergency_stop()
            return

        if not self.arcade_mode.get():
            return

        if key in self.pressed_keys:
            return "break"

        if key == "Up":
            self.pressed_keys.add(key)
            self.send_cmd("U")
            return "break"
        elif key == "Down":
            self.pressed_keys.add(key)
            self.send_cmd("D")
            return "break"
        elif key == "Left":
            self.pressed_keys.add(key)
            self.send_cmd("L")
            return "break"
        elif key == "Right":
            self.pressed_keys.add(key)
            self.send_cmd("R")
            return "break"
        elif key == "space":
            self.pressed_keys.add(key)
            self.send_cmd("ZD")
            return "break"

    def on_key_release(self, event):
        """Interrompe o movimento ao soltar as setas ou recolhe a caneta ao soltar Espaço."""
        key = event.keysym
        if key not in self.pressed_keys:
            return

        self.pressed_keys.discard(key)

        if not self.arcade_mode.get():
            return

        if key in ("Up", "Down", "Left", "Right"):
            self.send_cmd("S")
            return "break"
        elif key == "space":
            self.send_cmd("ZU")
            return "break"

    # ==========================================================================
    # LOG DE TERMINAL E ENCERRAMENTO SEGURO
    # ==========================================================================

    def log_msg(self, msg, tag="pico"):
        """Adiciona uma mensagem com carimbo de tempo (milissegundos) no terminal."""
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{ts}] {msg}\n", tag)
        if self.autoscroll_var.get():
            self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def on_close(self):
        """Salva configurações, encerra a comunicação serial e fecha a aplicação."""
        self.save_conf()
        self.disconnect_serial()
        self.destroy()


if __name__ == "__main__":
    app = PlotterOsborneGUI()
    app.mainloop()
