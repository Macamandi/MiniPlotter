import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
import json
import copy
import os
import math

# --- CONFIGURAÇÕES ---
GRID_MM = 2.54
KERF_OFFSET_MM = 0.15 
BG_COLOR = "#1e1e1e"
GRID_COLOR = "#2d2d2d"
TRACE_COLOR = "#00ff00"
OUTLINE_COLOR = "#ffcc00"
TEXT_COLOR = "#00ffff"
MENU_BG = "#333333"
MENU_SEL = "#d9534f"
MENU_HOVER = "#5bc0de"

class PotatoCad:
    def __init__(self, root):
        self.root = root
        self.root.title("PotatoCad v1.8.6 - Square Pads Update")
        self.root.geometry("480x320")
        self.fullscreen = False
        
        self.library = self.load_library()
        self.comp_keys = list(self.library.keys())
        
        self.mode = "PLACE" 
        self.menu_open = False
        self.menu_page = 0
        self.menu_hover_idx = -1
        self.current_comp_idx = 0
        self.rotation = 0
        self.ghost_pos = [5, 5]
        
        # Variáveis dinâmicas da Câmera
        self.grid_pixels = 20
        self.cam_x = 0
        self.cam_y = 0
        self.last_mouse_x = 0
        self.last_mouse_y = 0
        
        # Controle de Pan e Offset de Movimento
        self.pan_active = False
        self.last_pan_x = 0
        self.last_pan_y = 0
        self.move_offset_x = 0
        self.move_offset_y = 0

        self.trace_width_mm = 0.8
        
        self.placed_components = []
        self.traces = []
        self.labels = [] 
        self.current_trace = []
        self.board_outline = None
        self.outline_start = None
        self.moving_component = None
        self.moving_label = None 
        self.ruler_start = None
        self.undo_stack = []

        self.canvas = tk.Canvas(root, bg=BG_COLOR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        
        # --- BINDS DE TECLADO ---
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<F12>", self.toggle_3d) 
        self.root.bind("<Left>", lambda e: self.move_cursor(-1, 0))
        self.root.bind("<Right>", lambda e: self.move_cursor(1, 0))
        self.root.bind("<Up>", lambda e: self.move_cursor(0, -1))
        self.root.bind("<Down>", lambda e: self.move_cursor(0, 1))
        
        # Pan pelo teclado
        self.root.bind("<Shift-Left>", lambda e: self.pan_camera(self.grid_pixels, 0))
        self.root.bind("<Shift-Right>", lambda e: self.pan_camera(-self.grid_pixels, 0))
        self.root.bind("<Shift-Up>", lambda e: self.pan_camera(0, self.grid_pixels))
        self.root.bind("<Shift-Down>", lambda e: self.pan_camera(0, -self.grid_pixels))
        
        # Zoom pelo Teclado
        self.root.bind("<Control-Up>", lambda e: self.apply_zoom(1.1, self.root.winfo_width()//2, self.root.winfo_height()//2))
        self.root.bind("<Control-Down>", lambda e: self.apply_zoom(0.9, self.root.winfo_width()//2, self.root.winfo_height()//2))

        self.root.bind("<Return>", self.action_primary)   
        self.root.bind("<space>", self.action_secondary)  
        self.root.bind("<Tab>", self.toggle_menu)         
        self.root.bind("<Escape>", self.cancel_action)
        
        self.root.bind("m", self.set_move_tool)
        self.root.bind("b", self.set_outline_mode)
        self.root.bind("t", self.set_text_mode) 
        self.root.bind("r", self.set_ruler_mode) 
        
        self.root.bind("<comma>", self.decrease_width)
        self.root.bind("<period>", self.increase_width)
        
        self.root.bind("<Control-r>", self.rotate_label)
        self.root.bind("<Control-s>", self.save_project)
        self.root.bind("<Control-o>", self.load_project)
        self.root.bind("<Control-e>", self.export_svg_dialog)
        self.root.bind("<Control-z>", self.undo)
        self.root.bind("<BackSpace>", self.quick_delete)
        
        # --- BINDS DE MOUSE ---
        self.canvas.bind("<Motion>", self.on_mouse_move)
        self.canvas.bind("<Button-1>", self.action_primary)
        self.canvas.bind("<Button-3>", self.toggle_menu)
        
        self.canvas.bind("<MouseWheel>", self.on_mouse_wheel)
        self.canvas.bind("<Button-4>", self.on_mouse_wheel_linux)
        self.canvas.bind("<Button-5>", self.on_mouse_wheel_linux)

        self.canvas.bind("<ButtonPress-2>", self.start_pan)
        self.canvas.bind("<B2-Motion>", self.do_pan)
        self.canvas.bind("<ButtonRelease-2>", self.stop_pan)
        
        for i in range(10):
            self.root.bind(str(i), lambda e, idx=i: self.select_menu_item_keyboard(idx))

        self.save_state()
        self.draw_scene()

    def load_library(self):
        try:
            with open("library.json", "r") as f: return json.load(f)
        except: return {"ERRO_JSON": {"pads": [[0,0]], "cor": "red", "body": [0,0,1,1]}}

    def toggle_fullscreen(self, event=None):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)

    def toggle_3d(self, event=None):
        temp_file = "temp_3d_view.potato"
        data = {
            "comps": self.placed_components, 
            "traces": self.traces, 
            "outline": self.board_outline, 
            "labels": self.labels
        }
        with open(temp_file, "w") as file:
            json.dump(data, file)
        
        import subprocess
        import sys
        try:
            subprocess.Popen([sys.executable, "NakedViewer.py", temp_file])
        except Exception as e:
            messagebox.showerror("Erro 3D", f"Não foi possível abrir o NakedViewer.py\n{e}")

    # --- LÓGICA DE COLISÃO POR PINOS ---
    def is_cursor_on_pad(self, c, gx, gy):
        lib = self.library.get(c["name"], {})
        for px, py in lib.get("pads", []):
            if c["rot"] == 90: rx, ry = -py, px
            elif c["rot"] == 180: rx, ry = -px, -py
            elif c["rot"] == 270: rx, ry = py, -px
            else: rx, ry = px, py
            
            if c["x"] + rx == gx and c["y"] + ry == gy:
                return True
        return False

    # --- NAVEGAÇÃO DE CÂMERA ---
    def on_mouse_wheel(self, event):
        factor = 1.1 if event.delta > 0 else 0.9
        self.apply_zoom(factor, event.x, event.y)

    def on_mouse_wheel_linux(self, event):
        factor = 1.1 if event.num == 4 else 0.9
        self.apply_zoom(factor, event.x, event.y)

    def apply_zoom(self, factor, mx, my):
        old_grid = self.grid_pixels
        self.grid_pixels = max(10, min(80, int(self.grid_pixels * factor)))
        if self.grid_pixels != old_grid:
            logical_x = (mx - 20 - self.cam_x) / old_grid
            logical_y = (my - 20 - self.cam_y) / old_grid
            self.cam_x = mx - 20 - (logical_x * self.grid_pixels)
            self.cam_y = my - 20 - (logical_y * self.grid_pixels)
            self.draw_scene()

    def start_pan(self, event):
        self.pan_active = True
        self.last_pan_x = event.x
        self.last_pan_y = event.y

    def do_pan(self, event):
        if self.pan_active:
            self.cam_x += event.x - self.last_pan_x
            self.cam_y += event.y - self.last_pan_y
            self.last_pan_x = event.x
            self.last_pan_y = event.y
            self.draw_scene()

    def stop_pan(self, event):
        self.pan_active = False

    def pan_camera(self, dx, dy):
        if self.menu_open: return
        self.cam_x += dx; self.cam_y += dy
        self.draw_scene()

    def decrease_width(self, event=None):
        self.trace_width_mm = max(0.2, round(self.trace_width_mm - 0.2, 1))
        self.draw_scene()

    def increase_width(self, event=None):
        self.trace_width_mm = min(5.0, round(self.trace_width_mm + 0.2, 1))
        self.draw_scene()

    def move_cursor(self, dx, dy):
        if self.menu_open: return
        self.ghost_pos[0] += dx; self.ghost_pos[1] += dy
        if self.mode == "ROUTE" and self.current_trace:
            self.current_trace.append(list(self.ghost_pos))
        self.draw_scene()

    def on_mouse_move(self, event):
        if self.menu_open:
            self.update_menu_hover(event.x, event.y)
            return
            
        is_shift = (event.state & 0x0001) != 0
        if is_shift and not self.pan_active:
            self.cam_x += (event.x - self.last_mouse_x)
            self.cam_y += (event.y - self.last_mouse_y)
            
        self.last_mouse_x = event.x
        self.last_mouse_y = event.y
        
        wx = round((event.x - 20 - self.cam_x) / self.grid_pixels)
        wy = round((event.y - 20 - self.cam_y) / self.grid_pixels)
        
        if [wx, wy] != self.ghost_pos:
            self.ghost_pos = [wx, wy]
            if not is_shift and self.mode == "ROUTE" and self.current_trace:
                self.current_trace.append(list(self.ghost_pos))
        self.draw_scene()

    # --- FERRAMENTAS ---
    def set_outline_mode(self, event=None): self.mode = "OUTLINE"; self.outline_start = None; self.draw_scene()
    def set_move_tool(self, event=None): self.mode = "MOVE"; self.moving_component = None; self.moving_label = None; self.draw_scene()
    def set_ruler_mode(self, event=None): self.mode = "RULER"; self.ruler_start = None; self.draw_scene()

    def set_text_mode(self, event=None): 
        if self.menu_open:
            self.menu_open = False
            self.draw_scene()
            self.open_terminal() 
        else:
            self.mode = "TEXT"
            self.draw_scene()

    def open_terminal(self):
        cmd = simpledialog.askstring("Terminal PotatoCad", "Comando (ex: line 2.0):")
        if cmd:
            self.process_command(cmd.strip().lower())

    def process_command(self, cmd_str):
        parts = cmd_str.split()
        if not parts: return
        command = parts[0]
        if command == "line":
            if len(parts) == 2:
                try:
                    new_width = float(parts[1])
                    self.save_state() 
                    count = 0
                    for i in range(len(self.traces)):
                        if isinstance(self.traces[i], dict):
                            self.traces[i]["width"] = new_width
                        else:
                            self.traces[i] = {"pts": self.traces[i], "width": new_width}
                        count += 1
                    
                    self.trace_width_mm = new_width 
                    self.draw_scene()
                    messagebox.showinfo("Terminal", f"Sucesso!\n{count} trilhas alteradas para {new_width}mm.")
                except ValueError:
                    messagebox.showerror("Erro de Sintaxe", "O valor deve ser numérico. Exemplo: line 1.5")
            else:
                messagebox.showerror("Erro de Sintaxe", "Uso correto: line <espessura>")
        else:
            messagebox.showwarning("Comando Inválido", f"O comando '{command}' não existe (ainda!).")

    def cancel_action(self, event=None):
        self.menu_open = False
        if self.mode == "ROUTE": self.current_trace = []
        elif self.mode == "OUTLINE": self.outline_start = None; self.mode = "PLACE"
        elif self.mode == "RULER": self.ruler_start = None; self.mode = "PLACE"
        elif self.mode == "MOVE" and (self.moving_component or getattr(self, 'moving_label', None)):
            self.undo(); self.moving_component = None; self.moving_label = None; self.mode = "PLACE"
        else: self.mode = "PLACE"
        self.draw_scene()

    def quick_delete(self, event=None):
        deleted = False
        for i in range(len(self.placed_components)-1, -1, -1):
            c = self.placed_components[i]
            if self.is_cursor_on_pad(c, self.ghost_pos[0], self.ghost_pos[1]):
                self.save_state(); del self.placed_components[i]; deleted = True; break
        if not deleted:
            for i in range(len(self.labels)-1, -1, -1):
                lbl = self.labels[i]
                if lbl["x"] == self.ghost_pos[0] and lbl["y"] == self.ghost_pos[1]:
                    self.save_state(); del self.labels[i]; deleted = True; break
        if not deleted:
            for i in range(len(self.traces)-1, -1, -1):
                t_pts = self.traces[i]["pts"] if isinstance(self.traces[i], dict) else self.traces[i]
                if list(self.ghost_pos) in t_pts:
                    self.save_state(); del self.traces[i]; break
        self.draw_scene()

    def rotate_label(self, event=None):
        for lbl in self.labels:
            if lbl["x"] == self.ghost_pos[0] and lbl["y"] == self.ghost_pos[1]:
                self.save_state(); lbl["rot"] = (lbl.get("rot", 0) + 90) % 360; self.draw_scene(); break

    def action_primary(self, event=None):
        if self.menu_open:
            if event and self.check_menu_click(event.x, event.y): return
            self.menu_open = False; self.draw_scene(); return

        if self.mode == "PLACE":
            self.save_state()
            self.placed_components.append({"name": self.comp_keys[self.current_comp_idx], "x": self.ghost_pos[0], "y": self.ghost_pos[1], "rot": self.rotation})

        elif self.mode == "TEXT":
            txt = simpledialog.askstring("Nova Etiqueta", "Texto (Silkscreen):")
            if txt:
                self.save_state()
                self.labels.append({"text": txt, "x": self.ghost_pos[0], "y": self.ghost_pos[1], "rot": 0})
            self.mode = "PLACE" 

        elif self.mode == "OUTLINE":
            if self.outline_start is None: self.outline_start = list(self.ghost_pos)
            else:
                self.save_state()
                x1, y1 = self.outline_start; x2, y2 = self.ghost_pos
                self.board_outline = [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
                self.outline_start = None; self.mode = "PLACE"

        elif self.mode == "ROUTE":
            if not self.current_trace: self.current_trace.append(list(self.ghost_pos))
            else:
                if len(self.current_trace) > 1: 
                    self.save_state()
                    self.traces.append({"pts": self.current_trace, "width": self.trace_width_mm})
                self.current_trace = []

        elif self.mode == "MOVE":
            if self.moving_component:
                self.moving_component["x"] = self.ghost_pos[0] + self.move_offset_x
                self.moving_component["y"] = self.ghost_pos[1] + self.move_offset_y
                self.moving_component["rot"] = self.rotation
                self.placed_components.append(self.moving_component); self.moving_component = None
            elif getattr(self, 'moving_label', None):
                self.moving_label["x"], self.moving_label["y"] = self.ghost_pos[0], self.ghost_pos[1]
                if "rot" in self.moving_label: self.moving_label["rot"] = self.rotation
                self.labels.append(self.moving_label); self.moving_label = None
            else:
                grabbed = False
                for i in range(len(self.placed_components)-1, -1, -1):
                    c = self.placed_components[i]
                    if self.is_cursor_on_pad(c, self.ghost_pos[0], self.ghost_pos[1]):
                        self.save_state()
                        self.move_offset_x = c["x"] - self.ghost_pos[0]
                        self.move_offset_y = c["y"] - self.ghost_pos[1]
                        
                        self.moving_component = self.placed_components.pop(i)
                        self.rotation = self.moving_component["rot"]
                        grabbed = True; break
                if not grabbed:
                    for i in range(len(self.labels)-1, -1, -1):
                        lbl = self.labels[i]
                        if lbl["x"] == self.ghost_pos[0] and lbl["y"] == self.ghost_pos[1]:
                            self.save_state()
                            self.move_offset_x = 0; self.move_offset_y = 0
                            self.moving_label = self.labels.pop(i)
                            self.rotation = lbl.get("rot", 0)
                            break

        elif self.mode == "ERASER": self.quick_delete()
        elif self.mode == "RULER": self.ruler_start = list(self.ghost_pos)
            
        self.draw_scene()

    def action_secondary(self, event=None):
        self.rotation = (self.rotation + 90) % 360; self.draw_scene()

    def get_menu_items(self):
        items = [("1. [TOOL] TRILHA", "TOOL_TRACE"), ("2. [TOOL] BORRACHA", "TOOL_ERASER"), ("3. [TOOL] MOVER", "TOOL_MOVE"), ("4. [TOOL] TEXTO", "TOOL_TEXT"), ("5. [TOOL] RÉGUA", "TOOL_RULER")]
        per_page = 3 
        start = self.menu_page * per_page
        end = start + per_page
        for i, key in enumerate(self.comp_keys[start:end]): items.append((f"{i+6}. [COMP] {key[:12]}", start + i))
        items.append(("9. << ANT" if self.menu_page > 0 else "9. (INICIO)", "PAGE_PREV"))
        items.append(("0. PROX >>" if end < len(self.comp_keys) else "0. (FIM)", "PAGE_NEXT"))
        return items

    def toggle_menu(self, event=None): self.menu_open = not self.menu_open; self.draw_scene()

    def select_menu_item_keyboard(self, num):
        if not self.menu_open: return
        if num == 9: self.apply_selection("PAGE_PREV")
        elif num == 0: self.apply_selection("PAGE_NEXT")
        else:
            for label, data in self.get_menu_items():
                if label.startswith(str(num) + "."): self.apply_selection(data); break

    def check_menu_click(self, x, y):
        w, h = self.root.winfo_width(), self.root.winfo_height()
        items = self.get_menu_items()
        mx, my = w//2, h//2; list_start_y = (my - 120) + 35; item_height = 18 
        if mx - 140 < x < mx + 140 and my - 130 < y < my + 130:
            relative_y = y - list_start_y
            if relative_y >= 0:
                idx = int(relative_y // item_height)
                if 0 <= idx < len(items): self.apply_selection(items[idx][1]); return True
        return False

    def update_menu_hover(self, x, y):
        w, h = self.root.winfo_width(), self.root.winfo_height()
        items = self.get_menu_items()
        mx, my = w//2, h//2; list_start_y = (my - 120) + 35; item_height = 18
        old_hover = self.menu_hover_idx; self.menu_hover_idx = -1
        if mx - 140 < x < mx + 140 and my - 130 < y < my + 130:
            relative_y = y - list_start_y
            if relative_y >= 0:
                idx = int(relative_y // item_height)
                if 0 <= idx < len(items): self.menu_hover_idx = idx
        if old_hover != self.menu_hover_idx: self.draw_scene()

    def apply_selection(self, data):
        if data is None: return
        if data == "PAGE_PREV" and self.menu_page > 0: self.menu_page -= 1
        elif data == "PAGE_NEXT":
            if (self.menu_page + 1) * 3 < len(self.comp_keys): self.menu_page += 1
        elif data == "TOOL_TRACE": self.mode = "ROUTE"; self.current_trace = []; self.menu_open = False
        elif data == "TOOL_ERASER": self.mode = "ERASER"; self.menu_open = False
        elif data == "TOOL_MOVE": self.mode = "MOVE"; self.moving_component = None; self.moving_label = None; self.menu_open = False
        elif data == "TOOL_TEXT": self.mode = "TEXT"; self.menu_open = False
        elif data == "TOOL_RULER": self.mode = "RULER"; self.ruler_start = None; self.menu_open = False
        elif isinstance(data, int): self.mode = "PLACE"; self.current_comp_idx = data; self.rotation = 0; self.menu_open = False
        self.draw_scene()

    # --- RENDERIZAÇÃO 2D ---
    def draw_scene(self):
        self.canvas.delete("all")
        w, h = self.root.winfo_width(), self.root.winfo_height()
        
        start_x = int(self.cam_x % self.grid_pixels); start_y = int(self.cam_y % self.grid_pixels)
        for x in range(start_x, w, self.grid_pixels):
            for y in range(start_y, h, self.grid_pixels): self.canvas.create_oval(x, y, x+1, y+1, fill=GRID_COLOR, outline="")

        if self.board_outline:
            x1, y1, x2, y2 = self.board_outline
            self.canvas.create_rectangle(x1*self.grid_pixels+20+self.cam_x, y1*self.grid_pixels+20+self.cam_y, x2*self.grid_pixels+20+self.cam_x, y2*self.grid_pixels+20+self.cam_y, outline=OUTLINE_COLOR, width=2)
        if self.mode == "OUTLINE" and self.outline_start:
            x1, y1 = self.outline_start; x2, y2 = self.ghost_pos
            self.canvas.create_rectangle(x1*self.grid_pixels+20+self.cam_x, y1*self.grid_pixels+20+self.cam_y, x2*self.grid_pixels+20+self.cam_x, y2*self.grid_pixels+20+self.cam_y, outline="white", dash=(4,4))

        for t in self.traces: self.draw_trace(t, TRACE_COLOR)
        if self.current_trace: self.draw_trace({"pts": self.current_trace, "width": self.trace_width_mm}, "#00ffaa", dash=(2,2))
        
        for c in self.placed_components: self.draw_comp(c, False)
        
        for lbl in self.labels:
            lx, ly = (lbl["x"]*self.grid_pixels)+20+self.cam_x, (lbl["y"]*self.grid_pixels)+20+self.cam_y
            rot = lbl.get("rot", 0)
            try: self.canvas.create_text(lx, ly, text=lbl["text"], fill=TEXT_COLOR, font=("Courier", max(4, int(self.grid_pixels*0.4)), "bold"), anchor="w", angle=rot)
            except tk.TclError: self.canvas.create_text(lx, ly, text=lbl["text"], fill=TEXT_COLOR, font=("Courier", max(4, int(self.grid_pixels*0.4)), "bold"), anchor="w")
            
        if self.mode in ["MOVE", "ERASER"] and not self.moving_component and not getattr(self, 'moving_label', None):
            hl_color = "yellow" if self.mode == "MOVE" else "red"
            found_hl = False
            for c in self.placed_components:
                if self.is_cursor_on_pad(c, self.ghost_pos[0], self.ghost_pos[1]):
                    lib = self.library.get(c["name"], {})
                    bx1, by1, bx2, by2 = lib.get("body", [-0.5, -0.5, 0.5, 0.5])
                    corners = [(bx1, by1), (bx2, by1), (bx2, by2), (bx1, by2)]
                    rot_corners = []
                    for cx, cy in corners:
                        if c["rot"] == 90: rx, ry = -cy, cx
                        elif c["rot"] == 180: rx, ry = -cx, -cy
                        elif c["rot"] == 270: rx, ry = cy, -cx
                        else: rx, ry = cx, cy
                        rot_corners.append((rx, ry))
                        
                    min_x = min(pt[0] for pt in rot_corners); max_x = max(pt[0] for pt in rot_corners)
                    min_y = min(pt[1] for pt in rot_corners); max_y = max(pt[1] for pt in rot_corners)
                    
                    sx1 = ((c["x"] + min_x) * self.grid_pixels) + 20 + self.cam_x
                    sy1 = ((c["y"] + min_y) * self.grid_pixels) + 20 + self.cam_y
                    sx2 = ((c["x"] + max_x) * self.grid_pixels) + 20 + self.cam_x
                    sy2 = ((c["y"] + max_y) * self.grid_pixels) + 20 + self.cam_y
                    self.canvas.create_rectangle(sx1-4, sy1-4, sx2+4, sy2+4, outline=hl_color, width=2, dash=(2,2))
                    found_hl = True; break
            if not found_hl:
                for lbl in self.labels:
                    if lbl["x"] == self.ghost_pos[0] and lbl["y"] == self.ghost_pos[1]:
                        sx1 = (lbl["x"] * self.grid_pixels) + 20 + self.cam_x; sy1 = (lbl["y"] * self.grid_pixels) + 20 + self.cam_y
                        self.canvas.create_rectangle(sx1-4, sy1-10, sx1+30, sy1+10, outline=hl_color, width=2, dash=(2,2))
                        break

        sx, sy = (self.ghost_pos[0]*self.grid_pixels)+20+self.cam_x, (self.ghost_pos[1]*self.grid_pixels)+20+self.cam_y
        
        if self.mode == "PLACE": self.draw_comp({"name": self.comp_keys[self.current_comp_idx], "x": self.ghost_pos[0], "y": self.ghost_pos[1], "rot": self.rotation}, True)
        elif self.mode == "MOVE":
            if self.moving_component: 
                temp_c = {"name": self.moving_component["name"], 
                          "x": self.ghost_pos[0] + getattr(self, 'move_offset_x', 0), 
                          "y": self.ghost_pos[1] + getattr(self, 'move_offset_y', 0), 
                          "rot": self.rotation}
                self.draw_comp(temp_c, True)
            elif getattr(self, 'moving_label', None):
                try: self.canvas.create_text(sx, sy, text=self.moving_label["text"], fill=TEXT_COLOR, font=("Courier", max(4, int(self.grid_pixels*0.4)), "bold"), anchor="w", angle=self.rotation)
                except tk.TclError: self.canvas.create_text(sx, sy, text=self.moving_label["text"], fill=TEXT_COLOR, font=("Courier", max(4, int(self.grid_pixels*0.4)), "bold"), anchor="w")
            else: self.canvas.create_rectangle(sx-2, sy-2, sx+2, sy+2, outline="yellow", width=2)
        elif self.mode == "ROUTE":
            self.canvas.create_line(sx-5, sy, sx+5, sy, fill="white"); self.canvas.create_line(sx, sy-5, sx, sy+5, fill="white")
        elif self.mode == "ERASER":
            self.canvas.create_line(sx-8, sy-8, sx+8, sy+8, fill="red", width=2); self.canvas.create_line(sx-8, sy+8, sx+8, sy-8, fill="red", width=2)
        elif self.mode == "OUTLINE":
            self.canvas.create_line(sx-10, sy, sx+10, sy, fill=OUTLINE_COLOR); self.canvas.create_line(sx, sy-10, sx, sy+10, fill=OUTLINE_COLOR)
        elif self.mode == "TEXT":
            self.canvas.create_text(sx, sy-15, text="[ txt ]", fill=TEXT_COLOR, font=("Courier", 8))
            self.canvas.create_line(sx, sy-5, sx, sy+5, fill=TEXT_COLOR)
        elif self.mode == "RULER":
            self.canvas.create_line(sx-10, sy, sx+10, sy, fill="yellow"); self.canvas.create_line(sx, sy-10, sx, sy+10, fill="yellow")
            if self.ruler_start:
                rx, ry = (self.ruler_start[0]*self.grid_pixels)+20+self.cam_x, (self.ruler_start[1]*self.grid_pixels)+20+self.cam_y
                self.canvas.create_line(rx, ry, sx, sy, fill="yellow", dash=(2,2))
                dist_mm = math.hypot(self.ghost_pos[0] - self.ruler_start[0], self.ghost_pos[1] - self.ruler_start[1]) * GRID_MM
                self.canvas.create_text(sx+10, sy-10, text=f"{dist_mm:.2f} mm", fill="yellow", font=("Courier", 9, "bold"), anchor="sw")
        
        self.canvas.create_text(5, 5, text=f"{self.mode}|W:{self.trace_width_mm:.1f}mm|3D:F12", fill="cyan", anchor="nw", font=("Courier", 8))

        if self.menu_open:
            mx, my = w//2, h//2; mw, mh = 260, 240
            self.canvas.create_rectangle(mx-mw/2, my-mh/2, mx+mw/2, my+mh/2, fill=MENU_BG, outline=MENU_SEL, width=2)
            self.canvas.create_text(mx, my-mh/2+15, text=f"PÁGINA {self.menu_page+1}", fill="cyan", font=("Courier", 10, "bold"))
            self.canvas.create_text(mx, my-mh/2+30, text="(Aperte 'T' p/ Terminal)", fill="yellow", font=("Courier", 8))
            items = self.get_menu_items(); start_y = my - mh/2 + 45
            for i, (text, data) in enumerate(items):
                base_color = "#f0ad4e" if data in ["PAGE_PREV", "PAGE_NEXT"] else "white"
                color = MENU_HOVER if i == self.menu_hover_idx else base_color
                self.canvas.create_text(mx-mw/2+15, start_y + (i*18), text=text, fill=color, anchor="w", font=("Courier", 9))

    def draw_trace(self, trace_data, col, dash=None):
        if isinstance(trace_data, dict): pts = trace_data["pts"]; w_mm = trace_data["width"]
        else: pts = trace_data; w_mm = 0.8
        if len(pts)<2: return
        spts = []
        for wx, wy in pts: spts.extend([(wx*self.grid_pixels)+20+self.cam_x, (wy*self.grid_pixels)+20+self.cam_y])
        px_width = max(2, int((w_mm / 0.8) * (self.grid_pixels/20) * 4)) 
        self.canvas.create_line(spts, fill=col, width=px_width, capstyle=tk.ROUND, joinstyle=tk.ROUND, dash=dash)

    # --- PADS QUADRADOS NA TELA ---
    def draw_comp(self, d, g):
        try: lib = self.library[d["name"]]
        except: return
        for px, py in lib.get("pads", []):
            if d["rot"] == 90: rx, ry = -py, px
            elif d["rot"] == 180: rx, ry = -px, -py
            elif d["rot"] == 270: rx, ry = py, -px
            else: rx, ry = px, py
                
            sx, sy = ((d["x"]+rx)*self.grid_pixels)+20+self.cam_x, ((d["y"]+ry)*self.grid_pixels)+20+self.cam_y
            color = "white" if g else lib.get("cor", "white")
            
            pad_size = max(2, int(self.grid_pixels / 4))
            self.canvas.create_rectangle(sx - pad_size, sy - pad_size, sx + pad_size, sy + pad_size, fill=color, outline=BG_COLOR)
            if not g: 
                self.canvas.create_rectangle(sx - 1, sy - 1, sx + 1, sy + 1, fill="black", outline="")

    # --- SAVE / LOAD / EXPORT DUPLO ---
    def save_project(self, event=None):
        data = {"comps": self.placed_components, "traces": self.traces, "outline": self.board_outline, "labels": self.labels}
        f = filedialog.asksaveasfilename(defaultextension=".potato")
        if f:
            with open(f, "w") as file: json.dump(data, file)

    def load_project(self, event=None):
        f = filedialog.askopenfilename()
        if f:
            with open(f, "r") as file:
                data = json.load(file)
                self.save_state(); self.placed_components = data.get("comps", []); self.traces = data.get("traces", []); self.board_outline = data.get("outline", None); self.labels = data.get("labels", [])
                self.cam_x = 0; self.cam_y = 0 
                self.draw_scene()

    def export_svg_dialog(self, event=None):
        f = filedialog.asksaveasfilename(defaultextension=".svg")
        if f:
            base = f[:-4] if f.lower().endswith(".svg") else f
            self.generate_svg_trilhas(base + "_TRILHAS.svg")
            self.generate_svg_furacao(base + "_FURACAO.svg")
            messagebox.showinfo("Exportação", f"Gerados:\n{base}_TRILHAS.svg\n{base}_FURACAO.svg\n(Offset de Queima: +{KERF_OFFSET_MM}mm)")

    # --- EXPORTAÇÃO SVG COM PADS QUADRADOS ---
    def generate_svg_trilhas(self, filepath):
        svg = ['<?xml version="1.0" encoding="utf-8"?>', '<svg width="200mm" height="200mm" xmlns="http://www.w3.org/2000/svg">']
        svg.append('<g transform="scale(1, -1)">')
        
        if self.board_outline:
            x1, y1, x2, y2 = self.board_outline
            svg.append(f'<rect x="{x1*GRID_MM}" y="{y1*GRID_MM}" width="{(x2-x1)*GRID_MM}" height="{(y2-y1)*GRID_MM}" fill="none" stroke="black" stroke-width="0.1"/>')
            
        for t in self.traces:
            if isinstance(t, dict): pts = t["pts"]; w_mm = t["width"]
            else: pts = t; w_mm = 0.8
            d = f"M {pts[0][0]*GRID_MM} {pts[0][1]*GRID_MM}"
            for i in range(1, len(pts)): d += f" L {pts[i][0]*GRID_MM} {pts[i][1]*GRID_MM}"
            w_mm_export = w_mm + KERF_OFFSET_MM
            svg.append(f'<path d="{d}" stroke="black" stroke-width="{w_mm_export}" fill="none" stroke-linecap="square"/>')
            
        for c in self.placed_components:
            lib = self.library[c["name"]]
            for px, py in lib["pads"]:
                if c["rot"] == 90: rx, ry = -py, px
                elif c["rot"] == 180: rx, ry = -px, -py
                elif c["rot"] == 270: rx, ry = py, -px
                else: rx, ry = px, py
                    
                side_len = 2.0 + KERF_OFFSET_MM
                cx = (c["x"] + rx) * GRID_MM
                cy = (c["y"] + ry) * GRID_MM
                svg.append(f'<rect x="{cx - (side_len/2.0)}" y="{cy - (side_len/2.0)}" width="{side_len}" height="{side_len}" fill="black"/>')
                
        svg.append('</g>')
        svg.append('</svg>')
        with open(filepath, "w") as f: f.write("\n".join(svg))

    def generate_svg_furacao(self, filepath):
        svg = ['<?xml version="1.0" encoding="utf-8"?>', '<svg width="200mm" height="200mm" xmlns="http://www.w3.org/2000/svg">']
        if self.board_outline:
            x1, y1, x2, y2 = self.board_outline
            svg.append(f'<rect x="{x1*GRID_MM}" y="{y1*GRID_MM}" width="{(x2-x1)*GRID_MM}" height="{(y2-y1)*GRID_MM}" fill="none" stroke="red" stroke-width="0.1"/>')
            
        for c in self.placed_components:
            lib = self.library[c["name"]]
            for px, py in lib["pads"]:
                if c["rot"] == 90: rx, ry = -py, px
                elif c["rot"] == 180: rx, ry = -px, -py
                elif c["rot"] == 270: rx, ry = py, -px
                else: rx, ry = px, py
                    
                svg.append(f'<circle cx="{(c["x"]+rx)*GRID_MM}" cy="{(c["y"]+ry)*GRID_MM}" r="0.3" fill="none" stroke="red" stroke-width="0.1"/>')
                
        for lbl in self.labels:
            lx, ly = lbl["x"]*GRID_MM, lbl["y"]*GRID_MM
            rot = lbl.get("rot", 0)
            svg.append(f'<text x="{lx}" y="{ly}" fill="black" font-family="Courier" font-size="2" transform="rotate({-rot} {lx} {ly})">{lbl["text"]}</text>')
            
        svg.append('</svg>')
        with open(filepath, "w") as f: f.write("\n".join(svg))

    def save_state(self):
        self.undo_stack.append({"comps": copy.deepcopy(self.placed_components), "traces": copy.deepcopy(self.traces), "outline": copy.deepcopy(self.board_outline), "labels": copy.deepcopy(self.labels)})
        if len(self.undo_stack) > 30: self.undo_stack.pop(0)

    def undo(self, event=None):
        if len(self.undo_stack) > 1:
            self.undo_stack.pop(); st = self.undo_stack[-1]
            self.placed_components = copy.deepcopy(st["comps"]); self.traces = copy.deepcopy(st["traces"])
            self.board_outline = copy.deepcopy(st["outline"]); self.labels = copy.deepcopy(st.get("labels", []))
            self.draw_scene()

if __name__ == "__main__":
    root = tk.Tk(); app = PotatoCad(root); root.mainloop()
