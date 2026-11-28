import tkinter as tk
from tkinter import messagebox, ttk
import json

class BareFootEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("BareFoot Editor - Definitive Sculpting Edition")
        self.root.geometry("480x320")
        self.root.configure(bg="#1e1e1e")
        self.fullscreen = False
        
        self.filepath = "library.json"
        self.library = self.load_library()
        self.current_comp = None
        self.current_layer_idx = 0 
        
        self.current_view = "TOP" 
        
        # --- Variáveis de Câmera e Zoom ---
        self.scale = 12 
        self.cam_x = 0.0
        self.cam_y = 0.0
        self.pan_start_x = 0
        self.pan_start_y = 0
        self.GRID_MM = 2.54
        
        # Garante que todos os componentes carregados tenham o campo 'ordem'
        self._normalize_order()
        
        self.setup_ui()
        self.refresh_comp_list()
        
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Control-s>", lambda e: self.save_library())

    def _normalize_order(self):
        # Dá um valor de ordem espaçado para todos que não tiverem
        for i, k in enumerate(self.library.keys()):
            if "ordem" not in self.library[k]:
                self.library[k]["ordem"] = i * 10

    def toggle_fullscreen(self, event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def load_library(self):
        try:
            with open(self.filepath, "r") as f: return json.load(f)
        except: return {}

    def save_library(self):
        self.apply_props()
        try:
            with open(self.filepath, "w") as f:
                json.dump(self.library, f, indent=4)
            messagebox.showinfo("Salvo", "Library atualizada com sucesso!")
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao salvar:\n{e}")

    def setup_ui(self):
        bg_col = "#1e1e1e"
        fg_col = "#00ffff"
        btn_bg = "#333333"
        panel_bg = "#252525"
        
        # --- PAINEL ESQUERDO ---
        f_left = tk.Frame(self.root, bg=panel_bg, width=220)
        f_left.pack(side="left", fill="y", padx=2, pady=2)
        f_left.pack_propagate(False)
        
        f_comp = tk.Frame(f_left, bg=panel_bg)
        f_comp.pack(fill="x", pady=2)
        self.var_comp = tk.StringVar()
        self.drop_comps = ttk.Combobox(f_comp, textvariable=self.var_comp, state="readonly", width=13)
        self.drop_comps.pack(side="left", padx=(2,1))
        self.drop_comps.bind("<<ComboboxSelected>>", self.on_select_comp)
        
        # Botões de Ordenação
        tk.Button(f_comp, text="▲", bg=btn_bg, fg="white", font=("Courier", 7), command=lambda: self.swap_order(-1), width=1).pack(side="left", padx=1)
        tk.Button(f_comp, text="▼", bg=btn_bg, fg="white", font=("Courier", 7), command=lambda: self.swap_order(1), width=1).pack(side="left", padx=1)
        
        f_comp_btns = tk.Frame(f_left, bg=panel_bg)
        f_comp_btns.pack(fill="x", pady=2)
        tk.Button(f_comp_btns, text="+Comp", bg=btn_bg, fg="white", font=("Courier", 7), command=self.new_comp).pack(side="left", expand=True, fill="x", padx=1)
        tk.Button(f_comp_btns, text="-Comp", bg=btn_bg, fg="white", font=("Courier", 7), command=self.del_comp).pack(side="left", expand=True, fill="x", padx=1)
        tk.Button(f_comp_btns, text="SAVE", bg="#5bc0de", fg="black", font=("Courier", 7, "bold"), command=self.save_library).pack(side="left", expand=True, fill="x", padx=1)

        tk.Label(f_left, text="CAMADAS DO COMP.", bg=panel_bg, fg="yellow", font=("Courier", 8, "bold")).pack(pady=(5,0))
        self.list_layers = tk.Listbox(f_left, bg="#111", fg="white", font=("Courier", 8), height=3, selectbackground="#d9534f", exportselection=False)
        self.list_layers.pack(fill="x", padx=2)
        self.list_layers.bind("<<ListboxSelect>>", self.on_select_layer)
        
        tk.Label(f_left, text="PROPRIEDADES", bg=panel_bg, fg=fg_col, font=("Courier", 8, "bold")).pack(pady=(5,0))
        self.f_props = tk.Frame(f_left, bg=panel_bg)
        self.f_props.pack(fill="both", expand=True, padx=2)
        
        self.var_shape = tk.StringVar(); self.var_color = tk.StringVar()
        self.var_w = tk.StringVar(); self.var_d = tk.StringVar(); self.var_h = tk.StringVar()
        self.var_off_x = tk.StringVar(); self.var_off_y = tk.StringVar()
        self.var_px = tk.StringVar(); self.var_py = tk.StringVar()
        
        # --- PAINEL DIREITO ---
        f_right = tk.Frame(self.root, bg=bg_col)
        f_right.pack(side="right", fill="both", expand=True, padx=2, pady=2)
        
        f_views = tk.Frame(f_right, bg=bg_col)
        f_views.pack(fill="x")
        self.btn_top = tk.Button(f_views, text="TOP (X,Y)", bg="#d9534f", fg="white", font=("Courier", 7, "bold"), command=lambda: self.set_view("TOP"))
        self.btn_top.pack(side="left", expand=True, fill="x")
        self.btn_front = tk.Button(f_views, text="FRONT (X,Z)", bg=btn_bg, fg="white", font=("Courier", 7), command=lambda: self.set_view("FRONT"))
        self.btn_front.pack(side="left", expand=True, fill="x")
        self.btn_side = tk.Button(f_views, text="SIDE (Y,Z)", bg=btn_bg, fg="white", font=("Courier", 7), command=lambda: self.set_view("SIDE"))
        self.btn_side.pack(side="left", expand=True, fill="x")
        
        self.canvas = tk.Canvas(f_right, bg="#0a0a0a", highlightthickness=1, highlightbackground="#444")
        self.canvas.pack(fill="both", expand=True)
        
        # Binds do Canvas para Câmera e Edição
        self.canvas.bind("<ButtonPress-1>", self.on_canvas_click)
        
        # Zoom (Windows e Linux)
        self.canvas.bind("<MouseWheel>", self.on_zoom)
        self.canvas.bind("<Button-4>", self.on_zoom)
        self.canvas.bind("<Button-5>", self.on_zoom)
        
        # Panning (Arrastar com Botão Direito)
        self.canvas.bind("<ButtonPress-3>", self.start_pan)
        self.canvas.bind("<B3-Motion>", self.on_pan)

    # --- LÓGICA DE CÂMERA E ZOOM ---
    def on_zoom(self, event):
        # Aumenta ou diminui a escala dependendo do sentido da roda
        if event.num == 4 or getattr(event, 'delta', 0) > 0:
            self.scale += 2
        elif event.num == 5 or getattr(event, 'delta', 0) < 0:
            self.scale -= 2
        # Trava os limites do zoom
        self.scale = max(4, min(self.scale, 50))
        self.draw_canvas()

    def start_pan(self, event):
        self.pan_start_x = event.x
        self.pan_start_y = event.y

    def on_pan(self, event):
        dx = event.x - self.pan_start_x
        dy = event.y - self.pan_start_y
        self.cam_x += dx
        self.cam_y += dy
        self.pan_start_x = event.x
        self.pan_start_y = event.y
        self.draw_canvas()
    # -------------------------------

    def on_canvas_click(self, event):
        if not self.current_comp or self.current_view != "TOP": return
        self.canvas.update()
        cx = (self.canvas.winfo_width() / 2) + self.cam_x
        cy = (self.canvas.winfo_height() / 2) + self.cam_y
        
        gx = round((event.x - cx) / self.scale)
        gy = round((event.y - cy) / self.scale)
        
        comp = self.library[self.current_comp]
        pads = comp.get("pads", [])
        
        pad_to_remove = None
        for i, p in enumerate(pads):
            if p[0] == float(gx) and p[1] == float(gy):
                pad_to_remove = i; break
                
        if pad_to_remove is not None: del pads[pad_to_remove]
        else: pads.append([float(gx), float(gy)])
            
        comp["pads"] = pads
        self.load_comp() 
        self.apply_props() 
        self.draw_canvas()

    def swap_order(self, direction):
        if not self.current_comp: return
        keys = list(self.drop_comps['values'])
        idx = keys.index(self.current_comp)
        
        target_idx = idx + direction
        if target_idx < 0 or target_idx >= len(keys): return
        
        other_comp = keys[target_idx]
        
        # Troca os valores do campo ordem
        temp = self.library[self.current_comp]["ordem"]
        self.library[self.current_comp]["ordem"] = self.library[other_comp]["ordem"]
        self.library[other_comp]["ordem"] = temp
        
        self.refresh_comp_list()

    def refresh_comp_list(self):
        # Ordena a lista baseado no campo 'ordem', e usa o nome como desempate
        keys = sorted(list(self.library.keys()), key=lambda k: (self.library[k].get("ordem", 9999), k))
        self.drop_comps['values'] = keys
        if keys:
            if not self.current_comp or self.current_comp not in keys:
                self.current_comp = keys[0]
            self.var_comp.set(self.current_comp)
            self.load_comp()

    def new_comp(self):
        base = "Novo_Comp"
        name = base; c = 1
        while name in self.library:
            name = f"{base}_{c}"; c += 1
            
        # Pega a maior ordem atual para colocar no final
        max_order = max([c.get("ordem", 0) for c in self.library.values()] + [0])
        
        self.library[name] = {"shape": "box", "cor": "#999999", "h_z": 1.0, "body": [-0.5, -0.5, 0.5, 0.5], "pads": [[0.0, 0.0]], "ordem": max_order + 10}
        self.current_comp = name
        self.refresh_comp_list()

    def del_comp(self):
        if not self.current_comp: return
        if messagebox.askyesno("Del", f"Apagar {self.current_comp}?"):
            del self.library[self.current_comp]
            self.current_comp = None
            self.refresh_comp_list()

    def on_select_comp(self, event):
        self.current_comp = self.var_comp.get()
        self.cam_x = 0; self.cam_y = 0 # Centraliza a câmera ao trocar de peça
        self.load_comp()

    def load_comp(self):
        if not self.current_comp: return
        self.list_layers.delete(0, tk.END)
        self.list_layers.insert(tk.END, "-> Corpo Base (Body)")
        pads = self.library[self.current_comp].get("pads", [])
        for i in range(len(pads)):
            self.list_layers.insert(tk.END, f"-> Pino {i} (Furo)")
            
        try: self.list_layers.selection_set(self.current_layer_idx)
        except: self.list_layers.selection_set(0)
        
        self.on_select_layer(None)

    def on_select_layer(self, event):
        sel = self.list_layers.curselection()
        if not sel: return
        self.current_layer_idx = sel[0]
        for widget in self.f_props.winfo_children(): widget.destroy()
        
        comp = self.library[self.current_comp]
        
        if self.current_layer_idx == 0: 
            b = comp.get("body", [-0.5, -0.5, 0.5, 0.5])
            w_mm = (b[2] - b[0]) * self.GRID_MM; d_mm = (b[3] - b[1]) * self.GRID_MM
            cx_mm = ((b[2] + b[0]) / 2) * self.GRID_MM; cy_mm = ((b[3] + b[1]) / 2) * self.GRID_MM
            h_mm = comp.get("h_z", 1.0) * self.GRID_MM
            
            self.var_shape.set(comp.get("shape", "box")); self.var_color.set(comp.get("cor", "#999999"))
            self.var_w.set(str(round(w_mm, 2))); self.var_d.set(str(round(d_mm, 2)))
            self.var_h.set(str(round(h_mm, 2)))
            self.var_off_x.set(str(round(cx_mm, 2))); self.var_off_y.set(str(round(cy_mm, 2)))
            
            tk.Label(self.f_props, text="Shape:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=0, column=0, sticky="e")
            cb = ttk.Combobox(self.f_props, textvariable=self.var_shape, values=["box", "cylinder", "button", "header", "ic", "resistor"], width=8, font=("Courier", 7))
            cb.grid(row=0, column=1, pady=1)
            cb.bind("<<ComboboxSelected>>", lambda e: self.apply_props())
            
            tk.Label(self.f_props, text="Cor:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=0, column=2, sticky="e")
            e_c = tk.Entry(self.f_props, textvariable=self.var_color, width=6, font=("Courier", 7))
            e_c.grid(row=0, column=3, pady=1)
            e_c.bind("<Return>", lambda e: self.apply_props()); e_c.bind("<FocusOut>", lambda e: self.apply_props())
            
            tk.Label(self.f_props, text="LargX:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=1, column=0, sticky="e")
            e_w = tk.Entry(self.f_props, textvariable=self.var_w, width=5, font=("Courier", 7))
            e_w.grid(row=1, column=1)
            e_w.bind("<Return>", lambda e: self.apply_props()); e_w.bind("<FocusOut>", lambda e: self.apply_props())

            tk.Label(self.f_props, text="ProfY:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=1, column=2, sticky="e")
            e_d = tk.Entry(self.f_props, textvariable=self.var_d, width=5, font=("Courier", 7))
            e_d.grid(row=1, column=3)
            e_d.bind("<Return>", lambda e: self.apply_props()); e_d.bind("<FocusOut>", lambda e: self.apply_props())

            tk.Label(self.f_props, text="AltZ:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=2, column=0, sticky="e")
            e_h = tk.Entry(self.f_props, textvariable=self.var_h, width=5, font=("Courier", 7))
            e_h.grid(row=2, column=1)
            e_h.bind("<Return>", lambda e: self.apply_props()); e_h.bind("<FocusOut>", lambda e: self.apply_props())

            tk.Label(self.f_props, text="OffX:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=3, column=0, sticky="e")
            e_ox = tk.Entry(self.f_props, textvariable=self.var_off_x, width=5, font=("Courier", 7))
            e_ox.grid(row=3, column=1)
            e_ox.bind("<Return>", lambda e: self.apply_props()); e_ox.bind("<FocusOut>", lambda e: self.apply_props())

            tk.Label(self.f_props, text="OffY:", bg="#252525", fg="white", font=("Courier", 7)).grid(row=3, column=2, sticky="e")
            e_oy = tk.Entry(self.f_props, textvariable=self.var_off_y, width=5, font=("Courier", 7))
            e_oy.grid(row=3, column=3)
            e_oy.bind("<Return>", lambda e: self.apply_props()); e_oy.bind("<FocusOut>", lambda e: self.apply_props())
            
            tk.Button(self.f_props, text="AUTO-FIT", bg="#f0ad4e", fg="black", font=("Courier", 7, "bold"), command=self.auto_fit_body).grid(row=4, column=0, columnspan=2, sticky="ew", pady=5, padx=1)
            tk.Button(self.f_props, text="CENTRO", bg="#5bc0de", fg="black", font=("Courier", 7, "bold"), command=self.center_body).grid(row=4, column=2, columnspan=2, sticky="ew", pady=5, padx=1)
            
        else: 
            pad_idx = self.current_layer_idx - 1
            pads = comp.get("pads", [])
            if pad_idx < len(pads):
                self.var_px.set(str(pads[pad_idx][0])); self.var_py.set(str(pads[pad_idx][1]))
                
                tk.Label(self.f_props, text="X (Furo):", bg="#252525", fg="white", font=("Courier", 8)).grid(row=0, column=0, sticky="e", pady=2)
                e_x = tk.Entry(self.f_props, textvariable=self.var_px, width=10, font=("Courier", 8))
                e_x.grid(row=0, column=1, pady=2)
                e_x.bind("<Return>", lambda e: self.apply_props()); e_x.bind("<FocusOut>", lambda e: self.apply_props())

                tk.Label(self.f_props, text="Y (Furo):", bg="#252525", fg="white", font=("Courier", 8)).grid(row=1, column=0, sticky="e", pady=2)
                e_y = tk.Entry(self.f_props, textvariable=self.var_py, width=10, font=("Courier", 8))
                e_y.grid(row=1, column=1, pady=2)
                e_y.bind("<Return>", lambda e: self.apply_props()); e_y.bind("<FocusOut>", lambda e: self.apply_props())

        self.draw_canvas()

    def set_view(self, view):
        self.current_view = view
        self.cam_x = 0; self.cam_y = 0 # Centraliza a câmera
        self.btn_top.config(bg="#333", fg="white", font=("Courier", 7))
        self.btn_front.config(bg="#333", fg="white", font=("Courier", 7))
        self.btn_side.config(bg="#333", fg="white", font=("Courier", 7))
        
        if view == "TOP": self.btn_top.config(bg="#d9534f", fg="white", font=("Courier", 7, "bold"))
        elif view == "FRONT": self.btn_front.config(bg="#d9534f", fg="white", font=("Courier", 7, "bold"))
        elif view == "SIDE": self.btn_side.config(bg="#d9534f", fg="white", font=("Courier", 7, "bold"))
        self.draw_canvas()

    def safe_float(self, var_obj, default=0.0):
        try: return float(var_obj.get())
        except: return default

    def apply_props(self, event=None):
        if not self.current_comp: return
        comp = self.library[self.current_comp]
        try:
            if self.current_layer_idx == 0: 
                comp["shape"] = self.var_shape.get(); comp["cor"] = self.var_color.get()
                w_h = self.safe_float(self.var_w, 2.54) / self.GRID_MM
                d_h = self.safe_float(self.var_d, 2.54) / self.GRID_MM
                cx_h = self.safe_float(self.var_off_x, 0.0) / self.GRID_MM
                cy_h = self.safe_float(self.var_off_y, 0.0) / self.GRID_MM
                comp["h_z"] = self.safe_float(self.var_h, 2.54) / self.GRID_MM
                comp["body"] = [cx_h - w_h/2, cy_h - d_h/2, cx_h + w_h/2, cy_h + d_h/2]
            else: 
                idx = self.current_layer_idx - 1
                x = self.safe_float(self.var_px, 0.0); y = self.safe_float(self.var_py, 0.0)
                comp["pads"][idx] = [x, y]
            self.draw_canvas()
        except Exception as e: print(e)

    def center_body(self):
        if not self.current_comp: return
        comp = self.library[self.current_comp]
        pads = comp.get("pads", [])
        if not pads: return
        avg_x = sum(p[0] for p in pads) / len(pads); avg_y = sum(p[1] for p in pads) / len(pads)
        self.var_off_x.set(str(round(avg_x * self.GRID_MM, 2))); self.var_off_y.set(str(round(avg_y * self.GRID_MM, 2)))
        self.apply_props()

    def auto_fit_body(self):
        if not self.current_comp: return
        comp = self.library[self.current_comp]
        pads = comp.get("pads", [])
        if not pads: return
        min_x = min(p[0] for p in pads); max_x = max(p[0] for p in pads)
        min_y = min(p[1] for p in pads); max_y = max(p[1] for p in pads)
        margin = 1.0 
        w_holes = (max_x - min_x) + margin; d_holes = (max_y - min_y) + margin
        cx_holes = (max_x + min_x) / 2.0; cy_holes = (max_y + min_y) / 2.0
        
        self.var_w.set(str(round(w_holes * self.GRID_MM, 2))); self.var_d.set(str(round(d_holes * self.GRID_MM, 2)))
        self.var_off_x.set(str(round(cx_holes * self.GRID_MM, 2))); self.var_off_y.set(str(round(cy_holes * self.GRID_MM, 2)))
        self.apply_props()

    def draw_canvas(self):
        self.canvas.delete("all")
        if not self.current_comp: return
        
        comp = self.library[self.current_comp]
        b = comp.get("body", [-0.5, -0.5, 0.5, 0.5])
        hz = comp.get("h_z", 1.0)
        pads = comp.get("pads", [])
        cor = comp.get("cor", "#ffffff")
        
        self.canvas.update()
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        
        # Posição central alterada pela câmera
        cx = (w / 2) + self.cam_x
        cy = (h / 2) + self.cam_y
        
        # Desenha o GRID DINÂMICO
        start_x = cx % self.scale
        while start_x < w:
            self.canvas.create_line(start_x, 0, start_x, h, fill="#2a2a2a")
            start_x += self.scale
            
        start_y = cy % self.scale
        while start_y < h:
            self.canvas.create_line(0, start_y, w, start_y, fill="#2a2a2a")
            start_y += self.scale
            
        # Eixos Centrais Principais
        self.canvas.create_line(0, cy, w, cy, fill="#555", dash=(4,4))
        self.canvas.create_line(cx, 0, cx, h, fill="#555", dash=(4,4))
        
        # HUD Indicador
        hud_text = f"Câmera: Mouse Direto | Zoom: {self.scale}x"
        self.canvas.create_text(10, h-15, text=hud_text, fill="#00ff00", anchor="nw", font=("Courier", 7))
        
        if self.current_view == "TOP":
            self.canvas.create_text(10, 10, text="Clique Esq: Pinos", fill="#00ff00", anchor="nw", font=("Courier", 7))
            
            x1, y1 = cx + (b[0]*self.scale), cy + (b[1]*self.scale)
            x2, y2 = cx + (b[2]*self.scale), cy + (b[3]*self.scale)
            if comp.get("shape") in ["cylinder", "button"]: self.canvas.create_oval(x1, y1, x2, y2, outline=cor, width=2)
            else: self.canvas.create_rectangle(x1, y1, x2, y2, outline=cor, width=2)
            
            for i, p in enumerate(pads):
                px, py = cx + (p[0]*self.scale), cy + (p[1]*self.scale)
                self.canvas.create_oval(px-4, py-4, px+4, py+4, fill="white", outline="#00ff00")
                self.canvas.create_text(px+6, py-6, text=str(i), fill="white", font=("Courier", 6))
                
        elif self.current_view == "FRONT":
            self.canvas.create_rectangle(0, cy, w, cy+10, fill="#1a4d1a", outline="") 
            
            x1, x2 = cx + (b[0]*self.scale), cx + (b[2]*self.scale)
            z_top = cy - (hz*self.scale) 
            self.canvas.create_rectangle(x1, z_top, x2, cy, fill=cor, outline="white")
            
            for i, p in enumerate(pads):
                px = cx + (p[0]*self.scale)
                self.canvas.create_rectangle(px-2, cy-5, px+2, cy+15, fill="silver", outline="")
                self.canvas.create_text(px, cy+22, text=str(i), fill="white", font=("Courier", 6))

        elif self.current_view == "SIDE":
            self.canvas.create_rectangle(0, cy, w, cy+10, fill="#1a4d1a", outline="")
            
            y1, y2 = cx + (b[1]*self.scale), cx + (b[2]*self.scale)
            z_top = cy - (hz*self.scale)
            self.canvas.create_rectangle(y1, z_top, y2, cy, fill=cor, outline="white")
            
            for i, p in enumerate(pads):
                py = cx + (p[1]*self.scale)
                self.canvas.create_rectangle(py-2, cy-5, py+2, cy+15, fill="silver", outline="")
                self.canvas.create_text(py, cy+22, text=str(i), fill="white", font=("Courier", 6))

if __name__ == "__main__":
    root = tk.Tk()
    app = BareFootEditor(root)
    root.mainloop()
