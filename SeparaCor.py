#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo CAM de Segmentação Cromática e Geração Multi-Camada para Mini Plotter CNC
Plataforma Host: Desktop / Sistemas Embarcados (Python 3 + Tkinter + Pillow)

Arquitetura e Pipeline de Processamento:
1. Pré-processamento e Filtragem: Reamostragem proporcional e aplicação opcional
   de filtro de moda (ModeFilter) para consolidação de regiões cromáticas planas.
2. Quantização K-Means Determinística: Agrupamento no espaço RGB com inicialização
   baseada em distância máxima (farthest-first) e ordenação decrescente por
   luminância perceptual (Rec. 601), permitindo sobreposição de camadas do tom
   mais claro ao mais escuro.
3. Extração de Contornos Topológicos: Varredura de fronteiras de cada máscara
   binária com eliminação de vértices colineares (modo ortogonal a 90°) ou
   simplificação geométrica via Ramer-Douglas-Peucker (RDP).
4. Hachura Modulada por Luminância: Preenchimento interno em padrão boustrophedon
   com opção de ajuste dinâmico do espaçamento conforme a densidade tonal para
   simulação de meios-tons com caneta única.
5. Exportação G-Code Multi-Arquivo: Gera arquivos individuais por camada
   (<num_camada>_<COR>_<arquivo_origem>.gcode) com movimentos de referência nos
   limites da mesa para preservação de escala e alinhamento entre trocas de caneta.
"""

import os
import math
import random
import unicodedata
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageFilter

# ==============================================================================
# PALETA DE CORES DA INTERFACE (TEMA TERMINAL ÂMBAR DE ALTO CONTRASTE)
# ==============================================================================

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

# Tabela de referência RGB para rotulagem automática das camadas detectadas
PALETA_NOMES = [
    ("PRETO", (20, 20, 20)),
    ("BRANCO", (245, 245, 245)),
    ("CINZA", (130, 130, 130)),
    ("VERMELHO", (215, 35, 35)),
    ("LARANJA", (235, 120, 20)),
    ("AMARELO", (240, 215, 25)),
    ("VERDE", (35, 165, 65)),
    ("CIANO", (25, 185, 210)),
    ("AZUL", (30, 75, 210)),
    ("ROXO", (135, 45, 185)),
    ("ROSA", (230, 95, 165)),
    ("MARROM", (120, 70, 35)),
]


# ==============================================================================
# FUNÇÕES AUXILIARES DE NOMENCLATURA E COLORIMETRIA
# ==============================================================================

def limpar_nome_arquivo(texto):
    """Normaliza strings removendo acentos e caracteres inválidos para nomes de arquivo."""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpo = "".join(c if (c.isalnum() or c in "-_") else "_" for c in sem_acento)
    while "__" in limpo:
        limpo = limpo.replace("__", "_")
    return limpo.strip("_") or "camada"


def luminancia(rgb):
    """Calcula a luminância relativa (0..255) segundo os coeficientes Rec. 601."""
    r, g, b = rgb
    return 0.299 * r + 0.587 * g + 0.114 * b


def nome_cor_aproximada(rgb):
    """Associa um centroide RGB ao nome de cor mais próximo pela distância euclidiana."""
    r, g, b = rgb
    melhor_nome = "COR"
    menor_dist = float("inf")
    for nome, (pr, pg, pb) in PALETA_NOMES:
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < menor_dist:
            menor_dist = d
            melhor_nome = nome
    return melhor_nome


def rgb_para_hex(rgb):
    """Converte uma tupla inteira (R, G, B) para representação hexadecimal '#RRGGBB'."""
    return "#{:02x}{:02x}{:02x}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


# ==============================================================================
# GEOMETRIA COMPUTACIONAL: EXTRAÇÃO DE CONTORNOS, RDP E HACHURA
# ==============================================================================

def distancia_ponto_segmento(p, a, b):
    """Calcula a menor distância euclidiana entre o ponto 'p' e o segmento de reta 'ab'."""
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def simplificar_rdp(pontos, epsilon):
    """Reduz a contagem de vértices de uma polilinha via algoritmo Ramer-Douglas-Peucker."""
    if len(pontos) < 3 or epsilon <= 0:
        return pontos
    max_dist = 0.0
    index = 0
    end = len(pontos) - 1
    for i in range(1, end):
        d = distancia_ponto_segmento(pontos[i], pontos[0], pontos[end])
        if d > max_dist:
            index = i
            max_dist = d
    if max_dist > epsilon:
        esq = simplificar_rdp(pontos[: index + 1], epsilon)
        dir_ = simplificar_rdp(pontos[index:], epsilon)
        return esq[:-1] + dir_
    return [pontos[0], pontos[end]]


def extrair_contornos_mascara(mascara_bin, modo_90=True, epsilon_px=1.4):
    """
    Extrai polilinhas fechadas das fronteiras de uma máscara binária 2D.
    1. Mapeia arestas orientadas entre pixels ativos e o fundo.
    2. Encadeia arestas consecutivas em ciclos fechados.
    3. Funde segmentos colineares e aplica simplificação RDP caso 'modo_90' seja falso.
    """
    h = len(mascara_bin)
    w = len(mascara_bin[0]) if h > 0 else 0
    arestas = {}

    def add_aresta(p1, p2):
        arestas.setdefault(p1, []).append(p2)

    for y in range(h):
        row = mascara_bin[y]
        for x in range(w):
            if not row[x]:
                continue
            if y == 0 or not mascara_bin[y - 1][x]:
                add_aresta((x, y), (x + 1, y))
            if x == w - 1 or not row[x + 1]:
                add_aresta((x + 1, y), (x + 1, y + 1))
            if y == h - 1 or not mascara_bin[y + 1][x]:
                add_aresta((x + 1, y + 1), (x, y + 1))
            if x == 0 or not row[x - 1]:
                add_aresta((x, y + 1), (x, y))

    caminhos = []
    while arestas:
        inicio = next(iter(arestas))
        atual = inicio
        caminho = [atual]
        while atual in arestas and arestas[atual]:
            prox = arestas[atual].pop(0)
            if not arestas[atual]:
                del arestas[atual]
            caminho.append(prox)
            atual = prox
            if atual == inicio:
                break

        if len(caminho) < 4:
            continue

        # Remove vértices intermediários colineares (horizontal ou vertical)
        limpo = [caminho[0]]
        for i in range(1, len(caminho) - 1):
            x0, y0 = limpo[-1]
            x1, y1 = caminho[i]
            x2, y2 = caminho[i + 1]
            if (x0 == x1 == x2) or (y0 == y1 == y2):
                continue
            limpo.append((x1, y1))
        limpo.append(caminho[-1])

        if not modo_90:
            limpo = simplificar_rdp(limpo, epsilon_px)

        if len(limpo) >= 3:
            caminhos.append(limpo)

    return caminhos


def gerar_hachura_mascara(mascara_bin, passo_px):
    """Gera linhas horizontais de preenchimento em padrão boustrophedon (ida e volta)."""
    h = len(mascara_bin)
    w = len(mascara_bin[0]) if h > 0 else 0
    passo = max(1, int(round(passo_px)))
    linhas = []

    direcao = 1
    for y in range(0, h, passo):
        row = mascara_bin[y]
        segmentos = []
        x = 0
        while x < w:
            if row[x]:
                x_ini = x
                while x < w and row[x]:
                    x += 1
                if x - x_ini >= 1:
                    segmentos.append([(x_ini, y + 0.5), (x, y + 0.5)])
            x += 1

        if direcao < 0:
            segmentos.reverse()
            for seg in segmentos:
                seg.reverse()
        linhas.extend(segmentos)
        direcao *= -1

    return linhas


# ==============================================================================
# QUANTIZAÇÃO CROMÁTICA POR K-MEANS (ORDENADA DO MAIS CLARO AO MAIS ESCURO)
# ==============================================================================

def quantizar_cores_kmeans(img_rgb, k_cores, iteracoes=10):
    """
    Agrupa os pixels da imagem em 'k_cores' clusters RGB usando K-Means.
    Retorna a lista de centroides ordenados da maior para a menor luminância
    e a matriz de índices de camada correspondente a cada pixel.
    """
    w, h = img_rgb.size
    pixels = list(img_rgb.getdata())

    passo_amostra = max(1, len(pixels) // 4000)
    amostras = pixels[::passo_amostra]

    # Inicialização determinística por dispersão máxima (farthest-first)
    rng = random.Random(42)
    if len(amostras) <= k_cores:
        centroides = list(amostras)
    else:
        centroides = [rng.choice(amostras)]
        while len(centroides) < k_cores:
            candidatos = rng.sample(amostras, min(40, len(amostras)))
            melhor_c = max(
                candidatos,
                key=lambda p: min(
                    (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2
                    for c in centroides
                ),
            )
            centroides.append(melhor_c)

    # Refinamento iterativo dos centroides
    for _ in range(iteracoes):
        somas = [[0.0, 0.0, 0.0, 0] for _ in range(len(centroides))]
        for r, g, b in amostras:
            melhor_i = 0
            menor_d = float("inf")
            for idx, (cr, cg, cb) in enumerate(centroides):
                d = (r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2
                if d < menor_d:
                    menor_d = d
                    melhor_i = idx
            somas[melhor_i][0] += r
            somas[melhor_i][1] += g
            somas[melhor_i][2] += b
            somas[melhor_i][3] += 1

        novos = []
        for idx, (sr, sg, sb, qtd) in enumerate(somas):
            if qtd > 0:
                novos.append((sr / qtd, sg / qtd, sb / qtd))
            else:
                novos.append(centroides[idx])
        centroides = novos

    # Ordena camadas do tom mais claro para o mais escuro para evitar borrões na plotagem
    ordem = sorted(range(len(centroides)), key=lambda i: luminancia(centroides[i]), reverse=True)
    centroides_ord = [tuple(int(round(v)) for v in centroides[i]) for i in ordem]

    # Classificação de todos os pixels da imagem com cache de cores únicas
    mapa_matriz = [[0] * w for _ in range(h)]
    cache = {}
    for y in range(h):
        offset = y * w
        row_out = mapa_matriz[y]
        for x in range(w):
            px = pixels[offset + x]
            idx = cache.get(px)
            if idx is None:
                r, g, b = px
                melhor_i = 0
                menor_d = float("inf")
                for ci, (cr, cg, cb) in enumerate(centroides_ord):
                    d = (r - cr) ** 2 + (g - cg) ** 2 + (b - cb) ** 2
                    if d < menor_d:
                        menor_d = d
                        melhor_i = ci
                idx = melhor_i
                cache[px] = idx
            row_out[x] = idx

    return centroides_ord, mapa_matriz


# ==============================================================================
# INTERFACE GRÁFICA DO SEPARADOR CROMÁTICO
# ==============================================================================

class SeparaCorApp(tk.Tk):
    """Aplicação gráfica para separação de camadas cromáticas e exportação G-Code."""

    def __init__(self):
        super().__init__()
        self.title("MINI PLOTTER CAM // SEPARADOR DE CORES v1.0")
        self.geometry("660x520")
        self.minsize(600, 470)
        self.configure(bg=BG_MAIN)

        self.img_original = None
        self.nome_base_origem = "desenho"
        self.camadas_geradas = []
        self.vars_ativas = []
        self.vars_nomes = []

        self.build_ui()

    def make_btn(self, parent, text, cmd, width=None, highlight=False, fg_override=None):
        """Cria um botão estilizado consistente com o tema da suíte CAM."""
        bg = BG_ACTIVE if highlight else BG_INPUT
        fg = fg_override if fg_override else (FG_BRIGHT if highlight else FG_AMBER)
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
        """Monta os painéis de controle de quantização, lista de camadas e canvas."""
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # Barra superior de carregamento e exportação
        top = tk.Frame(self, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER)
        top.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 3))
        top.grid_columnconfigure(1, weight=1)

        self.make_btn(top, "ABRIR IMAGEM", self.abrir_imagem, width=13, highlight=True).grid(
            row=0, column=0, padx=(6, 4), pady=4
        )

        self.lbl_arquivo = tk.Label(
            top,
            text="Nenhuma imagem carregada",
            bg=BG_MAIN,
            fg=FG_BRIGHT,
            font=("Courier New", 8),
            anchor="w",
            padx=6,
            pady=3,
            relief="sunken",
            bd=1,
        )
        self.lbl_arquivo.grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        self.make_btn(
            top, "EXPORTAR G-CODES", self.exportar_arquivos, width=17, highlight=True, fg_override=COLOR_OK
        ).grid(row=0, column=2, padx=(4, 6), pady=4)

        # Área principal dividida entre parâmetros (esquerda) e preview (direita)
        body = tk.Frame(self, bg=BG_MAIN)
        body.grid(row=1, column=0, sticky="nsew", padx=6, pady=3)
        body.grid_columnconfigure(0, weight=0)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(0, weight=1)

        # Painel esquerdo: parâmetros de segmentação e gerenciamento de camadas
        ctrl = tk.LabelFrame(
            body,
            text=" SEPARAÇÃO & HACHURA ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        ctrl.grid(row=0, column=0, sticky="nsew", padx=(0, 3))

        self.var_num_cores = tk.IntVar(value=3)
        self._add_slider(ctrl, "Qtd. Camadas (Cores):", self.var_num_cores, 2, 6, 1)

        self.var_suavizar = tk.IntVar(value=1)
        self._add_slider(ctrl, "Bloco Cutout (0=PixelArt):", self.var_suavizar, 0, 4, 1)

        self.var_passo_mm = tk.DoubleVar(value=1.4)
        self._add_slider(ctrl, "Passo Hachura Base (mm):", self.var_passo_mm, 0.8, 3.0, 0.1)

        self.var_mesa_mm = tk.DoubleVar(value=60.0)
        self._add_slider(ctrl, "Área Mesa (mm):", self.var_mesa_mm, 40.0, 80.0, 1.0)

        self.var_ignorar_fundo = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl,
            text="IGNORAR FUNDO CLARO",
            variable=self.var_ignorar_fundo,
            command=self.processar,
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_AMBER,
            font=("Courier New", 8, "bold"),
        ).pack(anchor="w", padx=6, pady=(3, 1))

        self.var_modo_90 = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl,
            text="ORTOGONAL 90° (GEOMÉTRICO)",
            variable=self.var_modo_90,
            command=self.processar,
            bg=BG_PANEL,
            fg=FG_AMBER,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
        ).pack(anchor="w", padx=6, pady=1)

        self.var_contorno = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl,
            text="CONTORNO NAS CAMADAS",
            variable=self.var_contorno,
            command=self.processar,
            bg=BG_PANEL,
            fg=FG_AMBER,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_BRIGHT,
            font=("Courier New", 8),
        ).pack(anchor="w", padx=6, pady=1)

        self.var_hachura = tk.BooleanVar(value=True)
        tk.Checkbutton(
            ctrl,
            text="HACHURA INTERNA",
            variable=self.var_hachura,
            command=self.processar,
            bg=BG_PANEL,
            fg=FG_AMBER,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_BRIGHT,
            font=("Courier New", 8),
        ).pack(anchor="w", padx=6, pady=1)

        self.var_hachura_por_tom = tk.BooleanVar(value=False)
        tk.Checkbutton(
            ctrl,
            text="HACHURA POR TOM (1 CANETA)",
            variable=self.var_hachura_por_tom,
            command=self.processar,
            bg=BG_PANEL,
            fg=COLOR_OK,
            selectcolor=BG_INPUT,
            activebackground=BG_PANEL,
            activeforeground=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
        ).pack(anchor="w", padx=6, pady=(1, 4))

        # Lista interativa de camadas cromáticas detectadas
        tk.Label(
            ctrl,
            text="CAMADAS (CLARO -> ESCURO):",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
        ).pack(anchor="w", padx=6, pady=(2, 2))

        self.box_camadas = tk.Frame(ctrl, bg=BG_MAIN, bd=1, relief="sunken")
        self.box_camadas.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        # Painel direito: pré-visualização multicolorida na área útil da mesa
        prev_box = tk.LabelFrame(
            body,
            text=" PREVIEW DA MESA (60x60 MM) ",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            bd=1,
            relief="ridge",
        )
        prev_box.grid(row=0, column=1, sticky="nsew", padx=(3, 0))
        prev_box.grid_rowconfigure(0, weight=1)
        prev_box.grid_columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(
            prev_box,
            bg=BG_MAIN,
            highlightthickness=1,
            highlightbackground=BORDER_AMBER,
        )
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)
        self.canvas.bind("<Configure>", lambda _e: self.desenhar_preview())

        # Barra inferior de métricas
        self.status_var = tk.StringVar(value="AGUARDANDO IMAGEM...")
        tk.Label(
            self,
            textvariable=self.status_var,
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            font=("Courier New", 8, "bold"),
            anchor="w",
            padx=6,
            pady=3,
            relief="sunken",
            bd=1,
        ).grid(row=2, column=0, sticky="ew", padx=6, pady=(0, 6))

    def _add_slider(self, parent, label, var, de, ate, res):
        """Adiciona um controle deslizante vinculado ao reprocessamento imediato."""
        frm = tk.Frame(parent, bg=BG_PANEL)
        frm.pack(fill="x", padx=6, pady=1)
        tk.Label(frm, text=label, bg=BG_PANEL, fg=FG_AMBER, font=("Courier New", 8)).pack(anchor="w")
        tk.Scale(
            frm,
            variable=var,
            from_=de,
            to=ate,
            resolution=res,
            orient="horizontal",
            bg=BG_PANEL,
            fg=FG_BRIGHT,
            troughcolor=BG_INPUT,
            activebackground=FG_AMBER,
            highlightthickness=0,
            bd=0,
            sliderlength=14,
            font=("Courier New", 7),
            command=lambda _v: self.processar(),
        ).pack(fill="x")

    # ==========================================================================
    # PROCESSAMENTO DE IMAGEM E GERAÇÃO DE CAMADAS VETORIAIS
    # ==========================================================================

    def abrir_imagem(self):
        """Carrega imagem raster em RGB e dispara a quantização de camadas."""
        caminho = filedialog.askopenfilename(
            title="Abrir imagem para separar cores",
            filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.webp"), ("Todos", "*.*")],
        )
        if not caminho:
            return
        self.img_original = Image.open(caminho).convert("RGB")
        base = os.path.splitext(os.path.basename(caminho))[0]
        self.nome_base_origem = limpar_nome_arquivo(base)
        self.lbl_arquivo.configure(text=os.path.basename(caminho))
        self.processar()

    def processar(self):
        """Executa quantização K-Means, extração de contornos, hachuras e escala em mm."""
        if self.img_original is None:
            return

        res_trabalho = 96
        img = self.img_original.copy()
        img.thumbnail(
            (res_trabalho, res_trabalho),
            Image.Resampling.NEAREST if self.var_suavizar.get() == 0 else Image.Resampling.LANCZOS,
        )

        # Filtro de moda preserva bordas nítidas enquanto consolida pequenas ilhas de cor
        suav = self.var_suavizar.get()
        if suav > 0:
            img = img.filter(ImageFilter.ModeFilter(size=suav * 2 + 1))

        k = self.var_num_cores.get()
        centroides, mapa = quantizar_cores_kmeans(img, k_cores=k, iteracoes=10)
        w, h = img.size

        antigos_ativos = [v.get() for v in self.vars_ativas]
        antigos_nomes = [v.get() for v in self.vars_nomes]

        for child in self.box_camadas.winfo_children():
            child.destroy()

        self.camadas_geradas = []
        self.vars_ativas = []
        self.vars_nomes = []

        mesa_mm = self.var_mesa_mm.get()
        margem = 4.0
        area_util = mesa_mm - 2.0 * margem
        escala = area_util / max(w, h)
        off_x = margem + (area_util - w * escala) / 2.0
        off_y = margem + (area_util - h * escala) / 2.0

        for idx, rgb in enumerate(centroides):
            mascara = [[(mapa[y][x] == idx) for x in range(w)] for y in range(h)]
            if not any(any(row) for row in mascara):
                continue

            # Ignora automaticamente a camada mais clara caso represente fundo branco/papel
            ativo = True
            if idx == 0 and self.var_ignorar_fundo.get() and luminancia(rgb) > 195:
                ativo = False
            if idx < len(antigos_ativos) and len(antigos_ativos) == len(centroides):
                ativo = antigos_ativos[idx]

            nome_cor = nome_cor_aproximada(rgb)
            if idx < len(antigos_nomes) and len(antigos_nomes) == len(centroides):
                nome_cor = antigos_nomes[idx]

            v_ativo = tk.BooleanVar(value=ativo)
            v_nome = tk.StringVar(value=nome_cor)
            self.vars_ativas.append(v_ativo)
            self.vars_nomes.append(v_nome)

            row = tk.Frame(self.box_camadas, bg=BG_MAIN)
            row.pack(fill="x", padx=4, pady=2)

            tk.Label(row, bg=rgb_para_hex(rgb), width=3, relief="ridge", bd=1).pack(side="left", padx=(0, 4))

            tk.Checkbutton(
                row,
                variable=v_ativo,
                command=self.desenhar_preview,
                bg=BG_MAIN,
                fg=FG_BRIGHT,
                selectcolor=BG_INPUT,
                activebackground=BG_MAIN,
            ).pack(side="left")

            tk.Entry(
                row,
                textvariable=v_nome,
                width=12,
                bg=BG_INPUT,
                fg=FG_BRIGHT,
                insertbackground=FG_BRIGHT,
                font=("Courier New", 8, "bold"),
                relief="sunken",
                bd=1,
            ).pack(side="left", padx=3)

            # No modo de caneta única, modula a densidade da hachura pela luminância da camada
            passo_base = self.var_passo_mm.get()
            if self.var_hachura_por_tom.get():
                fator = 0.7 + (luminancia(rgb) / 255.0) * 1.3
                passo_mm = passo_base * fator
            else:
                passo_mm = passo_base

            passo_px = max(1.0, passo_mm / escala)
            caminhos_px = []
            if self.var_contorno.get():
                caminhos_px.extend(extrair_contornos_mascara(mascara, modo_90=self.var_modo_90.get()))
            if self.var_hachura.get():
                caminhos_px.extend(gerar_hachura_mascara(mascara, passo_px=passo_px))

            # Converte coordenadas de pixel para milímetros no sistema cartesiano da mesa (Y=0 na base)
            caminhos_mm = []
            for cam in caminhos_px:
                caminhos_mm.append([(off_x + px * escala, off_y + (h - py) * escala) for (px, py) in cam])

            self.camadas_geradas.append({
                "rgb": rgb,
                "hex": rgb_para_hex(rgb),
                "v_ativo": v_ativo,
                "v_nome": v_nome,
                "caminhos_mm": caminhos_mm,
                "mesa_mm": mesa_mm,
            })

        self.desenhar_preview()

    # ==========================================================================
    # VISUALIZAÇÃO E EXPORTAÇÃO DOS ARQUIVOS G-CODE
    # ==========================================================================

    def desenhar_preview(self):
        """Renderiza as camadas ativas sobre a grade milimetrada no canvas."""
        c = self.canvas
        c.delete("all")
        w = max(120, c.winfo_width())
        h = max(120, c.winfo_height())

        mesa_mm = self.var_mesa_mm.get()
        pad = 14
        esc = min((w - 2 * pad) / mesa_mm, (h - 2 * pad) / mesa_mm)
        ox = (w - mesa_mm * esc) / 2.0
        oy = (h - mesa_mm * esc) / 2.0

        def to_px(xm, ym):
            return ox + xm * esc, oy + (mesa_mm - ym) * esc

        x0, y0 = to_px(0, mesa_mm)
        x1, y1 = to_px(mesa_mm, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=BORDER_AMBER, width=1)

        for g in range(10, int(mesa_mm), 10):
            px, _ = to_px(g, 0)
            c.create_line(px, y0, px, y1, fill="#1E140A", dash=(2, 4))
            _, py = to_px(0, g)
            c.create_line(x0, py, x1, py, fill="#1E140A", dash=(2, 4))

        if not self.camadas_geradas:
            c.create_text(
                w / 2,
                h / 2,
                text="Abra uma imagem para\nseparar as camadas",
                fill=FG_DIM,
                font=("Courier New", 8),
                justify="center",
            )
            return

        modo_1_caneta = self.var_hachura_por_tom.get()
        ativas = 0
        total_seg = 0

        for cam in self.camadas_geradas:
            if not cam["v_ativo"].get():
                continue
            ativas += 1
            cor_desenho = FG_AMBER if modo_1_caneta else cam["hex"]
            for seg in cam["caminhos_mm"]:
                if len(seg) < 2:
                    continue
                pts = []
                for xm, ym in seg:
                    px, py = to_px(xm, ym)
                    pts.extend([px, py])
                c.create_line(*pts, fill=cor_desenho, width=2)
                total_seg += 1

        self.status_var.set(
            f"CAMADAS ATIVAS: {ativas} | SEGMENTOS: {total_seg} | MESA: {mesa_mm:.0f}x{mesa_mm:.0f} MM"
        )

    def exportar_arquivos(self):
        """Grava um arquivo .gcode separado para cada camada ativa (ou consolidado em 1 caneta)."""
        if not self.camadas_geradas:
            messagebox.showwarning("Aviso", "Abra e processe uma imagem primeiro.")
            return

        ativas = [c for c in self.camadas_geradas if c["v_ativo"].get() and c["caminhos_mm"]]
        if not ativas:
            messagebox.showwarning("Aviso", "Nenhuma camada ativa para exportar.")
            return

        pasta_destino = filedialog.askdirectory(title="Escolha a pasta para salvar os G-codes das camadas")
        if not pasta_destino:
            return

        mesa_mm = self.var_mesa_mm.get()
        arquivos_salvos = []

        if self.var_hachura_por_tom.get():
            nome_arq = f"01_CANETA_UNICA_{self.nome_base_origem}.gcode"
            caminho_full = os.path.join(pasta_destino, nome_arq)
            linhas = self._gerar_cabecalho_gcode(mesa_mm, "CANETA_UNICA")
            for idx, cam in enumerate(ativas, start=1):
                cor = limpar_nome_arquivo(cam["v_nome"].get().upper())
                linhas.append(f"; --- Camada {idx}: {cor} ---")
                linhas.extend(self._converter_caminhos_gcode(cam["caminhos_mm"]))
            linhas.extend(["ZU", "G0 X0.0 Y0.0"])
            with open(caminho_full, "w", encoding="utf-8") as f:
                f.write("\n".join(linhas))
            arquivos_salvos.append(nome_arq)
        else:
            for idx, cam in enumerate(ativas, start=1):
                cor = limpar_nome_arquivo(cam["v_nome"].get().upper())
                nome_arq = f"{idx:02d}_{cor}_{self.nome_base_origem}.gcode"
                caminho_full = os.path.join(pasta_destino, nome_arq)

                linhas = self._gerar_cabecalho_gcode(mesa_mm, f"{idx:02d}_{cor}")
                linhas.extend(self._converter_caminhos_gcode(cam["caminhos_mm"]))
                linhas.extend(["ZU", "G0 X0.0 Y0.0"])

                with open(caminho_full, "w", encoding="utf-8") as f:
                    f.write("\n".join(linhas))
                arquivos_salvos.append(nome_arq)

        lista_str = "\n".join(f"• {a}" for a in arquivos_salvos)
        messagebox.showinfo(
            "Exportação Concluída!",
            f"{len(arquivos_salvos)} arquivo(s) gerado(s) em:\n{pasta_destino}\n\n{lista_str}",
        )

    def _gerar_cabecalho_gcode(self, mesa_mm, etiqueta):
        """
        Gera o cabeçalho padrão com movimentos rápidos (ZU) nos extremos (0,0) e (mesa,mesa)
        para travar a caixa delimitadora e garantir o registro exato entre múltiplas camadas.
        """
        return [
            f"; SeparaCor v1.0 - Camada: {etiqueta}",
            "G21",
            "G90",
            "ZU",
            "G0 X0.0 Y0.0",
            f"G0 X{mesa_mm:.1f} Y{mesa_mm:.1f}",
            "G0 X0.0 Y0.0",
        ]

    def _converter_caminhos_gcode(self, caminhos_mm):
        """Converte listas de vértices em milímetros para blocos G0/G1 e comandos ZU/ZD."""
        out = []
        for seg in caminhos_mm:
            if len(seg) < 2:
                continue
            x0, y0 = seg[0]
            out.append("ZU")
            out.append(f"G0 X{x0:.1f} Y{y0:.1f}")
            out.append("ZD")
            for x, y in seg[1:]:
                out.append(f"G1 X{x:.1f} Y{y:.1f}")
            out.append("ZU")
        return out


if __name__ == "__main__":
    app = SeparaCorApp()
    app.mainloop()
