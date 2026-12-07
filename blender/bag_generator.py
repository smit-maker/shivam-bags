"""
Shivam Bags - parametric 3D bag generator for Blender.

Builds a non-woven loop-handle bag (box bag with side gusset) from a config,
renders a PNG and optionally exports a GLB for the website.

Run with the Blender app:
    blender -b -P blender/bag_generator.py -- --config blender/configs/blue_13x15x5.json
Or with the `bpy` Python module (pip install bpy):
    python blender/bag_generator.py --config blender/configs/blue_13x15x5.json

All sizes in the config are in inches.
"""

import argparse
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

INCH = 0.0254

DEFAULTS = {
    "name": "bag",
    "width_in": 13,          # bag width (front face)
    "height_in": 15,         # bag height
    "gusset_in": 5,          # side strap / patti (bag depth)
    "handle_height_in": 6.5,   # how high the loop rises above the bag top
    "handle_width_in": 1.25, # strap width of the handle
    "handle_gap_in": 5.5,    # distance between the two legs of a handle
    "bag_color": "#1F3FBF",
    "handle_color": None,    # None -> same as bag
    "gsm": 80,               # only changes fabric thickness/look slightly
    "printed": True,
    "print_sides": "single", # "single" or "double"
    "print_text": "SHIVAM BAGS",
    "print_color": "#FFFFFF",
    "resolution": [1200, 1200],
    "samples": 64,
    "out_png": "renders/bag.png",
    "out_glb": None,
}


# ---------------------------------------------------------------- helpers

def hex_to_rgba(h):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, 1.0)


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def fabric_material(name, color, gsm):
    """Non-woven fabric: matte with a fine fibre bump + dotted heat-bond pattern."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(color)
    bsdf.inputs["Roughness"].default_value = 0.88
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.35

    coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    links.new(coord.outputs["Object"], mapping.inputs["Vector"])

    fibres = nodes.new("ShaderNodeTexNoise")
    fibres.inputs["Scale"].default_value = 900.0
    fibres.inputs["Detail"].default_value = 8.0
    links.new(mapping.outputs["Vector"], fibres.inputs["Vector"])

    dots = nodes.new("ShaderNodeTexVoronoi")  # heat-bond dot pattern
    dots.inputs["Scale"].default_value = 260.0
    links.new(mapping.outputs["Vector"], dots.inputs["Vector"])

    mix = nodes.new("ShaderNodeMath")
    mix.operation = "ADD"
    links.new(fibres.outputs["Fac"], mix.inputs[0])
    links.new(dots.outputs["Distance"], mix.inputs[1])

    bump = nodes.new("ShaderNodeBump")
    # heavier GSM -> a bit denser, less bumpy look
    bump.inputs["Strength"].default_value = max(0.08, 0.3 - gsm / 600)
    bump.inputs["Distance"].default_value = 0.0004
    links.new(mix.outputs["Value"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def plain_material(name, color, roughness=0.5):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = hex_to_rgba(color)
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def add_modifiers(obj, thickness, bevel=None):
    sol = obj.modifiers.new("Thickness", "SOLIDIFY")
    sol.thickness = thickness
    sol.offset = 1.0
    if bevel:
        bev = obj.modifiers.new("Bevel", "BEVEL")
        bev.width = bevel
        bev.segments = 3
        bev.limit_method = "ANGLE"


def mesh_object(name, verts, faces, mat):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = False
    return obj


# ---------------------------------------------------------------- bag parts

def build_body(W, H, D, mat, thickness):
    x, y = W / 2, D / 2
    verts = [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0),
             (-x, -y, H), (x, -y, H), (x, y, H), (-x, y, H)]
    faces = [(0, 1, 5, 4),   # front
             (2, 3, 7, 6),   # back
             (1, 2, 6, 5),   # right gusset
             (3, 0, 4, 7),   # left gusset
             (3, 2, 1, 0)]   # bottom
    body = mesh_object("Bag_Body", verts, faces, mat)

    # subdivide so the fabric can sag a little and the gussets can fold in
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=12, use_grid_fill=True)
    for v in bm.verts:
        vx, vy, vz = v.co
        h = vz / H if H else 0
        # front/back panels bulge outward slightly in the middle
        if abs(abs(vy) - y) < 1e-6 and 0 < vz < H:
            bulge = math.sin(math.pi * h) * (1 - (2 * vx / W) ** 2) * D * 0.06
            v.co.y += math.copysign(bulge, vy)
        # side gussets fold slightly inward at the top (like a real tote)
        if abs(abs(vx) - x) < 1e-6 and vz > 0:
            fold = (1 - (2 * vy / D) ** 2) * (h ** 2) * D * 0.18
            v.co.x -= math.copysign(fold, vx)
    bm.to_mesh(body.data)
    bm.free()
    add_modifiers(body, thickness)
    return body


def build_top_hem(W, H, D, mat, thickness, fold_depth):
    """Folded hem band around the opening (slightly thicker)."""
    hem_h = 1.0 * INCH
    x, y = W / 2 + thickness * 1.2, D / 2 + thickness * 1.2
    z0, z1 = H - hem_h, H
    fx = fold_depth  # match the gusset fold at the top
    pts = [(-x, -y), (x, -y), (x - fx, 0), (x, y), (-x, y), (-x + fx, 0)]
    verts = [(px, py, z0) for px, py in pts] + [(px, py, z1) for px, py in pts]
    n = len(pts)
    faces = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
    hem = mesh_object("Bag_Hem", verts, faces, mat)
    add_modifiers(hem, thickness * 1.5)
    return hem


def handle_path(gap, rise, attach_depth, steps=48):
    """Loop handle centreline in the XZ plane, relative to bag top centre."""
    a = gap / 2
    pts = []
    # left leg going up
    for i in range(6):
        pts.append((-a, -attach_depth + attach_depth * i / 5))
    # arch (half ellipse, slightly wider than the gap)
    for i in range(1, steps):
        t = math.pi * i / steps
        pts.append((-a * math.cos(t) * 1.0, rise * math.sin(t)))
    # right leg going down
    for i in range(6):
        pts.append((a, -attach_depth * i / 5))
    return pts


def build_handle(name, W, H, D, side, strap_w, gap, rise, mat, thickness):
    attach = 2.0 * INCH
    path = handle_path(gap, rise, attach)
    half = strap_w / 2
    verts, faces = [], []
    for i, (px, pz) in enumerate(path):
        # tangent / normal in the XZ plane
        p0 = Vector(path[max(i - 1, 0)])
        p1 = Vector(path[min(i + 1, len(path) - 1)])
        t = (p1 - p0).normalized()
        nrm = Vector((-t.y, t.x))
        for s in (-1, 1):
            q = Vector((px, pz)) + nrm * half * s
            verts.append((q.x, 0.0, q.y))
    for i in range(len(path) - 1):
        a, b = 2 * i, 2 * i + 1
        faces.append((a, b, b + 2, a + 2))
    obj = mesh_object(name, verts, faces, mat)
    y = side * (D / 2 + thickness * 3)
    obj.location = (0, y, H)
    # handles lean a little outward, as they do when the bag stands
    obj.rotation_euler = (math.radians(-12 * side), 0, 0)
    add_modifiers(obj, thickness * 2)

    # stitched square patches where the handle is attached
    patches = []
    for sx in (-1, 1):
        s = strap_w * 1.15
        cx, cz = sx * gap / 2, H - attach / 2
        py = side * (D / 2 + thickness * 2.2)
        pv = [(cx - s / 2, py, cz - s / 2), (cx + s / 2, py, cz - s / 2),
              (cx + s / 2, py, cz + s / 2), (cx - s / 2, py, cz + s / 2)]
        p = mesh_object(f"{name}_Patch{sx}", pv, [(0, 1, 2, 3)], mat)
        add_modifiers(p, thickness * 1.5)
        patches.append(p)
    return obj, patches


def build_print(text, W, H, D, side, mat, thickness):
    bpy.ops.object.text_add()
    txt = bpy.context.object
    txt.name = f"Print_{'Front' if side < 0 else 'Back'}"
    txt.data.body = text.replace("\\n", "\n")
    txt.data.align_x = "CENTER"
    txt.data.align_y = "CENTER"
    txt.data.extrude = 0.0002
    txt.data.materials.append(mat)
    # fit text to ~70% of bag width
    bpy.context.view_layer.update()
    dims = txt.dimensions
    scale = (W * 0.7) / max(dims.x, 1e-6)
    scale = min(scale, (H * 0.25) / max(dims.y, 1e-6))
    txt.scale = (scale, scale, scale)
    y = side * (D / 2 + D * 0.06 + thickness * 2)
    txt.location = (0, y, H * 0.48)
    txt.rotation_euler = (math.radians(90), 0, 0 if side < 0 else math.pi)
    return txt


# ---------------------------------------------------------------- scene

def setup_stage(W, H, D, cfg):
    # seamless white backdrop
    bpy.ops.mesh.primitive_plane_add(size=20)
    floor = bpy.context.object
    floor.name = "Backdrop"
    floor.data.materials.append(plain_material("Backdrop", "#F4F4F4", 0.9))

    tallest = H + cfg["handle_height_in"] * INCH
    target = Vector((0, 0, tallest * 0.45))

    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 70
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.collection.objects.link(cam)
    size = max(W, D, tallest)
    dist = size * 2.55
    cam.location = target + Vector((-0.55, -1.0, 0.42)).normalized() * dist
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam

    def area(name, loc, energy, sz):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = sz
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        d = target - Vector(loc)
        lo.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lo)

    k = size / 0.4
    area("Key", (-1.2 * k, -1.4 * k, 1.6 * k), 140 * k * k, 1.5 * k)
    area("Fill", (1.6 * k, -1.0 * k, 0.8 * k), 45 * k * k, 2.0 * k)
    area("Rim", (0.5 * k, 1.6 * k, 1.4 * k), 90 * k * k, 1.0 * k)

    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (1, 1, 1, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.15
    bpy.context.scene.world = world


def render(cfg, out_png):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = cfg["samples"]
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = cfg["resolution"]
    sc.render.film_transparent = False
    sc.view_settings.view_transform = "Standard"  # true product colours
    sc.render.filepath = os.path.abspath(out_png)
    os.makedirs(os.path.dirname(sc.render.filepath), exist_ok=True)
    bpy.ops.render.render(write_still=True)


def build_bag(cfg):
    W = cfg["width_in"] * INCH
    H = cfg["height_in"] * INCH
    D = cfg["gusset_in"] * INCH
    thickness = 0.0004 + cfg["gsm"] / 200000  # ~0.8 mm for 80 GSM

    bag_mat = fabric_material("Fabric", cfg["bag_color"], cfg["gsm"])
    handle_mat = fabric_material("HandleFabric", cfg["handle_color"] or cfg["bag_color"], cfg["gsm"])

    build_body(W, H, D, bag_mat, thickness)
    build_top_hem(W, H, D, bag_mat, thickness, D * 0.18)
    for side in (-1, 1):
        build_handle(f"Handle_{'Front' if side < 0 else 'Back'}", W, H, D, side,
                     cfg["handle_width_in"] * INCH, cfg["handle_gap_in"] * INCH,
                     cfg["handle_height_in"] * INCH, handle_mat, thickness)

    if cfg["printed"] and cfg["print_text"]:
        ink = plain_material("Ink", cfg["print_color"], 0.7)
        build_print(cfg["print_text"], W, H, D, -1, ink, thickness)
        if cfg["print_sides"] == "double":
            build_print(cfg["print_text"], W, H, D, 1, ink, thickness)
    return W, H, D


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", help="JSON file with bag options")
    ap.add_argument("--set", nargs="*", default=[], help="override, e.g. width_in=12")
    ap.add_argument("--no-render", action="store_true")
    args = ap.parse_args(argv)

    cfg = dict(DEFAULTS)
    if args.config:
        with open(args.config) as f:
            cfg.update(json.load(f))
    for kv in args.set:
        k, v = kv.split("=", 1)
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        cfg[k] = v

    reset_scene()
    W, H, D = build_bag(cfg)
    if cfg.get("out_glb"):
        os.makedirs(os.path.dirname(os.path.abspath(cfg["out_glb"])), exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.abspath(cfg["out_glb"]),
                                  export_apply=True)
    setup_stage(W, H, D, cfg)
    if not args.no_render:
        render(cfg, cfg["out_png"])
    print("DONE", cfg["name"])


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    main(argv)
