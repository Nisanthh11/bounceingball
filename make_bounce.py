"""
Bouncing Ball Animation (3D) - Squash & Stretch
Works on Blender 4.2 to 5.x.  Run:
  blender.exe --background --python make_bounce.py
Output goes to OUT_DIR (default C:\\Blender\\Task2).
"""
import bpy
import math
import os

# ------------------------------------------------------------------ settings
OUT_DIR = r"C:\Blender\Task2"
BLEND = os.path.join(OUT_DIR, "bouncing_ball.blend")
STILL = os.path.join(OUT_DIR, "render.png")
STILL_FRAME = 19           # first impact = strongest squash
VIDEO = os.path.join(OUT_DIR, "bouncing_ball.mp4")
RENDER_VIDEO = True        # set False to skip the video

FPS = 24
FRAME_START, FRAME_END = 1, 120
RADIUS = 0.5               # ball radius (metres)
DROP_HEIGHT = 3.0          # height of first drop above the ground
CONTACT_FRAMES = [19, 48, 71, 87, 96]   # frames where the ball touches the ground
X_START, X_END = -5.0, 4.5              # travel across the scene
MAX_STRETCH = 0.35         # stretch along Z at top speed (0.35 = +35%)
MAX_SQUASH = 0.45          # squash along Z at hardest impact (0.45 = -45%)
SQUASH_WINDOW = 2.5        # frames each side of a contact that are squashed

os.makedirs(OUT_DIR, exist_ok=True)

# ------------------------------------------------------------------ fresh scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start, scene.frame_end = FRAME_START, FRAME_END


def link(ob):
    scene.collection.objects.link(ob)
    return ob


# ------------------------------------------------------------------ world
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.62, 0.78, 0.92, 1.0)
bg.inputs[1].default_value = 0.8

# ------------------------------------------------------------------ materials
def principled(mat):
    mat.use_nodes = True
    return mat.node_tree.nodes["Principled BSDF"]


# ball: red/white checker so you can see it rotating (like the tutorial ball)
ball_mat = bpy.data.materials.new("Ball")
bsdf = principled(ball_mat)
nt = ball_mat.node_tree
coord = nt.nodes.new("ShaderNodeTexCoord")
checker = nt.nodes.new("ShaderNodeTexChecker")
checker.inputs["Scale"].default_value = 6.0
checker.inputs["Color1"].default_value = (0.90, 0.10, 0.10, 1.0)
checker.inputs["Color2"].default_value = (0.98, 0.98, 0.98, 1.0)
nt.links.new(coord.outputs["Object"], checker.inputs["Vector"])
nt.links.new(checker.outputs["Color"], bsdf.inputs["Base Color"])
bsdf.inputs["Roughness"].default_value = 0.35

ground_mat = bpy.data.materials.new("Ground")
g = principled(ground_mat)
g.inputs["Base Color"].default_value = (0.42, 0.55, 0.36, 1.0)
g.inputs["Roughness"].default_value = 0.9

# ------------------------------------------------------------------ ground
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, 0))
ground = bpy.context.active_object
ground.name = "Ground"
ground.data.materials.append(ground_mat)

# ------------------------------------------------------------------ ball
# "Ball_Control" (empty) carries location + squash/stretch in WORLD axes.
# The sphere is its child and only rolls, so squash always stays vertical.
control = bpy.data.objects.new("Ball_Control", None)
control.empty_display_type = 'SPHERE'
control.empty_display_size = RADIUS
link(control)

bpy.ops.mesh.primitive_uv_sphere_add(radius=RADIUS, segments=48, ring_count=24,
                                     location=(0, 0, 0))
ball = bpy.context.active_object
ball.name = "Ball"
bpy.ops.object.shade_smooth()
ball.data.materials.append(ball_mat)
ball.parent = control
ball.rotation_mode = 'XYZ'

# ------------------------------------------------------------------ motion maths
def ball_state(f):
    """Return (x, z, sx, sy, sz, roll) for frame f."""
    # horizontal travel, eases to a stop at the end
    u = (f - FRAME_START) / float(FRAME_END - FRAME_START)
    x = X_START + (X_END - X_START) * (1.0 - (1.0 - u) ** 1.8)

    # vertical motion (parabolas between contacts)
    c0 = FRAME_START
    first_fall = CONTACT_FRAMES[0] - c0
    g_per_frame = 2.0 * DROP_HEIGHT / (first_fall ** 2)   # gravity in units/frame^2
    v_max = g_per_frame * first_fall                      # impact speed of first drop

    if f <= CONTACT_FRAMES[0]:
        uu = (f - c0) / float(first_fall)
        h = DROP_HEIGHT * (1.0 - uu * uu)
        vz = -2.0 * DROP_HEIGHT * uu / first_fall
    elif f >= CONTACT_FRAMES[-1]:
        h, vz = 0.0, 0.0
    else:
        h, vz = 0.0, 0.0
        for a, b in zip(CONTACT_FRAMES[:-1], CONTACT_FRAMES[1:]):
            if a <= f <= b:
                T = float(b - a)
                apex = g_per_frame * T * T / 8.0
                p = (f - a) / T
                h = 4.0 * apex * p * (1.0 - p)
                vz = 4.0 * apex * (1.0 - 2.0 * p) / T
                break

    # stretch: grows with speed while in the air
    stretch = MAX_STRETCH * min(1.0, abs(vz) / v_max)

    # squash: a short window around every contact
    w, q = 0.0, 0.0
    for c in CONTACT_FRAMES:
        d = abs(f - c)
        if d < SQUASH_WINDOW:
            wi = 1.0 - d / SQUASH_WINDOW
            # impact strength = speed arriving at / leaving this contact
            if c == CONTACT_FRAMES[-1]:
                impact = 0.2
            else:
                i = CONTACT_FRAMES.index(c)
                T = CONTACT_FRAMES[i + 1] - c
                impact = g_per_frame * T / 2.0 / v_max
            qi = max(0.12, MAX_SQUASH * min(1.0, impact))
            if wi > w:
                w, q = wi, qi

    sz = (1.0 + stretch * (1.0 - w)) * (1.0 - q * w)
    sxy = 1.0 / math.sqrt(sz)                 # keep volume constant

    z = RADIUS + h
    z = max(z, RADIUS * sz)                   # bottom of ball never goes below ground
    if w > 0.999 or f >= CONTACT_FRAMES[-1]:
        z = RADIUS * sz                       # resting on the ground

    roll = x / RADIUS                         # rolling without slipping
    return x, z, sxy, sxy, sz, roll


# ------------------------------------------------------------------ keyframes
# linear interpolation: every frame is keyed so the parabola is exact
try:
    bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'
except Exception:
    pass

for f in range(FRAME_START, FRAME_END + 1):
    x, z, sx, sy, sz, roll = ball_state(f)
    control.location = (x, 0.0, z)
    control.scale = (sx, sy, sz)
    ball.rotation_euler = (0.0, roll, 0.0)
    control.keyframe_insert("location", frame=f)
    control.keyframe_insert("scale", frame=f)
    ball.keyframe_insert("rotation_euler", frame=f)


def iter_fcurves(idb):
    """F-curves of an object's action on both old and new (5.x) action APIs."""
    ad = idb.animation_data
    if not ad or not ad.action:
        return
    act = ad.action
    if hasattr(act, "fcurves"):
        for fc in act.fcurves:
            yield fc
    else:
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    for fc in cb.fcurves:
                        yield fc


for idb in (control, ball):
    try:
        for fc in iter_fcurves(idb):
            for kp in fc.keyframe_points:
                kp.interpolation = 'LINEAR'
    except Exception as e:
        print("Could not force linear interpolation:", e)

# ------------------------------------------------------------------ camera + light
target = link(bpy.data.objects.new("Camera_Target", None))
target.location = (-0.3, 0, 1.9)

cam_data = bpy.data.cameras.new("Camera")
cam_data.lens = 35
cam = link(bpy.data.objects.new("Camera", cam_data))
cam.location = (2.0, -11.0, 3.0)
track = cam.constraints.new('TRACK_TO')
track.target = target
track.track_axis = 'TRACK_NEGATIVE_Z'
track.up_axis = 'UP_Y'
scene.camera = cam

sun_data = bpy.data.lights.new("Sun", 'SUN')
sun_data.energy = 2.2
sun_data.angle = math.radians(4)         # soft-ish shadow
sun = link(bpy.data.objects.new("Sun", sun_data))
sun.rotation_euler = (math.radians(55), math.radians(10), math.radians(35))

# ------------------------------------------------------------------ render settings
for engine in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
    try:
        scene.render.engine = engine
        break
    except TypeError:
        continue
try:
    scene.eevee.taa_render_samples = 48
except Exception:
    pass
scene.view_settings.view_transform = 'Standard'
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100

scene.frame_set(FRAME_START)
bpy.ops.wm.save_as_mainfile(filepath=BLEND)

# ------------------------------------------------------------------ render still
scene.frame_set(STILL_FRAME)
img = scene.render.image_settings
if hasattr(img, "media_type"):
    img.media_type = 'IMAGE'
img.file_format = 'PNG'
scene.render.filepath = STILL
bpy.ops.render.render(write_still=True)

# ------------------------------------------------------------------ render video
if RENDER_VIDEO:
    if hasattr(img, "media_type"):          # Blender 5.x
        img.media_type = 'VIDEO'
    img.file_format = 'FFMPEG'
    scene.render.ffmpeg.format = 'MPEG4'
    scene.render.ffmpeg.codec = 'H264'
    scene.render.ffmpeg.constant_rate_factor = 'MEDIUM'
    scene.render.filepath = VIDEO
    bpy.ops.render.render(animation=True)

scene.frame_set(FRAME_START)
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
print("DONE ->", OUT_DIR)
