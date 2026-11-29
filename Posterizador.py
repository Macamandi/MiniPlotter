#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
MÓDULO CAM UNIFICADO: VETORIZAÇÃO RASTER (STENCIL) E CONVERSÃO VETORIAL (SVG)
================================================================================
Projeto:      Mini Plotter CNC Cartesiana (2 Eixos + Z) em Malha Fechada
Repositório:  https://github.com/Macamandi/MiniPlotter
Versão:       1.1 (Unificação Raster/Stencil + Vetor SVG)
Licença:      Uso Acadêmico / Educacional

Descrição Geral:
    Ferramenta desktop desenvolvida em Python/Tkinter para geração assistida
    por computador (CAM) de trajetórias cartesianas (G-Code) compatíveis com
    a arquitetura de controle em malha fechada da Mini Plotter.

    O software opera em dois modos distintos sobre a mesma área útil calibrada:
      1. Modo Raster (Stencil / Cutout): Converte imagens matriciais (PNG, JPG,
         BMP) em contornos vetoriais por meio de filtragem de mediana,
         limiarização binária, extração sub-pixel via Marching Squares,
         simplificação geométrica Ramer-Douglas-Peucker (RDP), ortogonalização
         opcional (90°) e preenchimento por hachura boustrophedon.
      2. Modo Vetor (SVG): Importa desenhos vetoriais escaláveis (.svg),
         discretiza primitivas geométricas e curvas paramétricas (Bézier/Arcos),
         preserva a escala física real (96 DPI -> mm) ou ajusta proporcionalmente
         à mesa, e gera múltiplos passes de reforço para trilhas de PCB ou arte.

Dependências:
    - Biblioteca padrão Python 3.10+ (math, os, tkinter)
    - Pillow (PIL): processamento de imagens raster
    - svgpathtools (opcional): análise e discretização de caminhos SVG
================================================================================
"""

import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageFilter, ImageOps

try:
    from svgpathtools import svg2paths
    HAS_SVGPATHTOOLS = True
except ImportError:
    HAS_SVGPATHTOOLS = False

# ==============================================================================
# CONSTANTES VISUAIS (TEMA TERMINAL ÂMBAR / OSBORNE)
# ==============================================================================
BG_MAIN = "#0D0905"
BG_PANEL = "#171008"
BG_INPUT = "#21160B"
BG_ACTIVE = "#3B2610"
FG_AMBER = "#FF9900"
FG_BRIGHT = "#FFC266"
FG_DIM = "#A66300"
BORDER_AMBER = "#CC7A00"
COLOR_OK = "#66FF66"
COLOR_WARN = "#FF5533"

# Fator de conversão padrão W3C/CSS (1 px a 96 DPI = 25.4 / 96 mm)
PX_TO_MM_96DPI = 25.4 / 96.0


class StencilPosterMaker(tk.Tk):
    """
    Interface gráfica principal do módulo CAM unificado (Raster Stencil + SVG).
    Gerencia parâmetros da mesa, pipelines geométricos, pré-visualização
    vetorial em tempo real e exportação de instruções G-Code (G0/G1/ZU/ZD).
    """

    def __init__(self):
        super().__init__()
        self.title("MACAMANDI CAM // STENCIL & SVG v1.1")
        self.geometry("780x560")
        self.minsize(700, 500)
        self.configure(bg=BG_MAIN)

        # Estado interno da aplicação
        self.mode = "RASTER"  # Modos suportados: "RASTER" ou "SVG"
        self.img_original = None
        self.img_path = ""
        self.svg_path = ""

        # Lista de polilinhas processadas no sistema de coordenadas da mesa (mm)
        self.polylines_mm = []

        # Parâmetros físicos compartilhados da área útil (mm)
        self.bed_w_var = tk.StringVar(value="60.0")
        self.bed_h_var = tk.StringVar(value="60.0")
        self.margin_var = tk.StringVar(value="5.0")

        # Parâmetros do pipeline Raster / Stencil
        self.thresh_var = tk.IntVar(value=128)
        self.cutout_var = tk.IntVar(value=2)
        self.rdp_var = tk.DoubleVar(value=1.2)
        self.min_len_var = tk.DoubleVar(value=3.0)
        self.invert_var = tk.BooleanVar(value=False)
        self.ortho_var = tk.BooleanVar(value=False)
        self.fill_var = tk.BooleanVar(value=False)
        self.fill_step_var = tk.DoubleVar(value=1.5)
        self.show_bg_var = tk.BooleanVar(value=True)

        # Parâmetros do pipeline Vetorial / SVG
        self.svg_curve_res_var = tk.IntVar(value=32)
        self.svg_passes_var = tk.IntVar(value=1)
        self.svg_px_to_mm_var = tk.BooleanVar(value=True)
        self.svg_fit_bed_var = tk.BooleanVar(value=False)
        self.svg_center_var = tk.BooleanVar(value=True)
        self.svg_optimize_var = tk.BooleanVar(value=True)

        self.stats_var = tk.StringVar(value="MODO RASTER // AGUARDANDO IMAGEM (PNG / JPG / BMP)")
        self._debounce_id = None

        self.build_ui()

    # ==========================================================================
    # CONSTRUÇÃO DA INTERFACE GRÁFICA (TKINTER)
    # ==========================================================================
    def make_btn(self, parent, text, cmd, highlight=False, width=None):
        """Cria um botão estilizado conforme a paleta monocromática âmbar."""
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
        """Estrutura os painéis de controle (esquerdo) e pré-visualização (direito)."""
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Painel Esquerdo: Parâmetros e Abas de Operação
        ctrl = tk.Frame(
            self, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        ctrl.grid(row=0, column=0, sticky="ns", padx=(6, 3), pady=6)

        # Barra de seleção de modo (Raster vs. Vetor SVG)
        tab_bar = tk.Frame(ctrl, bg=BG_PANEL)
        tab_bar.pack(fill="x", padx=6, pady=(6, 4))
        tab_bar.grid_columnconfigure(0, weight=1)
        tab_bar.grid_columnconfigure(1, weight=1)

        self.btn_tab_raster = self.make_btn(
            tab_bar, "[ RASTER / STENCIL ]", lambda: self.switch_mode("RASTER"), highlight=True
        )
        self.btn_tab_raster.grid(row=0, column=0, sticky="ew", padx=(0, 2))

        self.btn_tab_svg = self.make_btn(
            tab_bar, "[ VETOR / SVG ]", lambda: self.switch_mode("SVG"), highlight=False
        )
        self.btn_tab_svg.grid(row=0, column=1, sticky="ew", padx=(2, 0))

        # Botão contextual de carregamento de arquivo
        self.btn_open = self.make_btn(
            ctrl, "1. ABRIR IMAGEM", self.open_source_file, highlight=True
        )
        self.btn_open.pack(fill="x", padx=6, pady=(2, 4))

        # Configuração física da mesa de plotagem (mm)
        dim_box = tk.LabelFrame(
            ctrl,
            text=" MESA & MARGEM (MM) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        dim_box.pack(fill="x", padx=6, pady=3)

        row_dim = tk.Frame(dim_box, bg=BG_PANEL)
        row_dim.pack(fill="x", padx=4, pady=4)
        for lbl_txt, var in [("X:", self.bed_w_var), ("Y:", self.bed_h_var), ("M:", self.margin_var)]:
            tk.Label(
                row_dim, text=lbl_txt, bg=BG_PANEL, fg=FG_AMBER, font=("Courier New", 8, "bold")
            ).pack(side="left")
            e = tk.Entry(
                row_dim,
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
            e.bind("<Return>", lambda _e: self.schedule_process())

        # Contêiner dinâmico para alternância entre os controles Raster e SVG
        self.mode_container = tk.Frame(ctrl, bg=BG_PANEL)
        self.mode_container.pack(fill="both", expand=True)

        # --- SUBPAINEL 1: MODO RASTER / STENCIL ---
        self.frame_raster = tk.Frame(self.mode_container, bg=BG_PANEL)

        fx_box = tk.LabelFrame(
            self.frame_raster,
            text=" EFEITO STENCIL / CUTOUT ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        fx_box.pack(fill="x", padx=6, pady=3)

        self.add_slider(fx_box, "LIMIAR B&W (0-255):", self.thresh_var, 0, 255, 1)
        self.add_slider(fx_box, "BLOCO CUTOUT (0-4):", self.cutout_var, 0, 4, 1)
        self.add_slider(fx_box, "ANGULARIDADE RDP (mm):", self.rdp_var, 0.0, 4.0, 0.2)
        self.add_slider(fx_box, "DESCARTAR MIGALHA (mm):", self.min_len_var, 0.0, 12.0, 0.5)

        opt_box = tk.LabelFrame(
            self.frame_raster,
            text=" ESTILO & PREENCHIMENTO ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        opt_box.pack(fill="x", padx=6, pady=3)

        for txt, var in [
            ("INVERTER PRETO/BRANCO", self.invert_var),
            ("MODO ORTOGONAL (90°)", self.ortho_var),
            ("HACHURA INTERNA", self.fill_var),
            ("MOSTRAR FUNDO B&W", self.show_bg_var),
        ]:
            tk.Checkbutton(
                opt_box,
                text=txt,
                variable=var,
                command=self.schedule_process,
                bg=BG_PANEL,
                fg=FG_BRIGHT,
                selectcolor=BG_INPUT,
                activebackground=BG_PANEL,
                activeforeground=FG_AMBER,
                font=("Courier New", 8, "bold"),
                cursor="hand2",
            ).pack(anchor="w", padx=4, pady=1)

        self.add_slider(opt_box, "PASSO HACHURA (mm):", self.fill_step_var, 0.8, 4.0, 0.2)

        # --- SUBPAINEL 2: MODO VETOR / SVG ---
        self.frame_svg = tk.Frame(self.mode_container, bg=BG_PANEL)

        svg_geom_box = tk.LabelFrame(
            self.frame_svg,
            text=" ESCALA & PROPORÇÃO SVG ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        svg_geom_box.pack(fill="x", padx=6, pady=3)

        for txt, var in [
            ("ESCALAR PX -> MM (96 DPI)", self.svg_px_to_mm_var),
            ("AJUSTAR À MESA (FIT)", self.svg_fit_bed_var),
            ("CENTRALIZAR NA MESA", self.svg_center_var),
            ("OTIMIZAR ORDEM DOS TRAÇOS", self.svg_optimize_var),
            ("MODO ORTOGONAL (90°)", self.ortho_var),
        ]:
            tk.Checkbutton(
                svg_geom_box,
                text=txt,
                variable=var,
                command=self.schedule_process,
                bg=BG_PANEL,
                fg=FG_BRIGHT,
                selectcolor=BG_INPUT,
                activebackground=BG_PANEL,
                activeforeground=FG_AMBER,
                font=("Courier New", 8, "bold"),
                cursor="hand2",
            ).pack(anchor="w", padx=4, pady=2)

        svg_param_box = tk.LabelFrame(
            self.frame_svg,
            text=" TRAÇADO & PASSES (PCB / ARTE) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        svg_param_box.pack(fill="x", padx=6, pady=3)

        self.add_slider(svg_param_box, "RESOLUÇÃO DE CURVAS (pts):", self.svg_curve_res_var, 8, 80, 4)
        self.add_slider(svg_param_box, "SIMPLIFICAÇÃO RDP (mm):", self.rdp_var, 0.0, 2.0, 0.1)
        self.add_slider(svg_param_box, "QTD. DE PASSES (REFORÇO):", self.svg_passes_var, 1, 5, 1)

        self.lbl_svg_dims = tk.Label(
            self.frame_svg,
            text="DIMENSÃO FÍSICA SVG:\n-- x -- mm",
            bg=BG_INPUT,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            relief="sunken",
            bd=1,
            pady=6,
        )
        self.lbl_svg_dims.pack(fill="x", padx=6, pady=6)

        # Exibe inicialmente o subpainel Raster
        self.frame_raster.pack(fill="both", expand=True)

        # Botões de execução e exportação no rodapé do painel de controle
        self.make_btn(
            ctrl, "REPROCESSAR AGORA", self.process_pipeline
        ).pack(fill="x", padx=6, pady=(4, 3))

        self.btn_export = self.make_btn(
            ctrl, "2. SALVAR .GCODE", self.export_gcode, highlight=True
        )
        self.btn_export.configure(fg=COLOR_OK)
        self.btn_export.pack(fill="x", padx=6, pady=(3, 6))

        # Painel Direito: Canvas Vetorial e Barra de Telemetria
        right = tk.Frame(
            self, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        right.grid(row=0, column=1, sticky="nsew", padx=(3, 6), pady=6)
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

        self.lbl_stats = tk.Label(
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
        )
        self.lbl_stats.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 6))

    def switch_mode(self, new_mode):
        """Alterna a interface entre o modo de entrada Raster e o modo Vetorial SVG."""
        if new_mode == "SVG" and not HAS_SVGPATHTOOLS:
            messagebox.showwarning(
                "Dependência Ausente",
                "A biblioteca 'svgpathtools' não está instalada no ambiente.\n"
                "Execute no terminal:\n\npip install svgpathtools",
            )
            return

        self.mode = new_mode
        if self.mode == "RASTER":
            self.frame_svg.pack_forget()
            self.frame_raster.pack(fill="both", expand=True)
            self.btn_tab_raster.configure(bg=BG_ACTIVE, fg=FG_BRIGHT)
            self.btn_tab_svg.configure(bg=BG_INPUT, fg=FG_AMBER)
            self.btn_open.configure(text="1. ABRIR IMAGEM")
            if self.img_original is not None:
                self.process_pipeline()
            else:
                self.polylines_mm = []
                self.stats_var.set("MODO RASTER // AGUARDANDO IMAGEM (PNG / JPG / BMP)")
                self.redraw_canvas()
        else:
            self.frame_raster.pack_forget()
            self.frame_svg.pack(fill="both", expand=True)
            self.btn_tab_svg.configure(bg=BG_ACTIVE, fg=FG_BRIGHT)
            self.btn_tab_raster.configure(bg=BG_INPUT, fg=FG_AMBER)
            self.btn_open.configure(text="1. ABRIR ARQUIVO .SVG")
            if self.svg_path:
                self.process_pipeline()
            else:
                self.polylines_mm = []
                self.stats_var.set("MODO SVG // AGUARDANDO ARQUIVO VETORIAL (.SVG)")
                self.redraw_canvas()

    def add_slider(self, parent, label, var, frm, to, res):
        """Adiciona um controle deslizante padronizado com agendamento de atualização."""
        tk.Label(
            parent,
            text=label,
            bg=BG_PANEL,
            fg=FG_AMBER,
            font=("Courier New", 7, "bold"),
            anchor="w",
        ).pack(fill="x", padx=6, pady=(2, 0))

        sc = tk.Scale(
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
            length=195,
            command=lambda _v: self.schedule_process(),
        )
        sc.pack(fill="x", padx=6, pady=(0, 2))

    def schedule_process(self):
        """Aplica debounce de 60 ms para evitar reprocessamento excessivo durante arraste."""
        if self._debounce_id is not None:
            self.after_cancel(self._debounce_id)
        self._debounce_id = self.after(60, self.process_pipeline)

    def parse_float(self, raw, fallback):
        """Converte strings numéricas (aceitando vírgula ou ponto) com valor padrão seguro."""
        try:
            return float(str(raw).replace(",", "."))
        except ValueError:
            return fallback

    # ==========================================================================
    # ENTRADA DE ARQUIVOS (RASTER E SVG)
    # ==========================================================================
    def open_source_file(self):
        """Direciona a seleção de arquivo conforme a aba ativa."""
        if self.mode == "RASTER":
            self.load_image()
        else:
            self.load_svg()

    def load_image(self):
        """Carrega imagem matricial, remove canal alfa sobre fundo branco e converte para 8-bit."""
        path = filedialog.askopenfilename(
            title="Selecionar imagem raster",
            filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Todos", "*.*")],
        )
        if not path:
            return

        try:
            img = Image.open(path)
            if img.mode in ("RGBA", "LA") or ("transparency" in img.info):
                bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
                img = Image.alpha_composite(bg, img.convert("RGBA")).convert("L")
            else:
                img = img.convert("L")

            self.img_original = img
            self.img_path = path
            self.process_pipeline()
        except Exception as e:
            messagebox.showerror("Erro ao abrir imagem", str(e))

    def load_svg(self):
        """Carrega caminho de arquivo vetorial SVG para processamento."""
        path = filedialog.askopenfilename(
            title="Selecionar arquivo vetorial SVG",
            filetypes=[("Arquivos SVG", "*.svg"), ("Todos", "*.*")],
        )
        if not path:
            return

        self.svg_path = path
        self.process_pipeline()

    # ==========================================================================
    # PIPELINES DE PROCESSAMENTO CAM
    # ==========================================================================
    def process_pipeline(self):
        """Executa o pipeline CAM correspondente ao modo selecionado."""
        self._debounce_id = None
        if self.mode == "RASTER":
            self.process_raster_pipeline()
        else:
            self.process_svg_pipeline()

    def process_raster_pipeline(self):
        """
        Pipeline Raster (Stencil):
        1. Subamostragem proporcional (~3 px/mm) na área útil da mesa;
        2. Suavização não-linear via filtro de mediana (efeito Cutout);
        3. Binarização por limiar global (0..255);
        4. Extração de contornos sub-pixel via Marching Squares e encadeamento;
        5. Simplificação RDP, ortogonalização opcional e hachura boustrophedon;
        6. Otimização de percurso por vizinho mais próximo.
        """
        if self.img_original is None:
            return

        bed_w = max(10.0, self.parse_float(self.bed_w_var.get(), 60.0))
        bed_h = max(10.0, self.parse_float(self.bed_h_var.get(), 60.0))
        margin = max(0.0, min(bed_w * 0.4, self.parse_float(self.margin_var.get(), 5.0)))

        usable_w = max(5.0, bed_w - 2.0 * margin)
        usable_h = max(5.0, bed_h - 2.0 * margin)

        # Redimensionamento proporcional à resolução de trabalho (~0,33 mm/px)
        px_per_mm = 3.0
        max_gw = max(24, int(usable_w * px_per_mm))
        max_gh = max(24, int(usable_h * px_per_mm))

        img = self.img_original.copy()
        img.thumbnail((max_gw, max_gh), Image.Resampling.LANCZOS)
        gw, gh = img.size

        # Suavização por passes de filtro de mediana (preserva bordas)
        cutout_passes = int(self.cutout_var.get())
        for _ in range(cutout_passes):
            img = img.filter(ImageFilter.MedianFilter(size=3))

        if self.invert_var.get():
            img = ImageOps.invert(img)

        # Binarização: 1 = região de traço/preenchimento, 0 = fundo
        thresh = int(self.thresh_var.get())
        raw_pixels = list(img.getdata())
        grid = [
            [1 if raw_pixels[y * gw + x] < thresh else 0 for x in range(gw)]
            for y in range(gh)
        ]
        self._last_bw_grid = (gw, gh, grid)

        # Extração e encadeamento topológico de isolinhas
        segments = self.marching_squares(grid, gw, gh)
        chains = self.chain_segments(segments)

        # Transformação afim para milímetros (inversão do eixo Y para origem inferior esquerda)
        scale_mm = min(usable_w / max(1, gw), usable_h / max(1, gh))
        draw_w = gw * scale_mm
        draw_h = gh * scale_mm
        off_x = margin + (usable_w - draw_w) / 2.0
        off_y = margin + (usable_h - draw_h) / 2.0

        rdp_eps = float(self.rdp_var.get())
        min_len = float(self.min_len_var.get())
        ortho_mode = self.ortho_var.get()

        final_polys = []
        for chain in chains:
            pts_mm = [
                (off_x + px * scale_mm, off_y + (gh - py) * scale_mm)
                for (px, py) in chain
            ]
            if rdp_eps > 0.05 and len(pts_mm) > 2:
                pts_mm = self.rdp_simplify(pts_mm, rdp_eps)

            if ortho_mode and len(pts_mm) >= 2:
                pts_mm = self.orthogonalize(pts_mm)

            if self.polyline_length(pts_mm) >= min_len and len(pts_mm) >= 2:
                final_polys.append(pts_mm)

        # Geração opcional de preenchimento interno por varredura alternada
        if self.fill_var.get():
            step_mm = max(0.5, float(self.fill_step_var.get()))
            hatch_polys = self.generate_hatch(grid, gw, gh, scale_mm, off_x, off_y, step_mm)
            final_polys.extend(hatch_polys)

        self.polylines_mm = self.sort_nearest_neighbor(final_polys)

        total_pts = sum(len(p) for p in self.polylines_mm)
        total_dist = sum(self.polyline_length(p) for p in self.polylines_mm)
        self.lbl_stats.configure(fg=FG_BRIGHT)
        self.stats_var.set(
            f"RASTER | TRAÇOS: {len(self.polylines_mm)} | VÉRTICES: {total_pts} | PERCURSO: {total_dist:.1f} mm"
        )
        self.redraw_canvas()

    def process_svg_pipeline(self):
        """
        Pipeline Vetorial (SVG):
        1. Lê subcaminhos contínuos via svgpathtools;
        2. Discretiza segmentos retos e curvas paramétricas conforme resolução;
        3. Preserva escala física real (96 DPI -> mm) ou ajusta proporcionalmente à mesa;
        4. Aplica simplificação RDP, ortogonalização opcional e ordenação de percurso;
        5. Valida se as dimensões físicas cabem dentro da área útil configurada.
        """
        if not self.svg_path or not HAS_SVGPATHTOOLS:
            return

        bed_w = max(10.0, self.parse_float(self.bed_w_var.get(), 60.0))
        bed_h = max(10.0, self.parse_float(self.bed_h_var.get(), 60.0))
        margin = max(0.0, min(bed_w * 0.4, self.parse_float(self.margin_var.get(), 5.0)))

        usable_w = max(5.0, bed_w - 2.0 * margin)
        usable_h = max(5.0, bed_h - 2.0 * margin)

        try:
            paths, _ = svg2paths(self.svg_path)
        except Exception as e:
            messagebox.showerror("Erro ao ler SVG", str(e))
            return

        fator = PX_TO_MM_96DPI if self.svg_px_to_mm_var.get() else 1.0
        resolucao = max(4, int(self.svg_curve_res_var.get()))

        # Determina limites globais do desenho SVG para normalizar origem (0,0)
        min_x, max_y = float("inf"), float("-inf")
        for path in paths:
            try:
                xmin, _, _, ymax = path.bbox()
                if xmin < min_x:
                    min_x = xmin
                if ymax > max_y:
                    max_y = ymax
            except Exception:
                pass
        if min_x == float("inf"):
            min_x, max_y = 0.0, 0.0

        raw_polys = []
        w_max, h_max = 0.0, 0.0

        for path in paths:
            for subpath in path.continuous_subpaths():
                if not subpath:
                    continue

                pts = []
                ini = subpath[0].point(0)
                cx = (ini.real - min_x) * fator
                cy = (max_y - ini.imag) * fator
                pts.append((cx, cy))
                w_max = max(w_max, cx)
                h_max = max(h_max, cy)

                for segment in subpath:
                    if type(segment).__name__ == "Line":
                        pt = segment.point(1.0)
                        px = (pt.real - min_x) * fator
                        py = (max_y - pt.imag) * fator
                        pts.append((px, py))
                        w_max = max(w_max, px)
                        h_max = max(h_max, py)
                    else:
                        for i in range(1, resolucao + 1):
                            pt = segment.point(i / resolucao)
                            px = (pt.real - min_x) * fator
                            py = (max_y - pt.imag) * fator
                            pts.append((px, py))
                            w_max = max(w_max, px)
                            h_max = max(h_max, py)

                if len(pts) >= 2:
                    raw_polys.append(pts)

        # Aplica escala (1:1 física ou ajuste proporcional à área útil)
        if self.svg_fit_bed_var.get() and w_max > 0 and h_max > 0:
            scale = min(usable_w / w_max, usable_h / h_max)
            final_w = w_max * scale
            final_h = h_max * scale
        else:
            scale = 1.0
            final_w = w_max
            final_h = h_max

        # Calcula deslocamento (centralizado na mesa ou ancorado na origem/margem)
        if self.svg_center_var.get():
            off_x = (bed_w - final_w) / 2.0
            off_y = (bed_h - final_h) / 2.0
        else:
            off_x = margin if self.svg_fit_bed_var.get() else 0.0
            off_y = margin if self.svg_fit_bed_var.get() else 0.0

        rdp_eps = float(self.rdp_var.get())
        ortho_mode = self.ortho_var.get()

        final_polys = []
        for poly in raw_polys:
            pts_mm = [(off_x + x * scale, off_y + y * scale) for (x, y) in poly]
            if rdp_eps > 0.05 and len(pts_mm) > 2:
                pts_mm = self.rdp_simplify(pts_mm, rdp_eps)
            if ortho_mode and len(pts_mm) >= 2:
                pts_mm = self.orthogonalize(pts_mm)
            if len(pts_mm) >= 2:
                final_polys.append(pts_mm)

        if self.svg_optimize_var.get():
            final_polys = self.sort_nearest_neighbor(final_polys)

        self.polylines_mm = final_polys

        # Verificação dimensional em relação aos limites físicos da mesa
        ultrapassa = (final_w > bed_w + 0.05) or (final_h > bed_h + 0.05)
        status_dim = f"DIMENSÃO FÍSICA SVG:\n{final_w:.1f} x {final_h:.1f} mm"
        if ultrapassa:
            status_dim += "\n[!] EXCEDE ÁREA DA MESA"
            self.lbl_svg_dims.configure(text=status_dim, fg=COLOR_WARN)
            self.lbl_stats.configure(fg=COLOR_WARN)
        else:
            status_dim += "\n[OK] DENTRO DA MESA"
            self.lbl_svg_dims.configure(text=status_dim, fg=COLOR_OK)
            self.lbl_stats.configure(fg=FG_BRIGHT)

        total_pts = sum(len(p) for p in self.polylines_mm)
        total_dist = sum(self.polyline_length(p) for p in self.polylines_mm)
        self.stats_var.set(
            f"SVG ({final_w:.1f}x{final_h:.1f}mm) | TRAÇOS: {len(self.polylines_mm)} | VÉRTICES: {total_pts} | PERCURSO: {total_dist:.1f} mm"
        )
        self.redraw_canvas()

    # ==========================================================================
    # ALGORITMOS GEOMÉTRICOS E TOPOLÓGICOS
    # ==========================================================================
    def marching_squares(self, grid, gw, gh):
        """Extrai segmentos de contorno sub-pixel a partir de uma matriz binária 2D."""
        w = gw + 2
        h = gh + 2
        padded = [[0] * w for _ in range(h)]
        for y in range(gh):
            for x in range(gw):
                padded[y + 1][x + 1] = grid[y][x]

        # Tabela de lookup das 16 configurações de célula 2x2 (arestas: N=0, L=1, S=2, O=3)
        EDGE_TABLE = {
            1: [(3, 2)],
            2: [(2, 1)],
            3: [(3, 1)],
            4: [(0, 1)],
            5: [(0, 3), (2, 1)],
            6: [(0, 2)],
            7: [(0, 3)],
            8: [(0, 3)],
            9: [(0, 2)],
            10: [(0, 1), (2, 3)],
            11: [(0, 1)],
            12: [(3, 1)],
            13: [(2, 1)],
            14: [(3, 2)],
        }

        segments = []
        for y in range(h - 1):
            row0 = padded[y]
            row1 = padded[y + 1]
            for x in range(w - 1):
                code = (
                    (row0[x] << 3)
                    | (row0[x + 1] << 2)
                    | (row1[x + 1] << 1)
                    | row1[x]
                )
                edges = EDGE_TABLE.get(code)
                if not edges:
                    continue

                gx = x - 0.5
                gy = y - 0.5
                mid = (
                    (gx + 0.5, gy),
                    (gx + 1.0, gy + 0.5),
                    (gx + 0.5, gy + 1.0),
                    (gx, gy + 0.5),
                )
                for e1, e2 in edges:
                    segments.append((mid[e1], mid[e2]))
        return segments

    def chain_segments(self, segments):
        """Conecta segmentos elementares adjacentes em polilinhas contínuas."""
        if not segments:
            return []

        def key_pt(pt):
            return (round(pt[0], 2), round(pt[1], 2))

        adj = {}
        for idx, (p1, p2) in enumerate(segments):
            k1, k2 = key_pt(p1), key_pt(p2)
            adj.setdefault(k1, []).append((idx, p1, p2))
            adj.setdefault(k2, []).append((idx, p2, p1))

        used = [False] * len(segments)
        chains = []

        for idx, (p1, p2) in enumerate(segments):
            if used[idx]:
                continue
            used[idx] = True
            chain = [p1, p2]

            # Encadeamento no sentido direto
            while True:
                curr_k = key_pt(chain[-1])
                nxt = None
                for s_idx, a, b in adj.get(curr_k, []):
                    if not used[s_idx]:
                        used[s_idx] = True
                        nxt = b
                        break
                if nxt is None:
                    break
                chain.append(nxt)

            # Encadeamento no sentido reverso
            while True:
                curr_k = key_pt(chain[0])
                prv = None
                for s_idx, a, b in adj.get(curr_k, []):
                    if not used[s_idx]:
                        used[s_idx] = True
                        prv = b
                        break
                if prv is None:
                    break
                chain.insert(0, prv)

            chains.append(chain)
        return chains

    def rdp_simplify(self, pts, eps):
        """Aplica o algoritmo Ramer-Douglas-Peucker para redução de vértices redundantes."""
        if len(pts) < 3:
            return pts

        is_closed = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.05
        if is_closed and len(pts) > 4:
            max_d = -1.0
            split_i = 1
            for i in range(1, len(pts) - 1):
                d = math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1])
                if d > max_d:
                    max_d = d
                    split_i = i
            part1 = self.rdp_open(pts[: split_i + 1], eps)
            part2 = self.rdp_open(pts[split_i:], eps)
            return part1[:-1] + part2

        return self.rdp_open(pts, eps)

    def rdp_open(self, pts, eps):
        """Sub-rotina recursiva do algoritmo Ramer-Douglas-Peucker para polilinhas abertas."""
        if len(pts) < 3:
            return pts

        ax, ay = pts[0]
        bx, by = pts[-1]
        abx, aby = bx - ax, by - ay
        ab_len = math.hypot(abx, aby)

        max_dist = -1.0
        index = 0
        for i in range(1, len(pts) - 1):
            px, py = pts[i]
            if ab_len < 1e-6:
                dist = math.hypot(px - ax, py - ay)
            else:
                dist = abs(abx * (ay - py) - (ax - px) * aby) / ab_len
            if dist > max_dist:
                max_dist = dist
                index = i

        if max_dist > eps:
            left = self.rdp_open(pts[: index + 1], eps)
            right = self.rdp_open(pts[index:], eps)
            return left[:-1] + right
        return [pts[0], pts[-1]]

    def orthogonalize(self, pts):
        """
        Decompõe deslocamentos diagonais em segmentos estritamente ortogonais (90°),
        adequados ao acionamento independente dos eixos X e Y em malha fechada.
        """
        out = [pts[0]]
        flip = False
        for i in range(1, len(pts)):
            x0, y0 = out[-1]
            x1, y1 = pts[i]
            if abs(x1 - x0) > 0.1 and abs(y1 - y0) > 0.1:
                if flip:
                    out.append((x0, y1))
                else:
                    out.append((x1, y0))
                flip = not flip
            out.append((x1, y1))
        return out

    def generate_hatch(self, grid, gw, gh, scale_mm, off_x, off_y, step_mm):
        """Gera linhas de preenchimento interno por varredura alternada (boustrophedon)."""
        hatches = []
        step_px = max(1, int(round(step_mm / max(0.05, scale_mm))))
        left_to_right = True

        for y in range(0, gh, step_px):
            row = grid[y]
            runs = []
            in_run = False
            start_x = 0
            for x in range(gw):
                if row[x] == 1 and not in_run:
                    in_run = True
                    start_x = x
                elif row[x] == 0 and in_run:
                    in_run = False
                    if x - start_x >= 2:
                        runs.append((start_x, x - 1))
            if in_run and gw - start_x >= 2:
                runs.append((start_x, gw - 1))

            if not left_to_right:
                runs.reverse()

            ym = off_y + (gh - (y + 0.5)) * scale_mm
            for x0, x1 in runs:
                xa = off_x + (x0 + 0.5) * scale_mm
                xb = off_x + (x1 + 0.5) * scale_mm
                if left_to_right:
                    hatches.append([(xa, ym), (xb, ym)])
                else:
                    hatches.append([(xb, ym), (xa, ym)])

            left_to_right = not left_to_right
        return hatches

    def polyline_length(self, pts):
        """Calcula o comprimento euclidiano acumulado (mm) de uma polilinha."""
        total = 0.0
        for i in range(1, len(pts)):
            total += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        return total

    def sort_nearest_neighbor(self, polys):
        """
        Ordena as polilinhas pela heurística gulosa do vizinho mais próximo (com
        inversão de sentido permitida), minimizando deslocamentos aéreos (ZU).
        """
        if not polys:
            return []
        remaining = list(polys)
        ordered = []
        cur_x, cur_y = 0.0, 0.0

        while remaining:
            best_idx = 0
            best_rev = False
            best_dist = float("inf")

            for i, poly in enumerate(remaining):
                d_start = math.hypot(poly[0][0] - cur_x, poly[0][1] - cur_y)
                if d_start < best_dist:
                    best_dist = d_start
                    best_idx = i
                    best_rev = False

                d_end = math.hypot(poly[-1][0] - cur_x, poly[-1][1] - cur_y)
                if d_end < best_dist:
                    best_dist = d_end
                    best_idx = i
                    best_rev = True

            chosen = remaining.pop(best_idx)
            if best_rev:
                chosen = list(reversed(chosen))
            ordered.append(chosen)
            cur_x, cur_y = chosen[-1]

        return ordered

    # ==========================================================================
    # RENDERIZAÇÃO DE PRÉ-VISUALIZAÇÃO E EXPORTAÇÃO G-CODE
    # ==========================================================================
    def redraw_canvas(self):
        """Renderiza a área útil da mesa, margens, viagens rápidas (G0) e traços (G1)."""
        c = self.canvas
        c.delete("all")
        w = max(140, c.winfo_width())
        h = max(140, c.winfo_height())

        bed_w = max(10.0, self.parse_float(self.bed_w_var.get(), 60.0))
        bed_h = max(10.0, self.parse_float(self.bed_h_var.get(), 60.0))
        margin = max(0.0, self.parse_float(self.margin_var.get(), 5.0))

        # Expande automaticamente o enquadramento visual se um SVG 1:1 exceder a mesa
        view_w, view_h = bed_w, bed_h
        if self.polylines_mm:
            max_px = max(pt[0] for poly in self.polylines_mm for pt in poly)
            max_py = max(pt[1] for poly in self.polylines_mm for pt in poly)
            view_w = max(bed_w, max_px)
            view_h = max(bed_h, max_py)

        pad = 18
        scale = min((w - 2 * pad) / view_w, (h - 2 * pad) / view_h)
        ox = (w - view_w * scale) / 2.0
        oy = (h - view_h * scale) / 2.0

        def to_px(xm, ym):
            return ox + xm * scale, oy + (view_h - ym) * scale

        # Camada de referência raster binarizada (exclusiva do modo RASTER)
        if self.mode == "RASTER" and self.show_bg_var.get() and hasattr(self, "_last_bw_grid"):
            gw, gh, grid = self._last_bw_grid
            usable_w = max(5.0, bed_w - 2.0 * margin)
            usable_h = max(5.0, bed_h - 2.0 * margin)
            s_mm = min(usable_w / max(1, gw), usable_h / max(1, gh))
            gx0 = margin + (usable_w - gw * s_mm) / 2.0
            gy0 = margin + (usable_h - gh * s_mm) / 2.0
            step = max(1, gw // 90)
            for y in range(0, gh, step):
                for x in range(0, gw, step):
                    if grid[y][x] == 1:
                        px0, py0 = to_px(gx0 + x * s_mm, gy0 + (gh - y) * s_mm)
                        px1, py1 = to_px(gx0 + (x + step) * s_mm, gy0 + (gh - y - step) * s_mm)
                        c.create_rectangle(px0, py0, px1, py1, fill="#241608", outline="")

        # Limites físicos da mesa e área interna de margem
        x0, y0 = to_px(0, bed_h)
        x1, y1 = to_px(bed_w, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=BORDER_AMBER, width=1)

        mx0, my0 = to_px(margin, bed_h - margin)
        mx1, my1 = to_px(bed_w - margin, margin)
        c.create_rectangle(mx0, my0, mx1, my1, outline="#3B2610", dash=(3, 3), width=1)

        if not self.polylines_mm:
            msg = (
                "Abra uma imagem para gerar\no stencil vetorial"
                if self.mode == "RASTER"
                else "Abra um arquivo .SVG para\ngerar o G-Code vetorial"
            )
            c.create_text(
                w / 2,
                h / 2,
                text=msg,
                fill=FG_DIM,
                font=("Courier New", 9),
                justify="center",
            )
            return

        # Renderiza deslocamentos rápidos (tracejado) e trajetórias de desenho (sólido)
        prev_x, prev_y = 0.0, 0.0
        for poly in self.polylines_mm:
            p_start = to_px(poly[0][0], poly[0][1])
            p_prev = to_px(prev_x, prev_y)
            c.create_line(
                p_prev[0], p_prev[1], p_start[0], p_start[1],
                fill="#3B2610", dash=(2, 3), width=1
            )

            coords = []
            for xm, ym in poly:
                px, py = to_px(xm, ym)
                coords.extend([px, py])
            if len(coords) >= 4:
                c.create_line(coords, fill=FG_BRIGHT, width=2)

            prev_x, prev_y = poly[-1]

    def export_gcode(self):
        """Exporta as polilinhas processadas no dialecto G-Code da Mini Plotter."""
        if not self.polylines_mm:
            messagebox.showinfo("Nada para salvar", "Carregue e processe um arquivo primeiro.")
            return

        if self.mode == "SVG" and self.svg_path:
            base = os.path.splitext(os.path.basename(self.svg_path))[0]
            default_name = f"{base}_svg.gcode"
            passes = max(1, int(self.svg_passes_var.get()))
            header = "; --- MACAMANDI CAM / VETOR SVG ---"
        elif self.img_path:
            base = os.path.splitext(os.path.basename(self.img_path))[0]
            default_name = f"{base}_stencil.gcode"
            passes = 1
            header = "; --- MACAMANDI CAM / STENCIL POSTERIZADO ---"
        else:
            default_name = "saida.gcode"
            passes = 1
            header = "; --- MACAMANDI CAM ---"

        path = filedialog.asksaveasfilename(
            title="Salvar G-Code",
            initialfile=default_name,
            defaultextension=".gcode",
            filetypes=[("G-Code", "*.gcode"), ("Todos os arquivos", "*.*")],
        )
        if not path:
            return

        lines = [
            header,
            "G21 ; Sistema de coordenadas em milimetros",
            "G90 ; Posicionamento absoluto",
            "ZU ; Eleva a caneta antes do deslocamento inicial",
        ]

        for p in range(passes):
            if passes > 1:
                lines.append(f"; --- PASSE {p + 1}/{passes} ---")
            for poly in self.polylines_mm:
                if len(poly) < 2:
                    continue
                x0, y0 = poly[0]
                lines.append(f"G0 X{x0:.2f} Y{y0:.2f}")
                lines.append("ZD")
                for xm, ym in poly[1:]:
                    lines.append(f"G1 X{xm:.2f} Y{ym:.2f}")
                lines.append("ZU")

        lines.append("G0 X0.0 Y0.0 ; Retorna a caneta para a origem")

        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            messagebox.showinfo(
                "Sucesso",
                f"G-Code salvo com {len(self.polylines_mm)} traços ({passes} passe(s))!",
            )
        except Exception as e:
            messagebox.showerror("Erro ao salvar", str(e))


if __name__ == "__main__":
    app = StencilPosterMaker()
    app.mainloop()
