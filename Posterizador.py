"""
Módulo CAM de Vetorização Stencil e Geração de G-Code para Mini Plotter CNC
Plataforma Host: Desktop / Sistemas Embarcados (Python 3 + Tkinter + Pillow)

Pipeline de Processamento de Imagem e Geometria Computacional:
1. Pré-processamento Raster: Composição de canal alfa sobre fundo branco,
   conversão para escala de cinzentos (8 bits) e reamostragem proporcional (Lanczos).
2. Estilização e Binarização: Suavização não-linear por filtro de mediana
   (efeito Cutout/Stencil) seguida de limiarização global configurável.
3. Extração de Contornos (Marching Squares): Deteção sub-pixel de fronteiras
   entre regiões claras e escuras sobre grelha com margem de segurança.
4. Reconstrução Topológica e Simplificação: Encadeamento de segmentos adjacentes
   em polilinhas contínuas, redução de vértices via Ramer-Douglas-Peucker (RDP)
   e opção de ortogonalização em degraus de 90° para cinemática cartesiana.
5. Preenchimento e Otimização de Trajetória: Geração opcional de hachura
   alternada (zig-zag) e ordenação gulosa por vizinho mais próximo (TSP) para
   minimizar deslocamentos rápidos com a caneta levantada (G0 / ZU).
"""

import math
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageFilter, ImageOps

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
COLOR_OK = "#66FF66"


# ==============================================================================
# CLASSE PRINCIPAL DO GERADOR CAM / STENCIL
# ==============================================================================

class StencilPosterMaker(tk.Tk):
    """Aplicação gráfica para conversão de imagens raster em trajetórias G-Code."""

    def __init__(self):
        super().__init__()
        self.title("MINI PLOTTER CAM // VETORIZADOR STENCIL v1.0")
        self.geometry("760x540")
        self.minsize(680, 480)
        self.configure(bg=BG_MAIN)

        self.img_original = None
        self.img_path = ""
        self.polylines_mm = []  # Lista de polilinhas no espaço da mesa: [[(x_mm, y_mm), ...], ...]
        self.gcode_lines = []

        # Parâmetros geométricos da mesa de trabalho (mm)
        self.bed_w_var = tk.StringVar(value="60.0")
        self.bed_h_var = tk.StringVar(value="60.0")
        self.margin_var = tk.StringVar(value="5.0")

        # Parâmetros de filtragem, vetorização e simplificação
        self.thresh_var = tk.IntVar(value=128)
        self.cutout_var = tk.IntVar(value=2)
        self.rdp_var = tk.DoubleVar(value=1.2)
        self.min_len_var = tk.DoubleVar(value=3.0)

        # Modificadores de estilo e preenchimento
        self.invert_var = tk.BooleanVar(value=False)
        self.ortho_var = tk.BooleanVar(value=False)
        self.fill_var = tk.BooleanVar(value=False)
        self.fill_step_var = tk.DoubleVar(value=1.5)
        self.show_bg_var = tk.BooleanVar(value=True)

        self.stats_var = tk.StringVar(value="AGUARDANDO IMAGEM (PNG / JPG / BMP)")
        self._debounce_id = None

        self.build_ui()

    # ==========================================================================
    # CONSTRUÇÃO DA INTERFACE GRÁFICA
    # ==========================================================================

    def make_btn(self, parent, text, cmd, highlight=False, width=None):
        """Cria um botão padronizado com acabamento em relevo."""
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
        """Organiza o painel lateral de parâmetros CAM e a área de pré-visualização."""
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Painel Esquerdo: Parâmetros de entrada, filtros e exportação
        ctrl = tk.Frame(
            self, bg=BG_PANEL, bd=1, relief="ridge", highlightbackground=BORDER_AMBER
        )
        ctrl.grid(row=0, column=0, sticky="ns", padx=(6, 3), pady=6)

        self.make_btn(
            ctrl, "1. ABRIR IMAGEM", self.load_image, highlight=True
        ).pack(fill="x", padx=6, pady=(6, 4))

        # Configuração das dimensões da mesa e margem de segurança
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

        # Controlos deslizantes do pipeline de binarização e simplificação vetorial
        fx_box = tk.LabelFrame(
            ctrl,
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

        # Opções geométricas e de preenchimento interno
        opt_box = tk.LabelFrame(
            ctrl,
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

        # Botões de execução manual e gravação do arquivo G-Code
        self.make_btn(
            ctrl, "REPROCESSAR AGORA", self.process_pipeline
        ).pack(fill="x", padx=6, pady=(4, 3))

        self.btn_export = self.make_btn(
            ctrl, "2. SALVAR .GCODE", self.export_gcode, highlight=True
        )
        self.btn_export.configure(fg=COLOR_OK)
        self.btn_export.pack(fill="x", padx=6, pady=(3, 6))

        # Painel Direito: Canvas de visualização vetorial e métricas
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

    def add_slider(self, parent, label, var, frm, to, res):
        """Adiciona um controlo deslizante acoplado ao reprocessamento com debounce."""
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
            length=190,
            command=lambda _v: self.schedule_process(),
        )
        sc.pack(fill="x", padx=6, pady=(0, 2))

    def schedule_process(self):
        """Agenda o reprocessamento com atraso de 60 ms para evitar travamentos ao arrastar sliders."""
        if self._debounce_id is not None:
            self.after_cancel(self._debounce_id)
        self._debounce_id = self.after(60, self.process_pipeline)

    def parse_float(self, raw, fallback):
        """Converte texto numérico para ponto flutuante com tratamento de exceção."""
        try:
            return float(str(raw).replace(",", "."))
        except ValueError:
            return fallback

    # ==========================================================================
    # CARREGAMENTO E PIPELINE DE VETORIZAÇÃO CAM
    # ==========================================================================

    def load_image(self):
        """Carrega uma imagem raster, remove transparência e inicia a vetorização."""
        path = filedialog.askopenfilename(
            title="Selecionar imagem",
            filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("Todos", "*.*")],
        )
        if not path:
            return

        try:
            img = Image.open(path)
            # Compõe imagens com canal alfa sobre fundo branco sólido antes de converter para tons de cinza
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

    def process_pipeline(self):
        """Executa todas as etapas de conversão raster-para-vetor e atualização de estatísticas."""
        self._debounce_id = None
        if self.img_original is None:
            return

        bed_w = max(10.0, self.parse_float(self.bed_w_var.get(), 60.0))
        bed_h = max(10.0, self.parse_float(self.bed_h_var.get(), 60.0))
        margin = max(0.0, min(bed_w * 0.4, self.parse_float(self.margin_var.get(), 5.0)))

        usable_w = max(5.0, bed_w - 2.0 * margin)
        usable_h = max(5.0, bed_h - 2.0 * margin)

        # 1. Reamostragem para resolução de trabalho (~3 pixels/mm) preservando proporção
        px_per_mm = 3.0
        max_gw = max(24, int(usable_w * px_per_mm))
        max_gh = max(24, int(usable_h * px_per_mm))

        img = self.img_original.copy()
        img.thumbnail((max_gw, max_gh), Image.Resampling.LANCZOS)
        gw, gh = img.size

        # 2. Suavização por mediana iterativa para agrupar manchas tonais (efeito Cutout)
        cutout_passes = int(self.cutout_var.get())
        for _ in range(cutout_passes):
            img = img.filter(ImageFilter.MedianFilter(size=3))

        if self.invert_var.get():
            img = ImageOps.invert(img)

        # 3. Binarização por limiar (1 = região de traço, 0 = região vazia)
        thresh = int(self.thresh_var.get())
        raw_pixels = list(img.getdata())
        grid = [
            [1 if raw_pixels[y * gw + x] < thresh else 0 for x in range(gw)]
            for y in range(gh)
        ]
        self._last_bw_grid = (gw, gh, grid)

        # 4. Extração de arestas de isolinha via Marching Squares
        segments = self.marching_squares(grid, gw, gh)

        # 5. Encadeamento topológico dos segmentos em polilinhas contínuas
        chains = self.chain_segments(segments)

        # Mapeamento do espaço de pixels (origem superior-esquerda) para a mesa em mm (origem inferior-esquerda)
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

        # 6. Preenchimento interno opcional por hachura linear alternada
        if self.fill_var.get():
            step_mm = max(0.5, float(self.fill_step_var.get()))
            hatch_polys = self.generate_hatch(grid, gw, gh, scale_mm, off_x, off_y, step_mm)
            final_polys.extend(hatch_polys)

        # 7. Otimização da sequência de desenho pelo vizinho mais próximo
        self.polylines_mm = self.sort_nearest_neighbor(final_polys)

        total_pts = sum(len(p) for p in self.polylines_mm)
        total_dist = sum(self.polyline_length(p) for p in self.polylines_mm)
        self.stats_var.set(
            f"TRAÇOS: {len(self.polylines_mm)} | VÉRTICES: {total_pts} | PERCURSO: {total_dist:.1f} mm"
        )
        self.redraw_canvas()

    def marching_squares(self, grid, gw, gh):
        """
        Implementação do algoritmo Marching Squares em 2D.
        Percorre células 2x2 da matriz binária e interpola os pontos médios das
        arestas cruzadas pelo contorno.
        """
        # Padding de 1 pixel com zeros garante que contornos na borda sejam fechados
        w = gw + 2
        h = gh + 2
        padded = [[0] * w for _ in range(h)]
        for y in range(gh):
            for x in range(gw):
                padded[y + 1][x + 1] = grid[y][x]

        # Tabela de lookup das 16 configurações possíveis de vértices (N=0, E=1, S=2, W=3)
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
                    (gx + 0.5, gy),        # 0: Norte
                    (gx + 1.0, gy + 0.5),  # 1: Leste
                    (gx + 0.5, gy + 1.0),  # 2: Sul
                    (gx, gy + 0.5),        # 3: Oeste
                )
                for e1, e2 in edges:
                    segments.append((mid[e1], mid[e2]))
        return segments

    def chain_segments(self, segments):
        """Agrupa segmentos desconexos que partilham extremidades em polilinhas contínuas."""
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

            # Expansão a partir da extremidade final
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

            # Expansão a partir da extremidade inicial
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
        """Aplica o algoritmo Ramer-Douglas-Peucker tratando corretamente contornos fechados."""
        if len(pts) < 3:
            return pts

        is_closed = math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 0.05
        if is_closed and len(pts) > 4:
            # Divide o ciclo fechado nos dois pontos mais afastados antes da simplificação recursiva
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
        """Reduz o número de vértices de uma polilinha aberta mantendo desvios acima de 'eps'."""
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
        """Decompõe deslocamentos diagonais em pares de segmentos ortogonais (eixos X e Y)."""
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
        """Gera linhas horizontais de preenchimento em padrão boustrophedon (ida e volta)."""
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
        """Calcula o comprimento euclidiano total de uma polilinha em milímetros."""
        total = 0.0
        for i in range(1, len(pts)):
            total += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        return total

    def sort_nearest_neighbor(self, polys):
        """
        Heurística gulosa do vizinho mais próximo (com reversão de sentido) para
        reduzir deslocamentos a vazio entre polilinhas consecutivas.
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
    # RENDERIZAÇÃO DO PREVIEW E EXPORTAÇÃO G-CODE
    # ==========================================================================

    def redraw_canvas(self):
        """Renderiza a mesa, a margem útil, os deslocamentos rápidos e os vetores de corte."""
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

        # Camada de referência opcional com a máscara binarizada
        if self.show_bg_var.get() and hasattr(self, "_last_bw_grid"):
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

        # Limites físicos da mesa e área imprimível delimitada pela margem
        x0, y0 = to_px(0, bed_h)
        x1, y1 = to_px(bed_w, 0)
        c.create_rectangle(x0, y0, x1, y1, outline=BORDER_AMBER, width=1)

        mx0, my0 = to_px(margin, bed_h - margin)
        mx1, my1 = to_px(bed_w - margin, margin)
        c.create_rectangle(mx0, my0, mx1, my1, outline="#3B2610", dash=(3, 3), width=1)

        if not self.polylines_mm:
            c.create_text(
                w / 2,
                h / 2,
                text="Abra uma imagem para gerar\no stencil vetorial",
                fill=FG_DIM,
                font=("Courier New", 9),
                justify="center",
            )
            return

        # Desenha saltos com caneta elevada (tracejado) e segmentos de traço (sólido)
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
        """Exporta as polilinhas compiladas para um ficheiro G-Code compatível com o firmware."""
        if not self.polylines_mm:
            messagebox.showinfo("Nada para salvar", "Carregue e processe uma imagem primeiro.")
            return

        default_name = "stencil.gcode"
        if self.img_path:
            base = os.path.splitext(os.path.basename(self.img_path))[0]
            default_name = f"{base}_stencil.gcode"

        path = filedialog.asksaveasfilename(
            title="Salvar G-Code do Stencil",
            initialfile=default_name,
            defaultextension=".gcode",
            filetypes=[("G-Code", "*.gcode"), ("Todos os arquivos", "*.*")],
        )
        if not path:
            return

        lines = [
            "; --- MINI PLOTTER CAM / ARESTAS POSTERIZADAS ---",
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
    app = StencilPosterMaker()
    app.mainloop()
