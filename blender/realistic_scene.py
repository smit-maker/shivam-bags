"""
Photo-style product scenes for Shivam Bags marketing posts.

    python blender/realistic_scene.py hero  out.png
    python blender/realistic_scene.py row   out.png

Reuses the parametric bag from bag_generator.py and adds fabric wrinkles,
a wooden shop counter, a soft window light and shallow depth of field.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bag_generator as bg  # noqa: E402

INCH = bg.INCH


def wrinkle(obj, seed, strength):
    """Soft cloth wrinkles: subdivide, displace with noise, then keep thickness last."""
    sol = [m for m in obj.modifiers if m.type == "SOLIDIFY"]
    thick = sol[0].thickness if sol else 0.0008
    for m in list(obj.modifiers):
        obj.modifiers.remove(m)
    sub = obj.modifiers.new("Sub", "SUBSURF")
    sub.subdivision_type = "SIMPLE"  # keep crisp fabric edges
    sub.levels = sub.render_levels = 2
    tex = bpy.data.textures.new(f"Wrinkle{seed}", "CLOUDS")
    tex.noise_scale = 0.06
    tex.noise_depth = 2
    disp = obj.modifiers.new("Wrinkle", "DISPLACE")
    disp.texture = tex
    disp.strength = strength
    disp.mid_level = 0.5
    disp.texture_coords = "GLOBAL"
    s = obj.modifiers.new("Thickness", "SOLIDIFY")
    s.thickness = thick
    s.offset = 1.0
    for p in obj.data.polygons:
        p.use_smooth = True


def make_bag(cfg, location, rot_z, seed):
    before = set(bpy.data.objects)
    full = dict(bg.DEFAULTS)
    full.update(cfg)
    bg.build_bag(full)
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(f"Bag{seed}", None)
    bpy.context.collection.objects.link(root)
    for o in new:
        o.parent = root
        if o.type == "MESH" and o.name.startswith(("Bag_Body", "Bag_Hem")):
            wrinkle(o, seed, 0.0035 if o.name.startswith("Bag_Body") else 0.0015)
    for m in bpy.data.materials:  # make the non-woven grain read in a photo
        if m.name.startswith("Fabric") or m.name.startswith("HandleFabric"):
            for n in m.node_tree.nodes:
                if n.type == "BUMP":
                    n.inputs["Strength"].default_value = 0.45
    root.location = location
    root.rotation_euler = (0, 0, rot_z)
    return root


def wood_material():
    mat = bpy.data.materials.new("Wood")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.45
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.0, 14.0, 1.0)
    nt.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Distortion"].default_value = 4.0
    nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = bg.hex_to_rgba("#5A3520")
    ramp.color_ramp.elements[1].color = bg.hex_to_rgba("#B07A4A")
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def wall_material(color):
    mat = bpy.data.materials.new("Wall")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = bg.hex_to_rgba(color)
    b.inputs["Roughness"].default_value = 0.95
    return mat


def stage(wall_color, focus, cam_loc, lens):
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    bpy.context.object.data.materials.append(wood_material())
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0.9, 2), rotation=(math.radians(90), 0, 0))
    bpy.context.object.data.materials.append(wall_material(wall_color))

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = lens
    cam_data.dof.use_dof = True
    cam_data.dof.aperture_fstop = 2.2
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.collection.objects.link(cam)
    cam.location = cam_loc
    tgt = bpy.data.objects.new("Focus", None)
    bpy.context.collection.objects.link(tgt)
    tgt.location = focus
    cam_data.dof.focus_object = tgt
    cam.rotation_euler = (Vector(focus) - Vector(cam_loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam

    def area(name, loc, energy, size, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (Vector(focus) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lo)

    area("Window", (-1.6, -1.2, 1.6), 200, 1.6, (1.0, 0.95, 0.88))  # warm window light
    area("Fill", (1.6, -1.4, 0.9), 70, 2.0, (0.9, 0.95, 1.0))
    area("Rim", (0.6, 0.6, 1.5), 60, 0.8)
    world = bpy.data.worlds.new("W")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.9, 0.92, 1, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.25
    bpy.context.scene.world = world


def render(out, samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 1080, 1350
    sc.view_settings.view_transform = "Standard"  # true bag colours
    sc.view_settings.exposure = -0.6
    sc.render.filepath = os.path.abspath(out)
    bpy.ops.render.render(write_still=True)


def hero():
    blue = {"width_in": 13, "height_in": 15, "gusset_in": 5, "bag_color": "#2335B5", "gsm": 100,
            "printed": True, "print_text": "YOUR BRAND", "print_color": "#FFFFFF"}
    make_bag(blue, (0.02, 0, 0), math.radians(-14), 1)
    make_bag({**blue, "bag_color": "#F5C800", "print_color": "#1A1A1A", "width_in": 12, "height_in": 14},
             (-0.36, 0.30, 0), math.radians(10), 2)
    make_bag({**blue, "bag_color": "#D81E1E", "printed": False, "width_in": 10, "height_in": 12, "gusset_in": 4},
             (0.38, 0.32, 0), math.radians(-28), 3)
    stage("#D9CDBB", (0.02, -0.06, 0.2), (0.22, -1.35, 0.42), 50)


def row():
    cols = ["#D81E1E", "#F5C800", "#2E9E4F", "#2335B5", "#1A1A1A", "#E3196B"]
    for i, c in enumerate(cols):
        x = (i - 2.5) * 0.30
        y = 0.16 * (i % 2)
        make_bag({"width_in": 11, "height_in": 13, "gusset_in": 4, "bag_color": c, "gsm": 100, "printed": False},
                 (x, y, 0), math.radians(-18 + i * 4), i + 10)
    stage("#CFD6E2", (0.0, -0.02, 0.18), (0.05, -1.85, 0.55), 42)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    which, out = args[0], args[1]
    samples = int(args[2]) if len(args) > 2 else 96
    bg.reset_scene()
    {"hero": hero, "row": row}[which]()
    render(out, samples)
    print("DONE", out)
