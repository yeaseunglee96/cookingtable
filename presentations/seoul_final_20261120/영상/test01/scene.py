"""시험 영상 01: 앱 터치 -> 전선 -> 서버 -> AI 판독 -> 라벨이 붙음 (10초, 30fps)

실행: blender -b -P scene.py -- [--still N ...] [--anim] [--low]
결과: frames/####.png  (mp4는 ffmpeg로 묶음)
"""
import bpy, math, sys, random
from pathlib import Path
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent.parent / "assets"
FONT = "C:/Windows/Fonts/malgunbd.ttf"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
LOW = "--low" in argv
FPS, END = 30, 300
random.seed(7)

# ---------- 기본 ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 1, END
sc.render.fps = FPS
sc.render.resolution_x, sc.render.resolution_y = (1280, 720) if LOW else (1920, 1080)
for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
    try:
        sc.render.engine = eng
        break
    except TypeError:
        pass
try:
    sc.eevee.taa_render_samples = 32 if LOW else 64
except Exception:
    pass
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast" if False else "None"

# 색
NAVY = (0.010, 0.016, 0.032, 1)
AMBER = (1.0, 0.55, 0.16, 1)
ICE = (0.70, 0.86, 1.0, 1)

world = bpy.data.worlds.new("W")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = NAVY
bg.inputs[1].default_value = 1.0


def mat_basic(name, color, rough=0.5, metal=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = color
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    if emit:
        p.inputs["Emission Color"].default_value = emit
        p.inputs["Emission Strength"].default_value = strength
    return m


def mat_emit(name, color, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[0].default_value = color
    e.inputs[1].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    return m, e


def mat_image(name, path, strength=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(str(path))
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs[1].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(t.outputs[0], e.inputs[0])
    nt.links.new(e.outputs[0], o.inputs[0])
    return m, e


def key(obj_or_sock, attr, frame, value):
    setattr(obj_or_sock, attr, value)
    obj_or_sock.keyframe_insert(attr, frame=frame)


def sock_key(sock, frame, value):
    sock.default_value = value
    sock.keyframe_insert("default_value", frame=frame)


def text(body, loc, size=0.3, color=ICE, strength=2.0, align="CENTER", rot=(math.radians(90), 0, 0)):
    bpy.ops.object.text_add(location=loc, rotation=rot)
    t = bpy.context.object
    t.data.body = body
    t.data.font = bpy.data.fonts.load(FONT, check_existing=True)
    t.data.size = size
    t.data.align_x = align
    t.data.align_y = "CENTER"
    m, e = mat_emit("txt_" + body[:6], color, strength)
    t.data.materials.append(m)
    return t, e


# ---------- 바닥 ----------
bpy.ops.mesh.primitive_plane_add(size=200, location=(10, 0, 0))
floor = bpy.context.object
floor.data.materials.append(mat_basic("floor", (0.012, 0.018, 0.03, 1), rough=0.22, metal=0.6))

# 바닥 격자선(얇은 빛 선)
gm, _ = mat_emit("grid", (0.25, 0.35, 0.55, 1), 0.25)
for i in range(-6, 36):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(i * 1.0, 0, 0.002))
    g = bpy.context.object
    g.scale = (0.004, 30, 0.001)
    g.data.materials.append(gm)

# ---------- 휴대폰 (x=0) ----------
PH = Vector((0, 0, 1.15))
bpy.ops.mesh.primitive_cube_add(size=1, location=PH)
phone = bpy.context.object
phone.scale = (0.78, 0.06, 1.6)
bev = phone.modifiers.new("b", "BEVEL")
bev.width, bev.segments = 0.08, 6
phone.data.materials.append(mat_basic("phone", (0.02, 0.02, 0.025, 1), rough=0.25, metal=0.8))
bpy.ops.mesh.primitive_plane_add(size=1, location=PH + Vector((0, -0.032, 0)), rotation=(math.radians(90), 0, 0))
screen = bpy.context.object
screen.scale = (0.72, 1.52 * 0.72 / 0.72 * 0.95, 1)
screen.scale = (0.72, 1.14, 1)
scr_m, scr_e = mat_image("screen", ASSETS / "app/v2/analyze.jpg", 1.0)
screen.data.materials.append(scr_m)
sock_key(scr_e.inputs[1], 30, 1.0)
sock_key(scr_e.inputs[1], 33, 1.8)
sock_key(scr_e.inputs[1], 45, 1.0)

# 터치 링
TAP = PH + Vector((0, -0.04, -0.45))
bpy.ops.mesh.primitive_torus_add(major_radius=0.06, minor_radius=0.006, location=TAP, rotation=(math.radians(90), 0, 0))
ring = bpy.context.object
ring_m, ring_e = mat_emit("ring", AMBER, 0.0)
ring.data.materials.append(ring_m)
key(ring, "scale", 30, (0.2, 0.2, 0.2))
key(ring, "scale", 48, (2.6, 2.6, 2.6))
sock_key(ring_e.inputs[1], 29, 0.0)
sock_key(ring_e.inputs[1], 31, 30.0)
sock_key(ring_e.inputs[1], 48, 0.0)

# ---------- 경로(전선) ----------
def wire(name, pts):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    cu.bevel_depth = 0.018
    cu.bevel_resolution = 4
    ob = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(ob)
    wm, we = mat_emit(name + "_m", (0.2, 0.3, 0.5, 1), 0.6)
    cu.materials.append(wm)
    return ob, we


SRV = Vector((7.0, 0.6, 0))
AI = Vector((13.0, 0.2, 1.7))
STRIP_X0 = 17.0
w1, w1e = wire("w1", [PH + Vector((0, 0.0, -0.82)), Vector((0.15, 0.05, 0.05)), Vector((3.5, 0.4, 0.03)), Vector((6.2, 0.6, 0.05)), SRV + Vector((-0.65, 0, 0.9))])
w2, w2e = wire("w2", [SRV + Vector((0.65, 0, 1.6)), Vector((9.5, 0.4, 2.3)), Vector((11.6, 0.25, 2.0)), AI + Vector((-0.75, 0, 0))])
w3, w3e = wire("w3", [AI + Vector((0.75, 0, 0)), Vector((14.8, 0.1, 1.9)), Vector((16.2, 0.0, 2.5)), Vector((STRIP_X0 - 0.2, -0.05, 2.55))])

pm, pe = mat_emit("pulse", AMBER, 60.0)


def pulse(curve, f0, f1, n=7):
    """빛 알갱이와 꼬리"""
    for k in range(n):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.07 * (1 - k * 0.12), location=(0, 0, 0), segments=16, ring_count=8)
        s = bpy.context.object
        s.data.materials.append(pm)
        c = s.constraints.new("FOLLOW_PATH")
        c.target = curve
        c.use_fixed_location = True
        lag = k * 1.2
        c.offset_factor = 0.0
        c.keyframe_insert("offset_factor", frame=f0 + lag)
        c.offset_factor = 1.0
        c.keyframe_insert("offset_factor", frame=f1 + lag)
        # 구간 밖에서는 숨김
        for fr, hide in ((1, True), (f0 + lag - 1, True), (f0 + lag, False), (f1 + lag, False), (f1 + lag + 1, True)):
            s.hide_render = hide
            s.keyframe_insert("hide_render", frame=fr)
            s.hide_viewport = hide
            s.keyframe_insert("hide_viewport", frame=fr)


pulse(w1, 40, 94)
pulse(w2, 150, 186)
pulse(w3, 214, 236)
# 지나간 전선이 은은하게 밝아짐
for we, f in ((w1e, 92), (w2e, 186), (w3e, 236)):
    sock_key(we.inputs[1], f - 30, 0.6)
    sock_key(we.inputs[1], f, 3.0)
    sock_key(we.inputs[0], f - 30, (0.2, 0.3, 0.5, 1))
    sock_key(we.inputs[0], f, (1.0, 0.6, 0.25, 1))

# ---------- 서버 (x=7) ----------
rack_m = mat_basic("rack", (0.03, 0.035, 0.045, 1), rough=0.35, metal=0.7)
for dx in (-0.0,):
    bpy.ops.mesh.primitive_cube_add(size=1, location=SRV + Vector((dx, 0, 1.25)))
    r = bpy.context.object
    r.scale = (1.3, 1.0, 2.5)
    b = r.modifiers.new("b", "BEVEL")
    b.width, b.segments = 0.03, 3
    r.data.materials.append(rack_m)
leds = []
for row in range(9):
    for col in range(4):
        bpy.ops.mesh.primitive_cube_add(size=1, location=SRV + Vector((-0.42 + col * 0.28, -0.51, 0.35 + row * 0.24)))
        l = bpy.context.object
        l.scale = (0.18, 0.01, 0.035)
        m, e = mat_emit(f"led{row}{col}", ICE, 0.3)
        l.data.materials.append(m)
        leds.append(e)
for e in leds:
    sock_key(e.inputs[1], 90, 0.3)
    f = 92
    while f < 150:
        sock_key(e.inputs[1], f, random.choice((0.2, 6.0, 12.0)))
        f += random.randint(2, 5)
    sock_key(e.inputs[1], 152, 1.0)
t_srv, _ = text("서버", SRV + Vector((0, -0.6, 2.85)), size=0.34, strength=3.0)

# ---------- AI 판독 (x=13) ----------
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.75, location=AI)
core = bpy.context.object
wf = core.modifiers.new("w", "WIREFRAME")
wf.thickness = 0.018
core_m, core_e = mat_emit("core", ICE, 2.0)
core.data.materials.append(core_m)
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.32, location=AI)
inner = bpy.context.object
in_m, in_e = mat_emit("inner", AMBER, 0.5)
inner.data.materials.append(in_m)
key(core, "rotation_euler", 1, (0, 0, 0))
key(core, "rotation_euler", END, (math.radians(40), math.radians(25), math.radians(420)))
sock_key(in_e.inputs[1], 184, 0.5)
sock_key(in_e.inputs[1], 190, 40.0)
sock_key(in_e.inputs[1], 214, 8.0)
key(inner, "scale", 184, (1, 1, 1))
key(inner, "scale", 192, (1.35, 1.35, 1.35))
key(inner, "scale", 214, (1.0, 1.0, 1.0))
t_ai, _ = text("AI 판독", AI + Vector((0, -0.2, -1.15)), size=0.3, strength=3.0)

# ---------- 라벨 띠 (x=17~) ----------
STEPS = ["기름 두르기", "양파 볶기", "베이컨·버섯", "함께 볶기", "토마토소스", "면 넣고 섞기", "완성"]
LCOL = [(0.95, 0.55, 0.2, 1), (0.55, 0.75, 1.0, 1)]
FW, FH, GAP = 1.6, 0.9, 0.12
Z = 2.55
for i, name in enumerate(STEPS):
    x = STRIP_X0 + FW / 2 + i * (FW + GAP)
    bpy.ops.mesh.primitive_plane_add(size=1, location=(x, 0, Z), rotation=(math.radians(90), 0, 0))
    fr = bpy.context.object
    fr.scale = (FW, FH, 1)
    fm, fe = mat_image(f"fr{i}", ASSETS / f"frames/step{i+1}.jpg", 0.0)
    fr.data.materials.append(fm)
    fa = 228 + i * 6  # 프레임 등장
    sock_key(fe.inputs[1], 1, 0.0)
    sock_key(fe.inputs[1], fa, 0.0)
    sock_key(fe.inputs[1], fa + 6, 1.0)
    # 라벨 막대
    la = 246 + i * 6
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, -0.02, Z - FH / 2 - 0.16))
    bar = bpy.context.object
    bar.scale = (FW, 0.02, 0.2)
    bm, be = mat_emit(f"bar{i}", LCOL[i % 2], 0.0)
    bar.data.materials.append(bm)
    sock_key(be.inputs[1], 1, 0.0)
    sock_key(be.inputs[1], la, 0.0)
    sock_key(be.inputs[1], la + 4, 4.0)
    sock_key(be.inputs[1], la + 14, 1.6)
    key(bar, "scale", la, (0.0, 0.02, 0.2))
    key(bar, "scale", la + 6, (FW, 0.02, 0.2))
    t, te = text(name, (x, -0.06, Z - FH / 2 - 0.16), size=0.16, color=(0.02, 0.03, 0.06, 1), strength=0.0)
    t.data.materials[0].node_tree.nodes["Emission"].inputs[0].default_value = (0.02, 0.03, 0.06, 1)
    key(t, "scale", 1, (0, 0, 0))
    key(t, "scale", la + 3, (0, 0, 0))
    key(t, "scale", la + 7, (1, 1, 1))
    # 단계 번호
    tn, _ = text(f"{i+1:02d}", (x - FW / 2 + 0.12, -0.03, Z + FH / 2 + 0.12), size=0.11, align="LEFT", strength=2.0)
    key(tn, "scale", 1, (0, 0, 0))
    key(tn, "scale", la, (0, 0, 0))
    key(tn, "scale", la + 4, (1, 1, 1))
t_lb, _ = text("자동 라벨링", (STRIP_X0 + 3.5 * (FW + GAP), -0.03, Z + FH / 2 + 0.55), size=0.3, strength=3.0)
key(t_lb, "scale", 1, (0, 0, 0))
key(t_lb, "scale", 238, (0, 0, 0))
key(t_lb, "scale", 246, (1, 1, 1))

# ---------- 조명 ----------
bpy.ops.object.light_add(type="AREA", location=(8, -6, 7))
L = bpy.context.object
L.data.energy = 900
L.data.size = 12
L.data.color = (0.75, 0.82, 1.0)
L.rotation_euler = (math.radians(50), 0, 0)

# ---------- 카메라 ----------
bpy.ops.object.empty_add(location=PH)
aim = bpy.context.object
bpy.ops.object.camera_add(location=(0, -3, 1.2))
cam = bpy.context.object
sc.camera = cam
cam.data.lens = 35
cam.data.dof.use_dof = True
cam.data.dof.focus_object = aim
cam.data.dof.aperture_fstop = 2.8
tc = cam.constraints.new("TRACK_TO")
tc.target = aim
tc.track_axis, tc.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"

STRIP_MID = Vector((STRIP_X0 + 3.5 * (FW + GAP), 0, Z - 0.1))
shots = [  # (프레임, 카메라 위치, 바라보는 곳)
    (1,   Vector((0.5, -4.6, 1.35)), PH + Vector((0, 0, 0.0))),
    (30,  Vector((0.3, -4.0, 1.2)),  PH + Vector((0, 0, -0.1))),
    (60,  Vector((1.2, -5.5, 1.6)),  Vector((2.5, 0.3, 0.4))),
    (100, Vector((5.0, -5.8, 2.2)),  SRV + Vector((0, 0, 1.3))),
    (148, Vector((6.6, -4.6, 1.9)),  SRV + Vector((0, 0, 1.4))),
    (190, Vector((11.0, -4.6, 2.2)), AI),
    (214, Vector((12.4, -3.6, 1.9)), AI),
    (250, Vector((STRIP_MID.x - 2.5, -10.5, 3.3)), STRIP_MID),
    (300, Vector((STRIP_MID.x, -12.6, 3.0)), STRIP_MID),
]
for f, cl, al in shots:
    key(cam, "location", f, cl)
    key(aim, "location", f, al)
for ob in (cam, aim):
    for fc in ob.animation_data.action.fcurves if hasattr(ob.animation_data.action, "fcurves") else []:
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.easing = "EASE_IN_OUT"

# ---------- 합성: 빛 번짐(glare) ----------
def setup_glare():
    try:
        ng = bpy.data.node_groups.new("comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        rl = ng.nodes.new("CompositorNodeRLayers")
        gl = ng.nodes.new("CompositorNodeGlare")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        out = ng.nodes.new("NodeGroupOutput")
        for nm, val in (("Type", "Bloom"), ("Quality", "High"), ("Threshold", 0.8), ("Strength", 0.6), ("Size", 0.6)):
            if nm in gl.inputs:
                try:
                    gl.inputs[nm].default_value = val
                except Exception as ex:
                    print("glare input", nm, ex)
        if hasattr(gl, "glare_type"):
            gl.glare_type = "BLOOM"
        ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
        ng.links.new(gl.outputs["Image"], out.inputs[0])
        print("GLARE ok (5.x)", [s.name for s in gl.inputs])
    except Exception as ex:
        print("GLARE skipped:", ex)


setup_glare()

sc.render.image_settings.file_format = "PNG"
sc.render.filepath = str(HERE / "frames") + "/"
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "scene.blend"))

if "--still" in argv:
    i = argv.index("--still") + 1
    while i < len(argv) and argv[i].isdigit():
        f = int(argv[i])
        sc.frame_set(f)
        sc.render.filepath = str(HERE / "stills" / f"f{f:03d}.png")
        bpy.ops.render.render(write_still=True)
        i += 1
if "--anim" in argv:
    bpy.ops.render.render(animation=True)
