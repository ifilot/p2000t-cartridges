"""Cycles studio for the populated rear faces of the P2000T cartridge PCBs."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector

MM = 0.001
GALLERY_ACCESSORIES = {
    "multicartridge-smd-top-dipswitch",
    "multicartridge-tht-top-dipswitch",
}


def material(name, color, roughness=0.4, metallic=0.0, specular=0.5):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = specular
    return mat


def pcb_surface(folder, side):
    mat = material(f"{side} solder mask", (0.02, 0.11, 0.05), 0.67, specular=0.065)
    nodes = mat.node_tree.nodes
    link = mat.node_tree.links.new
    shader = nodes.get("Principled BSDF")
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "PCB artwork"

    def layer(suffix):
        node = nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(folder / f"{side}.{suffix}.png"))
        node.image.colorspace_settings.name = "Non-Color"
        node.extension = "EXTEND"
        link(uv.outputs["UV"], node.inputs["Vector"])
        return node.outputs["Color"]

    def mix(factor, first, second):
        node = nodes.new("ShaderNodeMixRGB")
        link(factor, node.inputs[0])
        for i, value in enumerate((first, second), 1):
            if isinstance(value, tuple):
                node.inputs[i].default_value = (*value, 1)
            else:
                link(value, node.inputs[i])
        return node.outputs[0]

    def multiply(left, right):
        node = nodes.new("ShaderNodeMath")
        node.operation = "MULTIPLY"
        link(left, node.inputs[0])
        link(right, node.inputs[1])
        return node.outputs[0]

    copper = layer("Cu")
    soft_copper = layer("Cu.soft")
    openings = layer("Mask")
    silk = layer("SilkS")
    covered = nodes.new("ShaderNodeMath")
    covered.operation = "SUBTRACT"
    covered.inputs[0].default_value = 1
    link(openings, covered.inputs[1])
    ink = multiply(silk, covered.outputs[0])
    gold = multiply(copper, openings)
    mask_color = mix(soft_copper, (0.009, 0.035, 0.019), (0.020, 0.082, 0.040))
    exposed = mix(copper, (0.28, 0.19, 0.074), (0.65, 0.36, 0.073))
    link(mix(ink, mix(openings, mask_color, exposed), (0.76, 0.78, 0.73)),
         shader.inputs["Base Color"])
    link(gold, shader.inputs["Metallic"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.021 * MM
    bump.inputs["Strength"].default_value = 0.48
    link(soft_copper, bump.inputs["Height"])
    link(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def bounds(objects):
    points = [obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box]
    return (Vector(min(p[i] for p in points) for i in range(3)),
            Vector(max(p[i] for p in points) for i in range(3)))


def reshape_board(folder, body):
    # KiCad's GLB uses metres with Y up the page and F.Cu facing +Z.
    world = body.matrix_world.copy()
    body.parent = None
    body.matrix_world = Matrix.Identity(4)
    body.data = body.data.copy()
    body.data.transform(world)
    low, high = bounds([body])
    body.data.materials.clear()
    for mat in (pcb_surface(folder, "F"), pcb_surface(folder, "B"),
                material("FR-4 routed edge", (0.25, 0.155, 0.066), 0.64)):
        body.data.materials.append(mat)

    uv = body.data.uv_layers.new(name="PCB artwork")
    for face in body.data.polygons:
        face.material_index = 0 if face.normal.z > 0.5 else 1 if face.normal.z < -0.5 else 2
        for index in face.loop_indices:
            vertex = body.data.vertices[body.data.loops[index].vertex_index].co
            uv.data[index].uv = ((vertex.x - low.x) / (high.x - low.x),
                                 (vertex.y - low.y) / (high.y - low.y))
    return low, high


def primitive(name, parent, center, mat, geometry):
    mesh = bpy.data.meshes.new(name)
    geometry.to_mesh(mesh)
    geometry.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = Vector(center) * MM
    mesh.materials.append(mat)
    return obj


def box(name, parent, center, size, mat, radius=0.15):
    geometry = bmesh.new()
    bmesh.ops.create_cube(geometry, size=1)
    for vertex in geometry.verts:
        for i in range(3):
            vertex.co[i] *= size[i] * MM
    obj = primitive(name, parent, center, mat, geometry)
    if radius:
        bevel = obj.modifiers.new("Moulded edges", "BEVEL")
        bevel.width = radius * MM
        bevel.segments = 3
        bevel.harden_normals = True
    return obj


def cylinder(name, parent, center, radius, depth, mat, upper_radius=None):
    if upper_radius is None:
        upper_radius = radius
    geometry = bmesh.new()
    bmesh.ops.create_cone(geometry, cap_ends=True, segments=24, radius1=radius * MM,
                          radius2=upper_radius * MM, depth=depth * MM)
    for face in geometry.faces:
        face.smooth = len(face.verts) == 4
    return primitive(name, parent, center, mat, geometry)


def empty(name, parent=None, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = location
    return obj


def marking(parent, label, center, size, mat, angle=0):
    data = bpy.data.curves.new(label, "FONT")
    data.body = label
    data.size = size * MM
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    obj = bpy.data.objects.new(label, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = Vector(center) * MM
    obj.rotation_euler.z = angle
    obj.data.materials.append(mat)


def section_mesh(name, parent, sections, mat):
    """Join equal-length cross sections and close the ends."""
    count = len(sections[0])
    vertices = [Vector(point) * MM for section in sections for point in section]
    faces = [tuple(reversed(range(count)))]
    for level in range(len(sections) - 1):
        a = level * count
        b = a + count
        for i in range(count):
            j = (i + 1) % count
            faces.append((a + i, a + j, b + j, b + i))
    faces.append(tuple(range(len(vertices) - count, len(vertices))))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    geometry = bmesh.new()
    geometry.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(geometry, faces=list(geometry.faces))
    geometry.to_mesh(mesh)
    geometry.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    mesh.materials.append(mat)
    return obj


def plcc_moulding(name, parent, mat, levels, keyed_corner):
    sections = []
    for z, x, y, corner in levels:
        key = keyed_corner
        sections.append([
            (-x + corner, -y, z), (x - corner, -y, z),
            (x, -y + corner, z), (x, y - corner, z),
            (x - corner, y, z), (-x + key, y, z),
            (-x, y - key, z), (-x, -y + corner, z),
        ])
    return section_mesh(name, parent, sections, mat)


def cut_recess(obj, cutter):
    bpy.context.view_layer.update()
    cut = obj.modifiers.new("Moulded recess", "BOOLEAN")
    cut.object = cutter
    cut.operation = "DIFFERENCE"
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.modifier_apply(modifier=cut.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def round_edges(obj, width):
    bevel = obj.modifiers.new("Edge radii", "BEVEL")
    bevel.width = width * MM
    bevel.segments = 3
    bevel.harden_normals = True


def plcc_contacts(parent, x, y, seat, tin):
    for angle, count, half_width in ((0, 9, 5.715), (90, 7, 6.985),
                                     (180, 9, 5.715), (270, 7, 6.985)):
        rotation = Matrix.Rotation(math.radians(angle), 3, "Z")
        for i in range(count):
            along_edge = (i - (count - 1) / 2) * 1.27

            def contact(name, outline, width, seating):
                sections = []
                for sign in (-1, 1):
                    points = []
                    for outward, height in outline:
                        offset = rotation @ Vector((half_width + outward,
                                                    along_edge + sign * width(height) / 2,
                                                    seating + height))
                        points.append((x + offset.x, y + offset.y, offset.z))
                    sections.append(points)
                section_mesh(name, parent, sections, tin)

            # C04-023 gives a 0.74 mm shoulder and a 0.43 mm lower lead.
            contact("Flash J-lead",
                    [(-0.15, 1.98), (0.13, 1.98), (0.34, 1.86), (0.46, 1.62),
                     (0.51, 1.16), (0.48, 0.67), (0.36, 0.34), (0.15, 0.13),
                     (-0.12, 0.05), (-0.39, 0.13), (-0.60, 0.30), (-0.69, 0.50),
                     (-0.47, 0.62), (-0.33, 0.42), (-0.13, 0.31), (0.04, 0.34),
                     (0.18, 0.48), (0.23, 0.72), (0.25, 1.15), (0.22, 1.55),
                     (0.12, 1.72), (-0.15, 1.73)],
                    lambda z: 0.43 + 0.31 * min(1.0, max(0.0, (z - 0.75) / 0.75)), seat)
            contact("Socket spring contact",
                    [(1.26, 7.72), (0.91, 7.72), (0.70, 7.55), (0.57, 7.25),
                     (0.46, 6.85), (0.36, 6.39), (0.45, 6.16), (0.64, 6.23),
                     (0.59, 6.42), (0.69, 6.86), (0.81, 7.20), (0.94, 7.46),
                     (1.26, 7.47)], lambda _: 0.52, 0)


def render_plcc(parent, ref, part, mats):
    _, _, tin, ink, _ = mats
    housing = material("Black glass-filled socket housing", (0.012, 0.013, 0.014), 0.62,
                       specular=0.25)
    compound = material("Flash mould compound", (0.007, 0.008, 0.009), 0.65, specular=0.21)
    # ASSMANN ASS 0981 CO rev11, drawing 2. Centre from the KiCad pin grid.
    x, y = -1.27, -5.08
    frame = empty(ref + " PLCC-32 socket", parent, Vector((x, y, 0)) * MM)
    shell = plcc_moulding("Socket housing", frame, housing,
                          [(0.58, 8.94, 10.22, 0.65), (1.63, 8.94, 10.22, 0.65),
                           (1.63, 9.05, 10.325, 0.68), (8.28, 9.05, 10.325, 0.68)], 1.50)
    cavity = plcc_moulding("Socket cavity cutter", frame, housing,
                            [(3.72, 6.57, 7.84, 0.45), (8.06, 6.70, 7.97, 0.45),
                             (8.58, 7.04, 8.31, 0.50)], 0.92)
    cut_recess(shell, cavity)
    for sign in (-1, 1):
        slot = box("Extractor slot cutter", frame, (sign * 6.92, sign * 8.15, 7.13),
                   (3.15, 1.52, 3.1), housing, 0.34)
        slot.rotation_euler.z = math.pi / 4
        cut_recess(shell, slot)
        for corner in (-1, 1):
            cylinder("Socket standoff", frame, (sign * 7.43, corner * 8.65, 0.30),
                     0.58, 0.60, housing)
    round_edges(shell, 0.10)
    for u, v, _ in part["pads"]:
        box("Socket solder tail", parent, (u, v, -0.83), (0.25, 0.50, 3.31), tin, 0.035)

    # Microchip C04-023 rev C. Pin one is centred on the seven-lead end.
    seat = 4.69
    top = seat + 3.35
    chip = empty(ref + " PLCC-32 flash", parent, Vector((x, y, 0)) * MM)
    body = plcc_moulding("Flash moulded body", chip, compound,
                          [(seat + 0.38, 5.48, 6.75, 0.18),
                           (seat + 1.91, 5.715, 6.985, 0.20),
                           (top - 0.66, 5.67, 6.94, 0.22),
                           (top, 5.41, 6.61, 0.24)], 1.14)
    dimple = cylinder("Pin-one index cutter", chip, (0, 4.91, top), 0.39, 0.26, compound)
    cut_recess(body, dimple)
    round_edges(body, 0.07)
    marking(chip, "SST", (0, 1.15, top + 0.012), 1.50, ink)
    marking(chip, part["value"].removeprefix("SST"), (0, -0.75, top + 0.012), 1.16, ink)
    plcc_contacts(parent, x, y, seat, tin)


def custom_package(parent, ref, part, mats):
    dark, epoxy, tin, ink, green = mats
    kind = part["custom"]
    if kind == "plcc":
        render_plcc(parent, ref, part, mats)
    elif kind == "zif":
        x, y = 7.62, -19.05
        box(ref + " ZIF base", parent, (x, y, 2.85), (21.5, 46, 5.7), dark, 0.72)
        box(ref + " ZIF slide", parent, (x, y, 5.7), (20.2, 44.2, 2.1), green, 0.5)
        for u, v, _ in part["pads"]:
            box("ZIF contact", parent, (u, v, 6.77), (1.4, 1.05, 0.15), tin, 0.17)
        box(ref + " ROM", parent, (x, y, 8.65), (13.7, 40.3, 3.2), epoxy, 0.69)
        for u, v, _ in part["pads"]:
            toward_chip = 1 if u < x else -1
            box("Flash lead", parent, (u, v, 7.72), (0.48, 0.47, 2.32), tin, 0.08)
            box("Flash shoulder", parent, (u + 0.52 * toward_chip, v, 8.76),
                (1.45, 0.47, 0.34), tin, 0.11)
        pivot = cylinder("ZIF lever pivot", parent, (-2, 3.4, 4.7), 1.2, 3.5, tin)
        pivot.rotation_euler.y = math.pi / 2
        lever = cylinder("Locked ZIF lever", parent, (-3.5, -4.7, 4.8), 0.58, 16, tin)
        lever.rotation_euler.x = math.pi / 2
        box("ZIF lever grip", parent, (-3.5, -12.0, 4.8), (2.1, 5.1, 2.1), green, 0.54)
        marking(parent, part["value"], (x, y, 10.27), 1.75, ink, -math.pi / 2)
        cylinder("Pin 1 dimple", parent, (x - 4.9, y + 17.3, 10.27), 0.45, 0.025, dark)
    elif kind == "tactile":
        box(ref + " reset switch housing", parent, (2.25, 1.2, 2.95),
            (7.4, 6, 5.9), dark, 0.45)
        box(ref + " metal switch face", parent, (2.25, 4.22, 3.05),
            (6.2, 0.42, 5.5), tin, 0.22)
        button = cylinder(ref + " reset actuator", parent, (2.25, 5.1, 3.05), 1.62, 1.7, epoxy)
        button.rotation_euler.x = math.pi / 2
        for u, v, _ in part["pads"]:
            box("Tactile terminal", parent, (u, v, 0.15), (0.51, 0.58, 2.2), tin, 0.11)
    else:
        raise ValueError(f"{ref}: unknown package {kind}")


def load_board(folder, rear=True):
    scene = bpy.context.scene
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(folder / "board.glb"))
    imported = set(scene.objects) - before
    meshes = [obj for obj in imported if obj.type == "MESH"]

    def surface_area(obj):
        low, high = bounds([obj])
        return (high.x - low.x) * (high.y - low.y)

    body = max(meshes, key=surface_area)
    low, high = reshape_board(folder, body)
    center = (low + high) / 2
    root = empty(folder.name)
    for obj in imported:
        if obj.parent is None:
            world = obj.matrix_world.copy()
            obj.parent = root
            obj.matrix_world = world

    dark = material("Socket thermoplastic", (0.019, 0.019, 0.023), 0.65, specular=0.30)
    epoxy = material("Moulded black epoxy", (0.033, 0.033, 0.036), 0.63, specular=0.26)
    tin = material("Tin and solder", (0.64, 0.66, 0.69), 0.49, 0.91)
    ink = material("Package markings", (0.30, 0.32, 0.32), 0.6)
    green = material("ZIF slide", (0.023, 0.23, 0.14), 0.65, specular=0.30)
    names = {obj.name.split(".")[0]: obj for obj in imported if obj.type == "EMPTY"}
    parts = json.loads((folder / "parts.json").read_text())
    for ref, part in parts.items():
        at = part["at"]
        radians = math.radians(at[2] if len(at) > 2 else 0)
        back = part["side"] == "B"
        z = low.z if back else high.z
        seating = empty(ref + " footprint", root, (at[0] * MM, -at[1] * MM, z))
        transform = Matrix.Rotation(radians, 4, "Z")
        if back:
            transform @= Matrix.Rotation(math.pi, 4, "X")
        seating.rotation_euler = transform.to_euler()

        if "custom" in part:
            custom_package(seating, ref, part, (dark, epoxy, tin, ink, green))
        elif ref not in names or not any(obj.type == "MESH" for obj in names[ref].children_recursive):
            raise RuntimeError(f"{folder.name} {ref}: model has no mesh")

        if any(model.endswith("_Socket") for model in part["models"]):
            centre_x = max(u for u, _, _ in part["pads"]) / 2
            centre_y = min(v for _, v, _ in part["pads"]) / 2
            label = "W27C512" if part["value"] == "27C512" else part["value"]
            marking(seating, label, (centre_x, centre_y, 6.99), 1.52, ink, math.pi / 2)
        elif part["value"] == "ATmega32U4-A":
            marking(seating, "ATmega32U4", (0, 0, 1.22), 1.25, ink)

        for u, v, drill in part["pads"]:
            # KiCad stores back-footprint pad Y already flipped. Convert it back
            # to the package's local frame before projecting to the opposite face.
            y = v if back else -v
            depth = (high.z - low.z) / MM
            cylinder("Solder fillet", seating, (u, y, -depth - 0.18),
                     0.21, 0.39, tin, upper_radius=drill / 2 + 0.23)
            cylinder("Clipped lead", seating, (u, y, -depth - 0.30),
                     min(drill * 0.31, 0.29), 0.33, tin)

    upright = Matrix.Rotation(math.pi, 4, "Y") if rear else Matrix.Identity(4)
    root.matrix_world = upright @ Matrix.Translation(-center)
    bpy.context.view_layer.update()
    return root


def aim(obj, point):
    obj.rotation_euler = (Vector(point) - obj.location).to_track_quat("-Z", "Y").to_euler()


def softbox(name, position, size, energy, color):
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "DISK"
    data.size = size
    data.energy = energy
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    aim(obj, (0, 0, 0))


def use_gpu(scene):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.refresh_devices()
        found = [device for device in prefs.devices
                 if device.type == backend and "RTX 5090" in device.name]
        if found:
            for device in prefs.devices:
                device.use = device in found
            scene.cycles.device = "GPU"
            print(f"RENDER DEVICE {backend}: {found[0].name}", flush=True)
            return
    raise RuntimeError("Blender cannot access the RTX 5090 via OptiX or CUDA")


def render(work, output, slug, size, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    use_gpu(scene)
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.adaptive_threshold = 0.025
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.55
    scene.world = bpy.data.worlds.new("Studio ambience")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.52, 0.61, 0.76, 1)
    background.inputs["Strength"].default_value = 0.22

    board = load_board(work / slug)
    if slug in GALLERY_ACCESSORIES:
        board.location.x -= 0.020
        plate = load_board(work / "dipswitch-plate", rear=False)
        plate.location += Vector((0.045, 0.019, 0))
        plate.rotation_euler.z = -0.20
        flex = load_board(work / "flexconnector", rear=False)
        flex.location += Vector((0.046, -0.020, 0))
        flex.rotation_euler.z = -0.20
    bpy.context.view_layer.update()
    objects = [obj for obj in scene.objects if obj.type in {"MESH", "FONT"}]
    low, high = bounds(objects)
    subject = (low + high) / 2

    floor = material("Warm grey backdrop", (0.31, 0.29, 0.26), 0.8)
    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, low.z - 0.0015))
    bpy.context.object.data.materials.append(floor)
    softbox("Large key", (-0.115, 0.026, 0.125), 0.115, 2.4, (1.0, 0.92, 0.81))
    softbox("Cool fill", (0.09, -0.085, 0.082), 0.105, 0.75, (0.80, 0.89, 1.0))
    softbox("Rim", (0.035, 0.115, 0.075), 0.080, 1.15, (1.0, 0.97, 0.90))

    scene.render.resolution_x = size
    scene.render.resolution_y = round(size * 0.94)
    scene.render.resolution_percentage = 100
    camera = bpy.data.objects.new("Rear view", bpy.data.cameras.new("Rear view"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 0.16
    camera.location = subject + Vector((0.065, -0.059, 0.21))
    away = (camera.location - subject).normalized()
    right = Vector((0, 1, 0)).cross(away).normalized()
    up = away.cross(right)
    camera.rotation_euler = (Matrix((right, up, away)).transposed()
                             @ Matrix.Rotation(math.radians(-7), 3, "Z")).to_euler()
    bpy.context.view_layer.update()

    # Centre and fit all geometry in the frame, including the detached boards.
    coordinates = [world_to_camera_view(scene, camera, obj.matrix_world @ Vector(point))
                   for obj in objects for point in obj.bound_box]
    left, right = min(c.x for c in coordinates), max(c.x for c in coordinates)
    bottom, top = min(c.y for c in coordinates), max(c.y for c in coordinates)
    local_offset = Vector(((left + right - 1) * 0.08, (bottom + top - 1) * 0.08 * 0.94, 0))
    camera.location += camera.rotation_euler.to_matrix() @ local_offset
    camera.data.ortho_scale *= max(right - left, top - bottom) / 0.84

    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = str(output / f"{slug}-rear.png")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    work, output, size, samples, *slugs = sys.argv[sys.argv.index("--") + 1:]
    for slug in slugs:
        render(Path(work), Path(output), slug, int(size), int(samples))
