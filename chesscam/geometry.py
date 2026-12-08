import math
from functools import lru_cache

from panda3d.core import (
    Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
    GeomVertexWriter, Material, NodePath, PNMImage, Texture, Triangulator, Vec3,
)


@lru_cache(maxsize=4)
def wood_texture(white=True, board=False):
    size = 256
    image = PNMImage(size, size, 3)
    light = (.88, .69, .43) if white else (.37, .19, .085)
    dark = (.68, .48, .25) if white else (.21, .095, .037)
    if board:
        light = (.81, .65, .43) if white else (.40, .24, .12)
        dark = (.70, .53, .32) if white else (.30, .16, .072)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            bend = .013 * math.sin(math.tau*v) + .006 * math.sin(math.tau*(3*v + u))
            ring = math.sin(math.tau*(u+bend)*23)
            fine = math.sin(math.tau*(u+bend*.6)*91)
            pore = max(0, ring)**12
            amount = min(1, max(0, .78 - .28*pore + .08*fine + .06*math.sin(math.tau*(u*5+v))))
            image.setXel(x, y, *(dark[i]+(light[i]-dark[i])*amount for i in range(3)))
    texture = Texture('maple-grain' if white else 'walnut-grain')
    texture.load(image)
    texture.setWrapU(Texture.WMRepeat)
    texture.setWrapV(Texture.WMRepeat)
    texture.setMinfilter(Texture.FTLinearMipmapLinear)
    texture.setMagfilter(Texture.FTLinear)
    texture.setAnisotropicDegree(4)
    return texture


@lru_cache(maxsize=4)
def _wood_material(white=True, board=False):
    material = Material('satin maple' if white else 'satin walnut')
    material.setSpecular((.23, .20, .16, 1) if not board else (.10, .085, .065, 1))
    material.setShininess(38 if not board else 18)
    return material


def apply_wood(node, white=True, board=False):
    node.setTexture(wood_texture(bool(white), bool(board)), 1)
    node.setMaterial(_wood_material(bool(white), bool(board)), 1)
    node.setColor(1, 1, 1, 1)
    return node


def _dark_detail(node, white):
    material = Material('carved recess')
    shade = (.16, .085, .032, 1) if white else (.045, .022, .009, 1)
    material.setDiffuse(shade)
    material.setAmbient(shade)
    material.setSpecular((0, 0, 0, 1))
    node.setTextureOff(2)
    node.setMaterial(material, 2)


def _writers(name):
    data = GeomVertexData(name, GeomVertexFormat.getV3n3t2(), Geom.UHStatic)
    return data, GeomVertexWriter(data, 'vertex'), GeomVertexWriter(data, 'normal'), GeomVertexWriter(data, 'texcoord')


def _node(name, data, triangles):
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return NodePath(node)


def lathe(name, profile, segments=48):
    data, vertex, normal, uv = _writers(name)
    stride = segments + 1
    for i, (radius, z) in enumerate(profile):
        before, after = profile[max(0, i-1)], profile[min(len(profile)-1, i+1)]
        dr, dz = after[0]-before[0], after[1]-before[1]
        length = math.hypot(dr, dz) or 1
        for j in range(stride):
            a = j * math.tau / segments
            vertex.addData3(radius*math.cos(a), radius*math.sin(a), z)
            normal.addData3(dz/length*math.cos(a), dz/length*math.sin(a), -dr/length)
            uv.addData2(j/segments, z*.7)
    tri = GeomTriangles(Geom.UHStatic)
    for i in range(len(profile)-1):
        for j in range(segments):
            a, b = i*stride+j, i*stride+j+1
            tri.addVertices(a, b, a+stride)
            tri.addVertices(b, b+stride, a+stride)
    return _node(name, data, tri)


def box(name, x, y, z):
    data, vertex, normal, uv = _writers(name)
    tri = GeomTriangles(Geom.UHStatic)
    faces = [((0,0,1),[(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]),
             ((0,0,-1),[(-x,y,-z),(x,y,-z),(x,-y,-z),(-x,-y,-z)]),
             ((0,-1,0),[(-x,-y,-z),(x,-y,-z),(x,-y,z),(-x,-y,z)]),
             ((0,1,0),[(x,y,-z),(-x,y,-z),(-x,y,z),(x,y,z)]),
             ((1,0,0),[(x,-y,-z),(x,y,-z),(x,y,z),(x,-y,z)]),
             ((-1,0,0),[(-x,y,-z),(-x,-y,-z),(-x,-y,z),(-x,y,z)])]
    for i, (n, points) in enumerate(faces):
        for point, tex in zip(points, ((0,0),(1,0),(1,1),(0,1))):
            vertex.addData3(*point)
            normal.addData3(*n)
            uv.addData2(*tex)
        tri.addVertices(i*4, i*4+1, i*4+2)
        tri.addVertices(i*4, i*4+2, i*4+3)
    return _node(name, data, tri)


def _sphere(name, radius, segments=32):
    profile = [(radius*math.sin(math.pi*i/20), radius*(1-math.cos(math.pi*i/20))) for i in range(21)]
    return lathe(name, profile, segments)


def _horse():
    outline = [(.14,.40),(.20,.54),(.18,.76),(.12,.97),(.09,1.12),
               (.015,1.11),(-.045,1.015),(-.18,1.005),(-.34,.91),
               (-.36,.83),(-.30,.785),(-.18,.80),(-.105,.875),
               (-.075,.72),(-.12,.55),(-.17,.40)]
    area = 0
    for index, (y, z) in enumerate(outline):
        next_y, next_z = outline[(index + 1) % len(outline)]
        area += y * next_z - next_y * z
    if area < 0:
        outline.reverse()
    middle_y, middle_z = -.055, .755
    inset = [(middle_y+(y-middle_y)*.88, middle_z+(z-middle_z)*.94) for y,z in outline]
    data, vertex, normal, uv = _writers('carved-knight')
    triangles = GeomTriangles(Geom.UHStatic)
    triangulator = Triangulator()
    for y,z in inset:
        triangulator.addPolygonVertex(triangulator.addVertex(y,z))
    triangulator.triangulate()
    for side in (-1, 1):
        start = vertex.getWriteRow()
        for y,z in inset:
            vertex.addData3(side*.14,y,z)
            normal.addData3(side,0,0)
            uv.addData2((y+.4)*1.5,z)
        for index in range(triangulator.getNumTriangles()):
            a = start + triangulator.getTriangleV0(index)
            b = start + triangulator.getTriangleV1(index)
            c = start + triangulator.getTriangleV2(index)
            if side > 0:
                triangles.addVertices(a, b, c)
            else:
                triangles.addVertices(c, b, a)
    rings=[(-.14,inset),(-.10,outline),(.10,outline),(.14,inset)]
    for ring in range(len(rings)-1):
        x0,shape0=rings[ring]
        x1,shape1=rings[ring+1]
        for i in range(len(outline)):
            j=(i+1)%len(outline)
            points=[(x0,*shape0[i]),(x0,*shape0[j]),(x1,*shape1[j]),(x1,*shape1[i])]
            points.reverse()
            face_normal=(Vec3(*points[1])-Vec3(*points[0])).cross(Vec3(*points[2])-Vec3(*points[0]))
            face_normal.normalize()
            start=vertex.getWriteRow()
            for p in points:
                vertex.addData3(*p)
                normal.addData3(face_normal)
                uv.addData2((p[1]+.4)*1.5,p[2])
            triangles.addVertices(start,start+1,start+2)
            triangles.addVertices(start,start+2,start+3)
    return _node('carved-knight',data,triangles)


@lru_cache(maxsize=12)
def _piece_template(kind, white):
    root = NodePath('piece')
    base = [(0,0),(.27,0),(.315,.025),(.335,.055),(.338,.09),(.323,.125),
            (.295,.15),(.29,.18),(.25,.205),(.235,.23),(.22,.255),(.195,.29)]
    profiles = {
        1: base + [(.15,.34),(.115,.43),(.12,.47),(.195,.49),(.20,.525),(.15,.555),(.125,.58),(0,.58)],
        2: base + [(.19,.33),(.22,.35),(.235,.38),(.225,.41),(.18,.43),(0,.43)],
        3: base + [(.145,.39),(.115,.56),(.14,.61),(.215,.64),(.22,.675),(.16,.71),(.13,.73),(.19,.80),(.205,.86),(.17,.93),(.10,1.015),(0,1.10)],
        4: base + [(.22,.35),(.215,.48),(.21,.61),(.23,.65),(.29,.68),(.30,.72),(.30,.83),(.245,.85),(0,.85)],
        5: base + [(.14,.42),(.11,.62),(.145,.68),(.23,.72),(.24,.755),(.18,.79),(.17,.84),(.265,.98),(.27,1.01),(.19,1.035),(0,1.035)],
        6: base + [(.145,.43),(.12,.65),(.15,.71),(.24,.75),(.25,.79),(.18,.82),(.17,.9),(.22,.94),(.20,1.0),(.11,1.035),(0,1.035)],
    }
    lathe('turned-body',profiles[kind]).reparentTo(root)
    if kind == 1:
        head=_sphere('pawn-head',.165)
        head.reparentTo(root)
        head.setZ(.545)
    elif kind == 2:
        _horse().reparentTo(root)
        for side in (-1,1):
            eye=_sphere('carved-eye',.024,16)
            eye.reparentTo(root)
            eye.setPos(side*.135,-.115,.945)
            _dark_detail(eye,white)
    elif kind == 3:
        cut=box('mitre-groove',.012,.145,.012)
        cut.reparentTo(root)
        cut.setPos(.055,-.035,.96)
        cut.setR(32)
        _dark_detail(cut,white)
    elif kind == 4:
        for i in range(6):
            a=math.tau*i/6
            tooth=box('rook-merlon',.075,.07,.075)
            tooth.reparentTo(root)
            tooth.setPos(.222*math.cos(a),.222*math.sin(a),.895)
            tooth.setH(math.degrees(a))
    elif kind == 5:
        for i in range(8):
            a=math.tau*i/8
            tip=_sphere('crown-bead',.046,16)
            tip.reparentTo(root)
            tip.setPos(.238*math.cos(a),.238*math.sin(a),1.0)
        finial=_sphere('queen-finial',.065,24)
        finial.reparentTo(root)
        finial.setZ(1.015)
    elif kind == 6:
        for size,z in [((.041,.048,.155),1.145),((.14,.048,.041),1.185)]:
            cross=box('king-cross',*size)
            cross.reparentTo(root)
            cross.setZ(z)
    apply_wood(root,white)
    return root


def piece(kind, white):
    holder=NodePath('piece-copy')
    result=_piece_template(kind,bool(white)).copyTo(holder)
    result.detachNode()
    return result
