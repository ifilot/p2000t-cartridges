"""Props for the pictograms, built from boxes in Blender: a stylised Philips
P2000T, a laptop and a USB-C plug with cable. Imported by scene.py.

All sizes in mm, Blender coordinates: +Z up, the front of each object faces -Y.

P2000T     x -200..200, y -170..170, z 0..80. The cartridge housing sits on
           the left of the deck: SLOT 1 is the front pocket
           (SLOT1_CENTRE, top at HOUSING_TOP), SLOT 2 the one behind it.
laptop     x 0..300, y 0..205, base 13 thick, lid tilted back; USB-C port in
           the right side wall at LAPTOP_PORT.
plug       local frame: tip at the origin, cable leaving along +X.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

DARK = 0.58     # P2000T body (black in reality)
KEY = 1.0       # keys (beige in reality)
HOUSING_TOP = 80.0
SLOT_FLOOR = 50.0
SLOT1_CENTRE = (-100.0, -2.0)      # x, y of the SLOT 1 pocket
LAPTOP_PORT = (300.0, 55.0, 6.5)   # right side wall of the laptop base
DECK_FRONT = (-168.0, 26.0)        # y, z of the front edge of the keyboard deck
DECK_BACK = (70.0, 44.0)
DECK_ANGLE = math.atan2(DECK_BACK[1] - DECK_FRONT[1], DECK_BACK[0] - DECK_FRONT[0])


class Builder:
    """Makes meshes in one collection, painted with scene.py's materials."""

    def __init__(self, material, coll, nolines, parent):
        self.material, self.coll, self.nolines, self.parent = material, coll, nolines, parent
        self.objects = []

    def _link(self, name, mesh, grey, shade, lines, matrix, bevel):
        obj = bpy.data.objects.new(name, mesh)
        (self.coll if lines else self.nolines).objects.link(obj)
        obj.parent = self.parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_basis = matrix
        mesh.materials.append(self.material(grey, shade))
        if bevel:
            mod = obj.modifiers.new("bevel", "BEVEL")
            mod.width, mod.segments, mod.limit_method = bevel, 3, "ANGLE"
        self.objects.append(obj)
        return obj

    def boxes(self, name, boxes, grey, shade=True, lines=True, matrix=None, bevel=0.0):
        """One mesh of axis-aligned boxes ((x0, x1), (y0, y1), (z0, z1))."""
        bm = bmesh.new()
        for (x0, x1), (y0, y1), (z0, z1) in boxes:
            geom = bmesh.ops.create_cube(bm, size=1.0)["verts"]
            bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=geom)
            bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=geom)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        return self._link(name, mesh, grey, shade, lines, matrix or Matrix.Identity(4), bevel)

    def prism(self, name, profile, x0, x1, grey, shade=True, bevel=0.0):
        """Extrude a (y, z) profile, counter-clockwise seen from +X, from x0 to x1."""
        bm = bmesh.new()
        ring0 = [bm.verts.new((x0, y, z)) for y, z in profile]
        ring1 = [bm.verts.new((x1, y, z)) for y, z in profile]
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)
        n = len(profile)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        return self._link(name, mesh, grey, shade, True, Matrix.Identity(4), bevel)

    def text(self, name, body, font, size, matrix, grey):
        curve = bpy.data.curves.new(name, "FONT")
        curve.body, curve.font, curve.size = body, font, size
        curve.align_x, curve.align_y = "CENTER", "CENTER"
        curve.extrude = 0.2
        obj = bpy.data.objects.new(name, curve)
        self.nolines.objects.link(obj)
        obj.parent = self.parent
        obj.matrix_basis = matrix
        curve.materials.append(self.material(grey, False))
        self.objects.append(obj)
        return obj

    def subtract(self, obj, cutter_boxes):
        cutter = self.boxes(obj.name + "_cut", cutter_boxes, 1.0)
        self.objects.remove(cutter)
        cutter.hide_render = True
        cutter.display_type = "WIRE"
        mod = obj.modifiers.new("cut", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", cutter
        # the boolean first, then the bevel
        if "bevel" in obj.modifiers:
            obj.modifiers.move(len(obj.modifiers) - 1, 0)


def deck_matrix():
    """Frame on the sloping keyboard deck: x across, y along the deck from its
    front edge, z normal to it."""
    return (Matrix.Translation((0.0, DECK_FRONT[0], DECK_FRONT[1]))
            @ Matrix.Rotation(DECK_ANGLE, 4, "X"))


def build_p2000t(b, font):
    b.boxes("plinth", [((-200, 200), (-170, 170), (0, 10))], 0.92)
    b.prism("deck", [(-168, 10), (70, 10), (70, 44), (-168, 26)], -197, 197, DARK)
    b.prism("rear", [(70, 10), (170, 10), (170, 80), (94, 80), (70, 58)], -200, 200, 1.0)
    b.boxes("vents", [((-186, 186), (104 + 11 * k, 108 + 11 * k), (80, 80.8)) for k in range(6)],
            1.0)
    b.boxes("power", [((150, 164), (172 - 30, 172 - 20), (80, 84))], DARK)

    # cartridge housing: two pockets, SLOT 1 in front
    housing = b.boxes("housing", [((-165, -35), (-25, 68), (30, HOUSING_TOP))], DARK, bevel=1.2)
    sx, sy = SLOT1_CENTRE
    b.subtract(housing, [((sx - 52, sx + 52), (sy - 13, sy + 13), (SLOT_FLOOR, HOUSING_TOP + 5)),
                         ((sx - 52, sx + 52), (sy + 25, sy + 51), (SLOT_FLOOR, HOUSING_TOP + 5))])
    b.text("label", "P2000T", font, 14,
           Matrix.Translation((-100, -25.3, 47)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.97)
    for number, y in (("1", sy), ("2", sy + 38)):
        b.text(f"slot{number}", number, font, 11, Matrix.Translation((-41.5, y, HOUSING_TOP + 0.1)),
               0.97)

    deck = deck_matrix()
    # cassette drive
    b.boxes("cassette", [((-15, 180), (146, 234), (0, 3))], DARK, matrix=deck)
    b.boxes("cassette_window", [((5, 165), (151, 172), (3, 3.8))], 0.88, matrix=deck)
    b.boxes("cassette_door", [((95, 165), (184, 228), (3, 4.5)), ((30, 46), (200, 212), (3, 7))],
            DARK, matrix=deck)
    # keyboard: four rows of fourteen, a row with the space bar, a numeric pad
    pitch, size, keys = 19.0, 15.0, []

    def key(col, row, width=1):
        x0 = -178 + col * pitch
        y0 = 16 + row * pitch
        keys.append(((x0, x0 + size + (width - 1) * pitch), (y0, y0 + size), (0, 6)))

    for row in range(1, 5):
        for col in range(14):
            key(col, row)
    key(0, 0), key(1, 0), key(3, 0, 8), key(12, 0), key(13, 0)
    for row in range(5):
        for col in range(3):
            x0 = 108 + col * pitch
            y0 = 16 + row * pitch
            keys.append(((x0, x0 + size), (y0, y0 + size), (0, 6)))
    b.boxes("keys", keys, KEY, matrix=deck, bevel=1.5)


def build_laptop(b, studio_png):
    b.boxes("base", [((0, 300), (0, 205), (0, 13))], 1.0, bevel=3)
    b.boxes("keyplate", [((22, 278), (88, 190), (13, 13.5))], 0.82)
    keys = [((24.5 + c * 18, 24.5 + c * 18 + 15), (93 + r * 18.5, 93 + r * 18.5 + 14), (13.5, 15))
            for r in range(5) for c in range(14)]
    b.boxes("keys", keys, 1.0)
    b.boxes("touchpad", [((105, 195), (18, 76), (13, 13.4))], 0.9)
    b.boxes("port", [((299.5, 300.2), (LAPTOP_PORT[1] - 4.5, LAPTOP_PORT[1] + 4.5),
                      (LAPTOP_PORT[2] - 1.6, LAPTOP_PORT[2] + 1.6))], 0.4, shade=False)

    tilt = Matrix.Translation((0, 200, 13)) @ Matrix.Rotation(math.radians(-16), 4, "X")
    b.boxes("lid", [((0, 300), (0, 7), (0, 200))], 1.0, matrix=tilt, bevel=3)
    b.boxes("screen", [((12, 288), (-0.4, 0), (14, 188))], 0.35, shade=False, matrix=tilt)
    # the Studio window on the screen
    h = 160.0
    w = h * 984 / 782
    mesh = bpy.data.meshes.new("studio")
    x0, z0 = 150 - w / 2, 101 - h / 2
    mesh.from_pydata([(x0, -0.6, z0), (x0 + w, -0.6, z0), (x0 + w, -0.6, z0 + h), (x0, -0.6, z0 + h)],
                     [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for loop, co in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = co
    mat = bpy.data.materials.new("studio")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    image = nodes.new("ShaderNodeTexImage")
    image.image = bpy.data.images.load(studio_png)
    links.new(image.outputs["Color"], emission.inputs["Color"])
    links.new(emission.outputs[0], out.inputs["Surface"])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("studio", mesh)
    b.nolines.objects.link(obj)
    obj.parent = b.parent
    obj.matrix_basis = tilt
    b.objects.append(obj)


def plug(b, name, matrix):
    """USB-C plug, tip at the origin of matrix, cable side along local +X."""
    b.boxes(name + "_tip", [((-6.5, 0.5), (-4.1, 4.1), (-1.25, 1.25))], 0.93, matrix=matrix)
    b.boxes(name + "_body", [((0, 21), (-6, 6), (-3.3, 3.3))], 0.45, matrix=matrix, bevel=1.6)
    b.boxes(name + "_relief", [((20, 27), (-3, 3), (-2.6, 2.6))], 0.45, matrix=matrix, bevel=1.0)


def cable(b, name, points, radius=1.9):
    """Smooth cable through world points, as a mesh (Freestyle draws meshes)."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 24
    curve.bevel_depth, curve.bevel_resolution = radius, 4
    curve.use_fill_caps = True
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for bp, p in zip(spline.bezier_points, points):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    tmp = bpy.data.objects.new(name + "_curve", curve)
    bpy.context.scene.collection.objects.link(tmp)
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(tmp.evaluated_get(depsgraph))
    bpy.data.objects.remove(tmp, do_unlink=True)
    mesh.materials.clear()
    return b._link(name, mesh, 0.45, True, True, Matrix.Identity(4), 0.0)


def plug_end(matrix, along=27.0):
    """World point where the cable leaves a plug, and its direction."""
    return matrix @ Vector((along, 0, 0)), (matrix.to_3x3() @ Vector((1, 0, 0))).normalized()
