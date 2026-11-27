from ursina import *
import json
import math
import sys

class NakedViewer(Entity):
    def __init__(self, filepath, **kwargs):
        super().__init__(**kwargs)
        self.filepath = filepath
        self.library = self.load_library()
        self.data = self.load_data()
        
        self.cx = 0
        self.cy = 0
        self.board_w = 10
        self.board_h = 10
        
        outline = self.data.get("outline", [0, 0, 10, 10])
        if outline:
            self.cx = (outline[0] + outline[2]) / 2.0
            self.cy = (outline[1] + outline[3]) / 2.0
            self.board_w = outline[2] - outline[0]
            self.board_h = outline[3] - outline[1]
        
        self.build_scene()

    def load_library(self):
        try:
            with open("library.json", "r") as f: return json.load(f)
        except: return {}

    def load_data(self):
        try:
            with open(self.filepath, "r") as f: return json.load(f)
        except: return {}

    def norm(self, x, y):
        return (x - self.cx, self.cy - y)

    def draw_trace(self, x1, y1, x2, y2, w_mm, z_pos, col_hex):
        ux1, uz1 = self.norm(x1, y1)
        ux2, uz2 = self.norm(x2, y2)
        
        mid_x = (ux1 + ux2) / 2.0
        mid_z = (uz1 + uz2) / 2.0
        
        dx = ux2 - ux1
        dz = uz2 - uz1
        length = math.hypot(dx, dz)
        angle = math.degrees(math.atan2(dz, dx))
        
        thickness = max(0.1, (w_mm / 0.8) * 0.15)
        
        Entity(parent=self, model='cube', position=(mid_x, z_pos, mid_z), 
               scale=(length, 0.05, thickness), rotation_y=-angle, 
               color=color.hex(col_hex), collider=None)

    def create_cyber_cylinder(self, parent_ent, radius, height, pos, col):
        # Cria um cilindro indestrutível cruzando 3 cubos. Funciona em qualquer S.O!
        base = Entity(parent=parent_ent, position=pos)
        Entity(parent=base, model='cube', scale=(radius*2, height, radius*2), color=col)
        Entity(parent=base, model='cube', scale=(radius*2, height, radius*2), rotation_y=30, color=col)
        Entity(parent=base, model='cube', scale=(radius*2, height, radius*2), rotation_y=60, color=col)
        return base

    def build_scene(self):
        # 1. Placa Base
        Entity(parent=self, model='cube', position=(0, -0.25, 0), 
               scale=(self.board_w, 0.5, self.board_h), 
               color=color.hex('#d2a679'))

        # 2. Trilhas
        for t in self.data.get("traces", []):
            if isinstance(t, dict): pts, w_mm = t["pts"], t["width"]
            else: pts, w_mm = t, 0.8
            for i in range(len(pts)-1):
                self.draw_trace(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], w_mm, -0.52, "#cc7722")

        # 3. Componentes
        for c in self.data.get("comps", []):
            lib = self.library.get(c["name"], {})
            px, pz = self.norm(c["x"], c["y"])
            rot = c.get("rot", 0)
            
            shape = lib.get("shape", "box")
            h_z = lib.get("h_z", 1.0)
            col = color.hex(lib.get("cor", "#999999"))
            body = lib.get("body", [-0.5, -0.5, 0.5, 0.5])
            
            bw = body[2] - body[0]
            bd = body[3] - body[1]
            mid_x = (body[0] + body[2]) / 2.0
            mid_z = -(body[1] + body[3]) / 2.0

            comp = Entity(parent=self, position=(px, 0, pz), rotation_y=rot)

            if shape == "cylinder":
                r = bw / 2.0 if bw > 0 else 0.4
                # Usa o nosso cilindro indestrutível (o centro do cubo é na metade da altura)
                self.create_cyber_cylinder(comp, r, h_z, (mid_x, h_z/2.0, mid_z), col)
                for pad_x, pad_y in lib.get("pads", []):
                    Entity(parent=comp, model='cube', scale=(0.2, 1.5, 0.2), position=(pad_x, -0.2, -pad_y), color=color.hex('#cccccc'))
                
            elif shape == "button":
                Entity(parent=comp, model='cube', scale=(bw, h_z*0.5, bd), position=(mid_x, h_z*0.25, mid_z), color=col)
                # O topo do botão também ganha o cilindro indestrutível
                self.create_cyber_cylinder(comp, 0.6, h_z*0.5, (mid_x, h_z*0.75, mid_z), color.hex('#222222'))
                for pad_x, pad_y in lib.get("pads", []):
                    Entity(parent=comp, model='cube', scale=(0.2, 1.5, 0.2), position=(pad_x, -0.2, -pad_y), color=color.hex('#cccccc'))
                
            elif shape == "header":
                Entity(parent=comp, model='cube', scale=(bw, 0.3, bd), position=(mid_x, 0.15, mid_z), color=color.hex('#333333'))
                for pad_x, pad_y in lib.get("pads", []):
                    Entity(parent=comp, model='cube', scale=(0.2, h_z+1.0, 0.2), position=(pad_x, (h_z-1.0)/2, -pad_y), color=color.hex('#cccccc'))
                    
            elif shape == "ic":
                Entity(parent=comp, model='cube', scale=(bw, h_z, bd), position=(mid_x, h_z/2 + 0.1, mid_z), color=color.hex('#222222'))
                for pad_x, pad_y in lib.get("pads", []):
                    Entity(parent=comp, model='cube', scale=(0.2, 1.5, 0.2), position=(pad_x, -0.2, -pad_y), color=color.hex('#cccccc'))
                    
            elif shape == "resistor":
                Entity(parent=comp, model='cube', scale=(bw-1.0, h_z, bd), position=(mid_x, 0.3 + h_z/2, mid_z), color=col)
                Entity(parent=comp, model='cube', scale=(1.0, 0.2, 0.2), position=(mid_x - bw/2 + 0.5, 0.3, mid_z), color=color.hex('#cccccc'))
                Entity(parent=comp, model='cube', scale=(1.0, 0.2, 0.2), position=(mid_x + bw/2 - 0.5, 0.3, mid_z), color=color.hex('#cccccc'))
                for pad_x, pad_y in lib.get("pads", []):
                    Entity(parent=comp, model='cube', scale=(0.2, 1.5, 0.2), position=(pad_x, -0.2, -pad_y), color=color.hex('#cccccc'))
                    
            else:
                Entity(parent=comp, model='cube', scale=(bw, h_z, bd), position=(mid_x, h_z/2, mid_z), color=col)
                for pad_x, pad_y in lib.get("pads", []):
                    Entity(parent=comp, model='cube', scale=(0.2, 1.5, 0.2), position=(pad_x, -0.2, -pad_y), color=color.hex('#cccccc'))

        # 4. Textos (Silkscreen)
        for lbl in self.data.get("labels", []):
            px, pz = self.norm(lbl["x"], lbl["y"])
            rot = lbl.get("rot", 0)
            is_mirrored = lbl.get("mirror", False)
            
            text_len = len(lbl.get("text", ""))
            w = text_len * 0.2 
            
            z_pos = -0.52 if is_mirrored else 0.02
            col = '#ff00ff' if is_mirrored else '#00ffff'
            
            lbl_ent = Entity(parent=self, position=(px, z_pos, pz), rotation_y=rot)
            Entity(parent=lbl_ent, model='cube', position=(w/2, 0, 0), scale=(w, 0.05, 0.4), color=color.hex(col))

app = Ursina(title="NakedViewer 3D - Ursina GPU Engine", size=(480, 320))

window.color = color.hex('#0f0f14')
window.borderless = False 
window.exit_button.visible = False
window.fps_counter.enabled = True

filepath = sys.argv[1] if len(sys.argv) > 1 else ""
viewer = NakedViewer(filepath)

DirectionalLight(y=2, z=3, shadows=True, rotation=(45, -45, 45))
AmbientLight(color=color.rgba(100, 100, 100, 255))

ed_cam = EditorCamera()
ed_cam.rotation_x = 90

Text(text="NAKED VIEWER 3D | URSINA GPU ENGINE", position=(-0.85, 0.45), color=color.hex('#d2a679'), scale=1.5)
Text(text="Teclas: Setas(Girar), +/- (Zoom) | Mouse: Órbita/Pan | F11: Tela Cheia", position=(-0.85, 0.40), color=color.white)

def update():
    rot_speed = 100 * time.dt
    zoom_speed = 20 * time.dt
    
    if held_keys['left arrow']: viewer.rotation_y -= rot_speed
    if held_keys['right arrow']: viewer.rotation_y += rot_speed
    if held_keys['up arrow']: viewer.rotation_x -= rot_speed
    if held_keys['down arrow']: viewer.rotation_x += rot_speed
    
    if held_keys['+'] or held_keys['='] or held_keys['.']: camera.position += camera.forward * zoom_speed
    if held_keys['-'] or held_keys[',']: camera.position -= camera.forward * zoom_speed

def input(key):
    if key == 'f11': window.fullscreen = not window.fullscreen

app.run()
