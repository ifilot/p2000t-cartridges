"""Props for the pictograms, built from boxes in Blender: a stylised Philips
P2000T, a laptop and a USB-C plug with cable. Imported by scene.py.

All sizes in mm, Blender coordinates: +Z up, the front of each object faces -Y.

P2000T     x -200..200, y -170..170, z 0..85: a steep wedge. The cartridge
           housing stands upright on the sloping deck, on its left: SLOT 1 is the
           front pocket (slot1_matrix, slot1_top), SLOT 2 the one behind it.
laptop     x 0..300, y 0..205, base 13 thick, lid tilted back; USB-C port in
           the right side wall at LAPTOP_PORT.
plug       local frame: tip at the origin, cable leaving along +X.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

DARK = 0.58     # P2000T keyboard deck and housing (black in reality)
BASE = 0.45     # P2000T base under the beige shell
KEY = 1.0       # keys (beige in reality)
LAPTOP_PORT = (300.0, 55.0, 6.5)   # right side wall of the laptop base

# P2000T side profile (y, z), from photos and a video of the machine: a steep
# wedge, thin at the front. The dark deck is a panel on top of the beige shell.
# Behind it the beige top cover: a flat, level block. Its top has a smooth strip
# and then louvers across the full width, which come out as slots in both end
# walls. The back face is vertical: a beige lip over a dark recess with the
# connectors, between beige legs.
FRONT = (-170.0, 14.0)             # front top edge of the shell
JUNCTION = (25.0, 76.0)            # back edge of the deck, front of the top cover:
                                   # the cover is some 42% of the depth (side view)
COVER_TOP = 81.0
LOUVERS = [97.0 + 8.5 * k for k in range(8)]    # y of the louver slots in the top
BACK_PANEL = (163.0, 8.0, 52.0)    # y of the recessed back panel, its z range
PLATE = 3.0                        # thickness of the dark deck panel
DECK_ANGLE = math.atan2(JUNCTION[1] - FRONT[1], JUNCTION[0] - FRONT[0])
DECK_LENGTH = math.hypot(JUNCTION[1] - FRONT[1], JUNCTION[0] - FRONT[0])
# cartridge housing: upright on the sloping deck, vertical walls and slots,
# a level top. Cartridges go in vertically.
HOUSING_Y = (JUNCTION[0] - 73.0, JUNCTION[0] - 1.0)
HOUSING_TOP = COVER_TOP + 4.0
SLOT1_Y = HOUSING_Y[0] + 22.0      # middle of the SLOT 1 pocket; SLOT 2 at +36
SLOT_DEPTH = 72.0                  # connector end below the rim: the USB-C port is hidden


def deck_u(y):
    """Distance along the deck from its front edge, at world y."""
    return (y - FRONT[0]) / math.cos(DECK_ANGLE)


def deck_z(y):
    """Height of the top of the deck panel at world y."""
    return FRONT[1] + PLATE / math.cos(DECK_ANGLE) + (y - FRONT[0]) * math.tan(DECK_ANGLE)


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

    def prism(self, name, profile, x0, x1, grey, shade=True, bevel=0.0, axis="x"):
        """Extrude a profile from x0 to x1: a (y, z) profile along X, or with
        axis 'y' an (x, z) profile along Y."""
        bm = bmesh.new()
        if axis == "x":
            ring0 = [bm.verts.new((x0, y, z)) for y, z in profile]
            ring1 = [bm.verts.new((x1, y, z)) for y, z in profile]
        else:
            ring0 = [bm.verts.new((x, x0, z)) for x, z in profile]
            ring1 = [bm.verts.new((x, x1, z)) for x, z in profile]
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
    """Frame on the deck panel: x across, u along the deck from its front edge,
    n normal to it (n 0 is the top of the panel)."""
    return (Matrix.Translation((0.0, FRONT[0], FRONT[1]))
            @ Matrix.Rotation(DECK_ANGLE, 4, "X") @ Matrix.Translation((0, 0, PLATE)))


def slot1_matrix(lift=0.0):
    """Where the cartridge goes in SLOT 1, upright, label to the front: maps the
    cartridge in Blender frame (top +Z, edge connector +Y)."""
    floor = HOUSING_TOP - SLOT_DEPTH
    return (Matrix.Translation((-100.0, SLOT1_Y - 10.0, floor + 55.0 + lift))
            @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Rotation(-math.pi / 2, 4, "X"))


def slot1_top():
    """Middle of the SLOT 1 opening, world."""
    return Vector((-100.0, SLOT1_Y, HOUSING_TOP))


def basis(origin, ex, ez):
    """Matrix with local x along ex and local z along ez (both unit, at right angles)."""
    ex, ez = Vector(ex).normalized(), Vector(ez).normalized()
    ey = ez.cross(ex)
    m = Matrix((ex, ey, ez)).transposed().to_4x4()
    m.translation = origin
    return m


def build_p2000t(b, font):
    b.boxes("base", [((-195, 195), (-166, 166), (0, 6))], BASE)
    # the beige shell: wedge under the deck, top cover behind it
    b.prism("shell", [(FRONT[0], 6), (JUNCTION[0], 6), JUNCTION, FRONT], -200, 200, 1.0)
    cover = b.boxes("cover", [((-200, 200), (JUNCTION[0], 170), (6, COVER_TOP))], 1.0)
    yp, z0, z1 = BACK_PANEL
    b.subtract(cover, [((-165, 165), (yp, 175), (z0, z1))])
    b.boxes("back_panel", [((-165, 165), (yp - 0.5, yp + 0.3), (z0, z1))], BASE)
    b.boxes("connectors", [((-130, -95), (yp, yp + 3), (18, 30)), ((-20, 30), (yp, yp + 3), (16, 25)),
                           ((80, 110), (yp, yp + 3), (18, 30))], DARK)
    # louvers: dark slots across the top, ending in slots in both end walls
    b.boxes("louvers", [((-197, 197), (y, y + 3), (COVER_TOP, COVER_TOP + 0.3)) for y in LOUVERS]
            + [((x0, x0 + 0.3), (y, y + 3), (COVER_TOP - 24, COVER_TOP - 3))
               for y in LOUVERS for x0 in (-200.3, 200.0)], 0.40, shade=False)
    b.boxes("power", [((128, 146), (128, 146), (COVER_TOP, COVER_TOP + 3))], DARK)

    deck = deck_matrix()
    b.boxes("panel", [((-199, 199), (1, DECK_LENGTH - 0.5), (-PLATE, 0))], DARK, matrix=deck)

    # cartridge housing, upright: SLOT 1 in front, SLOT 2 behind it
    y0, y1 = HOUSING_Y
    housing = b.boxes("housing", [((-165, -35), (y0, y1), (deck_z(y0) - 30, HOUSING_TOP))], DARK,
                      bevel=1.2)
    b.subtract(housing, [((-152, -48), (y - 12, y + 12), (HOUSING_TOP - 28, HOUSING_TOP + 5))
                         for y in (SLOT1_Y, SLOT1_Y + 36)])
    b.text("label", "P2000T", font, 13,
           Matrix.Translation((-100, y0 - 0.3, (deck_z(y0) + HOUSING_TOP) / 2))
           @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.97)
    for number, y in (("1", SLOT1_Y), ("2", SLOT1_Y + 36)):
        b.text(f"slot{number}", number, font, 11, Matrix.Translation((-41.5, y, HOUSING_TOP + 0.1)),
               0.97)

    # cassette drive, on the deck beside the housing
    u0, u1 = deck_u(y0), deck_u(y1)
    b.boxes("cassette", [((-15, 180), (u0, u1), (0, 3))], DARK, matrix=deck)
    b.boxes("cassette_window", [((5, 165), (u0 + 5, u0 + 24), (3, 3.8))], 0.88, matrix=deck)
    b.boxes("cassette_door", [((95, 165), (u0 + 32, u1 - 6), (3, 4.5)),
                              ((30, 46), (u0 + 45, u0 + 57), (3, 7))], DARK, matrix=deck)
    # keyboard: four rows of fourteen, a row with the space bar, a numeric pad
    pitch, size, keys = 19.0, 15.0, []

    def key(col, row, width=1):
        x0 = -178 + col * pitch
        y0 = 12 + row * pitch
        keys.append(((x0, x0 + size + (width - 1) * pitch), (y0, y0 + size), (0, 6)))

    for row in range(1, 5):
        for col in range(14):
            key(col, row)
    key(0, 0), key(1, 0), key(3, 0, 8), key(12, 0), key(13, 0)
    for row in range(5):
        for col in range(3):
            x0 = 108 + col * pitch
            y0 = 12 + row * pitch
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
