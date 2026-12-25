"""Blender 2.79 / Python 3.5 worker. Input is data, never generated Python."""
import bpy
import json
import math
import os
import random
import sys
import time
from math import sin, cos, pi
from mathutils import Vector, Matrix

folder = sys.argv[sys.argv.index("--")+1]
path = lambda name: os.path.join(folder, name)
with open(path("plan.json")) as f:
    plan = json.load(f)
modern = bpy.app.version >= (4,5,0)
if modern:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import modern_scene as backend
change = None
if os.path.exists(path("edit.json")):
    with open(path("edit.json")) as f:
        change = json.load(f)
    parent = change["parent"]
    if not parent.replace("-","").isalnum():
        raise ValueError("Invalid scene folder")
    bpy.ops.wm.open_mainfile(filepath=os.path.join(os.path.dirname(folder),parent,"scene.blend"),use_scripts=False)
scene = bpy.context.scene
if not change:
    for ob in list(scene.objects):
        bpy.data.objects.remove(ob,do_unlink=True)


def link(obj):
    if modern:
        scene.collection.objects.link(obj)
    else:
        scene.objects.link(obj)
rng = random.Random(47)
root = None
materials = {}
cache = {}
night = plan["light"] == "night"
sunset = plan["light"] == "sunset"


def checkpoint():
    while bpy.app.background and os.path.exists(path("paused")):
        time.sleep(.08)


def mat(color, style=""):
    if modern:
        return backend.material(color,style,materials)
    key = (color, style)
    if key in materials:
        return materials[key]
    m = bpy.data.materials.new(style or color)
    m.diffuse_color = tuple((int(color[i:i+2],16)/255.)**2.2 for i in (1,3,5))
    m.diffuse_intensity = .92
    m.specular_intensity = .05 if style != "glass" else .6
    m.specular_hardness = 45
    if style == "glow":
        m.emit = 1.65
    if style in ("wood","stone","plaster","grass","cloth","leaf","tile","water"):
        tex = bpy.data.textures.new(style, "CLOUDS")
        tex.noise_scale = {"grass":.05,"leaf":.31,"stone":.25,"cloth":.04,"water":.15}.get(style,.16)
        tex.noise_depth = 2
        slot = m.texture_slots.add()
        slot.texture = tex
        slot.texture_coords = "ORCO"
        slot.scale = (1,1,6) if style=="wood" else (1,4,1) if style=="water" else (1,1,1)
        slot.use_map_normal = True
        slot.normal_factor = .025 if style in ("cloth","plaster") else .09
        slot.blend_type = "MULTIPLY"
        slot.color = (.3,.25,.18)
        slot.diffuse_color_factor = .35
    materials[key] = m
    return m


def mesh(key, verts, faces, smooth=False):
    data = bpy.data.meshes.new(key)
    data.from_pydata(verts, [], faces)
    data.update()
    if smooth:
        for poly in data.polygons:
            poly.use_smooth = True
    return data


def shape(kind, pos, size, color, style="", rot=(0,0,0), bevel=0):
    key = (kind,color,style)
    if key not in cache:
        if kind == "box":
            verts = [(x,y,z) for z in (-.5,.5) for x,y in [(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)]]
            faces = [(3,2,1,0),(4,5,6,7)]+[(i,(i+1)%4,(i+1)%4+4,i+4) for i in range(4)]
            data = mesh(kind,verts,faces)
        else:
            n = 24 if kind=="ball" else 12
            rings = {"ball":[(.5*cos(pi*j/16),.5*sin(pi*j/16)) for j in range(-8,9)],
                     "cone":[(.5,-.5),(.001,.5)],"cylinder":[(.5,-.5),(.5,.5)],
                     "skirt":[(.5,-.5),(.48,-.42),(.25,.45),(.24,.5)],
                     "bough":[(.26,-.5),(.5,-.28),(.43,.19),(.24,.45),(.08,.5)]}[kind]
            verts = [(r*cos(i*2*pi/n),r*sin(i*2*pi/n),z) for r,z in rings for i in range(n)]
            faces = [(j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i)
                     for j in range(len(rings)-1) for i in range(n)]
            last = len(verts)-n
            faces.extend([tuple(reversed(range(n))),tuple(range(last,last+n))])
            data = mesh(kind,verts,faces,kind in ("ball","skirt"))
        data.materials.append(mat(color,style))
        cache[key] = data
    obj = bpy.data.objects.new(style or kind,cache[key])
    link(obj)
    obj.parent = root
    obj["bv_style"] = style
    obj["bv_color"] = color
    obj.location = pos
    obj.scale = size
    obj.rotation_euler = rot
    if bevel:
        mod = obj.modifiers.new("Soft edges","BEVEL")
        mod.width = bevel
        mod.segments = 2
    return obj


def orb(pos, size, color, style=""):
    return shape("ball",pos,size,color,style)


def box(pos, size, color, style="", rot=(0,0,0)):
    return shape("box",pos,size,color,style,rot,.035)


def limb(a,b,r,color,style=""):
    a,b = Vector(a),Vector(b)
    d = b-a
    obj = shape("cylinder",(a+b)/2,(r,r,d.length),color,style)
    obj.rotation_euler = d.to_track_quat("Z","Y").to_euler()
    return obj


def character(adult,color):
    skin, blush, hair = "#bf7953","#bd6545","#342333" if adult else "#482922"
    pants = "#293952"
    h = 1.57 if adult else 1.01
    waist = .92 if adult else .53
    shoulder = 1.3 if adult else .79
    head = .39 if adult else .36
    for side in [-1,1]:
        x = side*(.106 if adult else .085)
        foot = (x,-.038,.063)
        orb(foot,(.143,.254,.122),"#653c31" if adult else "#ac4531","cloth")
        orb((x,-.04,.033),(.147,.26,.057),"#efe3c8")
        limb((x,0,.09),(x*.9,0,waist),.123 if adult else .131,skin if adult else pants,"cloth")
    if adult:
        shape("skirt",(0,0,.64),(.68,.46,.78),color,"cloth")
        shape("cylinder",(0,0,.967),(.357,.282,.058),"#9b5229","wood")
        orb((0,-.143,.97),(.085,.022,.065),"#eeb251")
    orb((0,0,(waist+shoulder)*.5),(.44 if adult else .36,.316 if adult else .273,
                                      .535 if adult else .414),color,"cloth")
    limb((0,0,shoulder),(0,0,h),.144,skin)
    for side in [-1,1]:
        sx = side*(.195 if adult else .155)
        inner = side == (1 if adult else -1)
        elbow = (sx*1.45,-.038,shoulder-(.274 if adult else .17))
        hand = (side*(.356 if adult else .348),-.115,.835 if adult else .865) if inner else (
                sx*1.35,-.095,shoulder-(.504 if adult else .352))
        if inner and not adult:
            elbow = (.73*hand[0],-.075,.708)
        a = (sx,0,shoulder)
        orb(a,(.151,.166,.161),color,"cloth")
        limb(a,elbow,.139 if adult else .125,color,"cloth")
        orb(elbow,(.129,.129,.13),color,"cloth")
        limb(elbow,hand,.089 if adult else .078,skin)
        orb(hand,(.106,.096,.13),skin)
    # Round cheeks, eyelids, highlights and sculpted hair.
    orb((0,-.018,h),(head,.367,.43 if adult else .38),skin)
    for side in [-1,1]:
        orb((side*head*.476,-.025,h-.017),(.075,.05,.09),skin)
        x = side*.075
        orb((x,-.185,h+.006),(.054,.031,.066),"#fff3db")
        orb((x+.005,-.202,h+.005),(.037,.017,.049),"#38201d")
        orb((x+.011,-.212,h+.016),(.012,.008,.014),"#ffffff","glow")
        limb((x-.031,-.187,h+.062),(x+.031,-.186,h+.065-side*.007),.012,hair)
        orb((side*.105,-.165,h-.036),(.053,.017,.027),blush)
        if adult:
            orb((side*.191,-.056,h-.073),(.027,.025,.055),"#f8be55")
    orb((0,-.201,h-.032),(.04,.036,.043),skin)
    for i in range(-4,4):
        def lip(j):
            return (j*.011,-.191+.00042*j*j,h-.08+.00085*j*j)
        limb(lip(i),lip(i+1),.009,"#7b3429")
    orb((0,.025,h+.09),(head+.048,.397,.304),hair)
    if adult:
        orb((0,.122,h-.065),(.43,.241,.55),hair)
        orb((-.06,.084,h+.248),(.237,.229,.21),hair)
    for i in range(11):
        x = (i-5)*.034
        z = h+.128-.049*sin(i*.57)-.038*abs(i-5)/5
        orb((x,-.132+.004*(i-5)**2,z),(.107,.11,.127),hair)
    if adult:
        for i in [-1,1]:
            orb((i*.179,0,h+.004),(.089,.208,.31),hair)
        for i in range(9):
            orb(((i-4)*.035,-.148,1.295+.004*(i-4)**2),(.024,.024,.024),"#efd68c")


def cottage(color):
    box((0,0,1.24),(3.9,2.9,2.48),color,"plaster")
    box((0,0,.16),(4,3,.32),"#8a7665","stone")
    yield "Set the foundation and walls"
    for side in (-1,1):
        for j in range(9):
            box((0,side*(.1+j*.189),3.48-j*.122),(4.37,.279,.146),
                ["#a44330","#b64c32","#983827"][j%3],"tile",(-side*.574,0,0))
        for i in range(11):
            box((side*1.944,0,2.49+.088*i),(.054,2.9-i*.26,.102),color,"wood")
        x = side*1.21
        box((x,-1.487,1.35),(.869,.109,1.144),"#513427","wood")
        for j in [-1,1]:
            for k in [-1,1]:
                box((x+j*.185,-1.55,1.35+k*.257),(.316,.028,.46),"#ffcd79","glow")
        box((x,-1.58,.77),(1,.27,.09),"#73422b","wood")
        box((side*1.9,-1.47,1.24),(.139,.157,2.48),"#714328","wood")
    yield "Lay roof tiles and frame the windows"
    box((0,-1.5,.981),(.904,.178,1.94),"#462b21","wood")
    for i in range(6):
        box(((i-2.5)*.132,-1.604,.94),(.126,.053,1.86),"#366463","wood")["bv_part"]="door"
    orb((.281,-1.672,1),(.092,.095,.092),"#ffbc56")
    box((0,-1.748,.082),(1.22,.51,.164),"#918575","stone")
    box((1.298,.53,3.324),(.469,.458,1.42),"#986048","stone")
    box((1.298,.53,4.048),(.567,.556,.144),"#8a4a38","tile")


def tree(color,pine):
    limb((0,0,0),(0,0,2.87),.243,"#65412b","wood")
    if pine:
        for i in range(4):
            shape("cone",(0,0,1.6+i*.615),(2.4-.392*i,2.4-.392*i,1.817),color,"leaf")
    else:
        for i in range(14):
            theta = i*2.4
            p = (.889*cos(theta),.889*sin(theta),2.323+i*.112)
            limb((0,0,p[2]-1.3),p,.091,"#70442b","wood")
            orb(p,(1.475,1.431,1.388),[color,"#6b913c","#8ca943",color][i%4],"leaf")
        orb((0,0,3.757),(1.98,1.88,1.5),color,"leaf")


def flower():
    limb((0,0,0),(0,0,.236),.013,"#508542")
    for i in range(5):
        orb((.045*cos(i*1.257),.045*sin(i*1.257),.226),(.069,.062,.052),"#fff0cd")
    orb((0,0,.246),(.066,.065,.055),"#f9af21")


def ship():
    """Broadside galleon, laid out along local X. The bow points toward +X."""
    brown, oak, ink, brass, red = "#67341e", "#ac6938", "#18222d", "#efb449", "#942b22"
    flax, rope = "#fae4b5", "#413125"

    style=plan.get("ship_style")
    if style:
        brown=style["hull"]
        ink=style["sail"]
        red=ink
        brass="#927342"
    def panel(name,verts,faces,color,smooth=False):
        data=mesh(name,verts,faces,smooth)
        data.materials.append(mat(color))
        o=bpy.data.objects.new(name,data)
        link(o)
        o.parent=root
        if name in ("Wind-filled sail","Jib","Swallowtail pennant"):
            mod=o.modifiers.new("Cloth thickness","SOLIDIFY")
            mod.thickness=.014
            mod.offset=0
        return o

    def line(a,b,d=.024,c=rope):
        return limb(a,b,d,c)

    stations=[(-4.24,.93,.58),(-3.55,1.19,.39),(-2.45,1.35,.12),(-1,1.42,0),
              (1.15,1.4,0),(2.36,1.24,.06),(3.4,.79,.28),(4.41,.035,.75)]
    levels=[(-.42,.52),(.24,.84),(.5,.94),(.59,.96),(1.13,1),(1.22,1.01),
            (1.39,1),(1.47,1.02)]
    def edge(i,j,s):
        x,w,rise=stations[i]
        z,p=levels[j]
        return (x+rise*.46*(z-1),s*w*p,z+rise)

    # Shared vertices across the deck, keel, sides, bow and stern.
    import bmesh
    verts=[edge(i,j,side) for i in range(8) for j in range(8) for side in (-1,1)]
    faces=[]
    colors=[]
    def plate(face,color):
        faces.append(face)
        colors.append(color)
    for i in range(7):
        v=16*i
        plate((v,v+1,v+17,v+16),brown)
        plate((v+14,v+30,v+31,v+15),oak)
        for j,c in enumerate([brown,oak,brass,ink,brass,red,brass]):
            n=v+2*j
            plate((n,n+16,n+18,n+2),c)
            plate((n+1,n+3,n+19,n+17),c)
    for j in range(7):
        n=2*j
        plate((n,n+2,n+3,n+1),brown)
        n+=112
        plate((n,n+1,n+3,n+2),brown)
    hull=mesh("Hull",verts,faces)
    palette=[brown,oak,brass,ink,red]
    for c in palette:
        hull.materials.append(mat(c))
    for face,c in zip(hull.polygons,colors):
        face.material_index=palette.index(c)
    bm=bmesh.new()
    bm.from_mesh(hull)
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    if not all(e.is_manifold and e.is_contiguous for e in bm.edges) or bm.faces[1].normal.z<=0 or abs(bm.calc_volume())<1:
        raise ValueError("Invalid hull topology")
    bm.free()
    body=bpy.data.objects.new("Hull",hull)
    link(body)
    body.parent=root
    yield "Connect the keel, hull, deck, bow and stern"
    for side in [-1,1]:
        for j in (2,5,7):
            for i in range(7):
                line(edge(i,j,side),edge(i+1,j,side),.047,brass)
        for i in range(7):
            a=Vector(edge(i,7,side))
            b=Vector(edge(i+1,7,side))
            up=Vector((0,0,.39))
            line(a+up,b+up,.07,oak)
            line(a+up*.55,b+up*.55,.032,brass)
            for t in (0,.33,.66):
                v=a.lerp(b,t)
                line(v,v+up,.055,brown)
        yield "Fit the brass trim and rails"
        for x in [-2.75,-1.92,-1.09,-.26,.57,1.4,2.23]:
            w=1.427-max(0,abs(x)-1.25)*.11
            z=.875+.08*max(0,abs(x)-1.5)
            box((x,side*w,z),(.468,.09,.438),brass)
            box((x,side*(w+.051),z),(.405,.081,.377),"#100e12")
            line((x,side*w,z),(x,side*(w+.335),z),.182,"#41434c")
            line((x,side*(w+.33),z),(x,side*(w+.385),z),.218,ink)
            box((x,side*(w+.09),z+.243),(.48,.24,.048),red,rot=(-.3*side,0,0))
        yield "Install the cannons on the "+("near side" if side<0 else "far side")
    for x in (-1.67,1.04):
        box((x,0,1.53),(.84,.96,.12),brown)
        for i in range(6):
            box((x-.35+i*.14,0,1.607),(.06,.89,.04),oak)
    yield "Fit raised deck hatches"
    box((-3.47,0,2.11),(1.56,2.07,.96),brown,"wood")
    box((-3.5,0,2.61),(1.78,2.29,.126),brass)
    box((-3.5,0,2.7),(1.82,2.34,.108),ink)
    for s in [-1,1]:
        for x in [-4,-3.65,-3.3,-2.95]:
            box((x,s*1.056,2.265),(.306,.067,.457),brass)
            box((x,s*1.095,2.265),(.229,.046,.355),"#ffb84d","glow")
            box((x,s*1.128,2.26),(.026,.022,.366),brown)
        line((-4.25,s,2.77),(-4.25,s,3.21),.07,brass)
        orb((-4.25,s,3.22),(.212,.212,.288),"#ffcc73","glow")
        shape("cone",(-4.25,s,3.412),(.273,.273,.17),ink)
    yield "Build the cabin and lanterns"
    line((3.33,0,1.53),(6.13,0,2.83),.141,oak)
    line((4.13,0,.72),(6.13,0,2.83))
    for s in [-1,1]:
        line((3.36,s*.76,1.72),(5.99,0,2.77))

    def sail(x,top,wide,tall,c,emblem=False):
        def point(u,v,front=0):
            a=wide*u*(.49+.09*v)
            curve=sin(pi*v)*(.55-.135*u*u)
            return (x+a*.892+.35*curve,-.113+a*.45-curve-front,
                    top-v*tall+.18*v*(1-u*u)-.06*(1-u*u))
        def fabric(name,fn,n,m,color):
            vs=[fn(i/n,j/m) for j in range(m+1) for i in range(n+1)]
            fs=[(j*(n+1)+i,j*(n+1)+i+1,(j+1)*(n+1)+i+1,(j+1)*(n+1)+i)
                for j in range(m) for i in range(n)]
            panel(name,vs,fs,color,True)
        fabric("Wind-filled sail",lambda a,b:point(a*2-1,b),22,14,c)
        line(point(-1.19,0),point(1.19,0),.073,oak)
        for u in [-1,1]:
            line(point(u,1),(x+.3,u*1.14,1.86),.017)
            for j in range(8):
                line(point(u,j/8),point(u,(j+1)/8),.022,brass)
        for y in (.033,.944):
            fabric("Sail edging",lambda a,b:point(a*2-1,y+b*.022,.019),22,1,brass if emblem else red)
        if emblem:
            def disc(cx,cy,rx,ry,offset,col):
                fabric("Jolly Roger",lambda a,b:point(cx+rx*b*cos(a*2*pi),cy+ry*b*sin(a*2*pi),offset),28,5,col)
            for s in [-1,1]:
                fabric("Crossbones",lambda a,b:point(-.44+.88*a,.717+s*.186*(a-.5)+.036*b,.033),14,2,flax)
                for xx in [-1,1]:
                    disc(xx*.44,.735+s*xx*.093,.046,.034,.046,flax)
            disc(0,.364,.362,.196,.044,flax)
            for s in [-1,1]:
                disc(s*.152,.394,.087,.055,.073,ink)
            disc(0,.471,.037,.036,.074,ink)
            for i in range(-2,3):
                fabric("Teeth",lambda a,b:point(i*.079+.061*(a-.5),.507+.092*b,.051),2,2,flax)

    yield "Extend the bowsprit"
    for x,h,w in [(-2.81,5.77,2.12),(-.32,7.74,3.28),(2.13,6.19,2.29)]:
        if style:
            h=3.3+(h-3.3)*style["height"]
        line((x,0,1.33),(x,0,h),.142,brown)
        mast="mizzenmast" if x < -2 else ("mainmast" if x < 0 else "foremast")
        perch=h-2.16
        shape("cylinder",(x,0,perch),(.61,.61,.252),brown)
        shape("cylinder",(x,0,perch+.12),(.68,.68,.049),brass)
        for s in [-1,1]:
            for j in [-1,1]:
                line((x+.61*j,1.17*s,1.76),(x+.066*j,0,perch),.021)
            for i in range(1,11):
                t=i/12
                line((x-.61+.544*t,s*1.17*(1-t),1.76+(perch-1.76)*t),
                     (x+.61-.544*t,s*1.17*(1-t),1.76+(perch-1.76)*t),.014)
        yield "Raise the "+mast+" and rope ladders"
        sail(x,perch-.14,w,perch-(2.49 if x< -2 else 2.29),ink if style or w>3 else flax,w>3 and not style)
        yield "Curve the lower sail on the "+mast
        sail(x,h-.48,w*.74,1.46,red if style or x<0 else flax)
        line((x,0,h-.4),(x,0,h+.085),.042,brass)
        panel("Swallowtail pennant",[(x,0,h),(x-1,-.08,h+.07),(x-.69,-.05,h-.126),
              (x-1.06,-.09,h-.36),(x,0,h-.36)],[(0,1,2,3,4)],red if x!=-.32 else ink)
        yield "Attach topsail and pennant to the "+mast
    rear,main,fore=[3.3+(v-3.3)*(style["height"] if style else 1) for v in (5.77,7.74,6.19)]
    line((-2.81,0,rear-.05),(-.32,0,main-.07))
    line((-.32,0,main-.07),(2.13,0,fore-.05))
    line((2.13,0,fore-.05),(6.13,0,2.83))
    panel("Jib",[(3.03,0,fore-1),(3.59,-.25,2.24),(5.74,0,2.83)],[(0,1,2)],ink if style else flax)


def ocean():
    n=144
    def height(x,y):
        return .062*sin(3*y+.7*sin(1.9*x))+.042*sin(4.1*x+5*y)+.019*cos(7*x-4*y)
    verts=[((i-n/2)*.22,(j-n/2)*.22,height((i-n/2)*.22,(j-n/2)*.22)) for j in range(n) for i in range(n)]
    faces=[(i,i+1,i+n+1,i+n) for i in range(n*(n-1)) if (i+1)%n]
    data=mesh("Waves",verts,faces,True)
    ob=bpy.data.objects.new("Open sea",data)
    link(ob)
    data.materials.append(mat("#096982","water"))
    box((0,0,-.34),(400,400,.22),"#145771","water")
    for s in [-1,1]:
        for i in range(68):
            x=rng.uniform(-6.6,4)
            y=s*(1.43-.33*max(x-1.38,0)+.26*max(-x-3,0)+rng.uniform(-.1,.34))
            orb((x,y,height(x,y)+.026),(rng.uniform(.09,.44),.087,.056),"#b0e5dd")


def asset(kind,color):
    if kind=="ship":
        yield from ship()
        return
    if modern and backend.import_asset(kind,root):
        return
    if kind in ("castle","tower"):
        positions=[(0,0)] if kind=="tower" else [(-1.8,-1),(1.8,-1),(-1.8,1),(1.8,1)]
        for a,b in positions:
            shape("cylinder",(a,b,1.72),(1.3,1.3,3.44),color,"stone")
            shape("cylinder",(a,b,3.4),(1.46,1.46,.27),color,"stone")
            for i in range(10):
                angle=i*pi/5
                box((a+.64*cos(angle),b+.64*sin(angle),3.68),(.23,.24,.31),color,"stone",(0,0,angle))
            for z in (1.44,2.57):
                box((a,b-.653,z),(.11,.03,.46),"#211510")
        if kind=="castle":
            box((0,0,1.16),(3.7,2.22,2.32),color,"stone")
            box((0,0,1.88),(1.74,1.6,3.76),color,"brick")
            shape("cone",(0,0,4.5),(2.54,2.54,1.58),"#544355","tile")
            if not modern or not backend.import_asset("doorway",root):
                box((0,-1.14,.93),(1.22,.12,1.86),"#743e21","wood")
            else:
                for child in root.children:
                    if child.name.startswith("large_castle_door"):
                        child.location.y-=1.16
        return
    if kind=="bridge":
        for j in range(-9,10):
            box((j*.264,0,.34-.003*j*j),(.26,1.3,.18),color,"wood")
            if j%3==0:
                for y in [-.61,.61]:
                    box((j*.264,y,.54),(.1,.1,1.08),color,"wood")
        for y in [-.61,.61]:
            box((0,y,1.06),(5.1,.12,.11),color,"wood")
        return
    if kind=="windmill":
        shape("skirt",(0,0,1.7),(2.18,2.18,3.4),color,"plaster")
        shape("cone",(0,0,3.86),(1.63,1.63,1.1),"#934027","tile")
        for i in range(4):
            a=.48+i*pi/2
            box((cos(a),-1.18,2.5+sin(a)),(1.94,.09,.31),"#e8c88b","wood",(0,-a,0))
        orb((0,-1.26,2.5),(.38,.27,.38),"#52321e")
        return
    if kind=="lamp":
        limb((0,0,0),(0,0,2.8),.09,"#333442")
        orb((0,0,2.85),(.32,.32,.42),"#ffcb7f","glow")
        return
    if kind in ("palm","jacaranda"):
        tree(color,False)
        return
    if kind in ("mother","boy"):
        character(kind=="mother",color)
    elif kind == "house":
        yield from cottage(color)
    elif kind in ("pine","tree"):
        tree(color,kind=="pine")
    elif kind == "fence":
        for i in range(7):
            box((i*.49-1.47,0,.454),(.119,.146,.908),color,"wood")
        for z in (.295,.709):
            box((0,0,z),(3.08,.088,.116),color,"wood")
    elif kind == "flower":
        flower()
    elif kind == "mountain":
        shape("cone",(0,0,1.55),(4.21,4.21,3.1),color,"stone")
        shape("cone",(0,0,2.705),(1.117,1.117,.831),"#fff7e1","stone")
    elif kind == "rock":
        shape("bough",(0,0,.35),(1,.8,.76),color,"stone")
    else:
        shape(kind,(0,0,0),(1,1,1),color,"plaster",bevel=.045 if kind=="box" else 0)


def terrain():
    if plan["terrain"]=="ocean":
        ocean()
        return
    if modern:
        backend.landscape(plan,box,orb,shape,rng)
        return
    island = plan["terrain"]=="island"
    if plan["terrain"]=="studio":
        box((0,0,-.12),(100,100,.23),"#e7dfd0","plaster")
        return
    if island:
        box((0,0,-.72),(85,85,.3),"#218399","water")
        shape("cylinder",(0,0,-.35),(13,11,.45),"#edc686","stone")
        shape("cylinder",(0,0,-.163),(11.9,10.15,.316),"#869849","grass")
    else:
        box((0,0,-.194),(82,82,.38),"#859447","grass")
        for i in range(17):
            orb((rng.uniform(-18,18),rng.uniform(11,19),-.423),(12,8,rng.uniform(4,11)),
                rng.choice(["#56734b","#748657","#8a994e"]),"leaf")
        for i in range(27):
            x,y = rng.uniform(-16,16),rng.uniform(7,11)
            shape("cone",(x,y,2.16),(3,3,rng.uniform(4,8)),"#365740","leaf")
    for i in range(600):
        x,y = rng.uniform(-5.2,5.2),rng.uniform(-3.42,4.19)
        if island and (x/5.8)**2+(y/4.92)**2>.95:
            continue
        if abs(x-.5*sin(y)) < .83:
            orb((x,y,.001),(.432,.302,.033),rng.choice(["#c7a570","#d9b981","#b39164"]),"stone")
        else:
            if i%17==0:
                for j in range(4):
                    orb((x+.031*sin(j*1.57),y+.032*cos(j*1.57),.117),(.054,.057,.044),"#fff0ca")
                orb((x,y,.139),(.04,.04,.032),"#ffb32e")
            shape("cone",(x,y,.068),(.05,.048,rng.uniform(.13,.26)),
                  rng.choice(["#768734","#b6bd46","#446833"]),"",(0,rng.uniform(-.5,.5),0))


def relief():
    depth = bpy.data.images.load(path("depth.png"))
    depth.colorspace_settings.name = "Non-Color"
    w,h = depth.size
    a = list(depth.pixels)
    width = 9.
    height = width*h/w
    verts = [(width*(x/(w-1)-.5),height*(y/(h-1)-.5),1.5*a[(x+y*w)*4])
             for y in range(h) for x in range(w)]
    faces = [(i,i+1,i+w+1,i+w) for i in range(w*(h-1)) if (i+1)%w]
    data = mesh("Reference depth",verts,faces,True)
    ob = bpy.data.objects.new("Editable relief",data)
    link(ob)
    if modern:
        data.uv_layers.new()
    else:
        data.uv_textures.new()
    layer = data.uv_layers.active
    for i,loop in enumerate(data.loops):
        j = loop.vertex_index
        layer.data[i].uv = ((j%w)/(w-1),(j//w)/(h-1))
    m = bpy.data.materials.new("Reference photo")
    if modern:
        m.use_nodes=True
        nodes=m.node_tree.nodes
        links=m.node_tree.links
        tex=nodes.new("ShaderNodeTexImage")
        tex.image=bpy.data.images.load(path("reference.png"))
        tex.image.pack()
        emission=nodes.new("ShaderNodeEmission")
        links.new(tex.outputs[0],emission.inputs[0])
        links.new(emission.outputs[0],nodes.get("Material Output").inputs[0])
    else:
        tex = bpy.data.textures.new("Reference","IMAGE")
        tex.image = bpy.data.images.load(path("reference.png"))
        tex.image.pack()
        slot = m.texture_slots.add()
        slot.texture = tex
        slot.texture_coords = "UV"
        m.use_shadeless = True
    data.materials.append(m)
    return max(width,height*1.6)*1.03


def sun(direction,energy,color,shadow):
    lamp = bpy.data.lamps.new("Sun","SUN")
    lamp.energy = energy
    lamp.color = color
    lamp.shadow_method = "RAY_SHADOW" if shadow else "NOSHADOW"
    obj = bpy.data.objects.new("Sun",lamp)
    scene.objects.link(obj)
    obj.rotation_euler = Vector(direction).to_track_quat("-Z","Y").to_euler()


def setup(width,photo):
    if modern:
        backend.environment(scene,plan)
        if photo:
            scene.view_settings.look="None"
            scene.view_settings.view_transform="Standard"
    else:
        old_sky()


def old_sky():
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    world.horizon_color = (.034,.055,.14) if night else (.76,.82,.92)
    world.zenith_color = (.038,.114,.21) if night else (.32,.54,.82)
    world.use_sky_blend = True
    world.light_settings.use_environment_light = False
    world.light_settings.environment_energy = .18 if night else .53
    world.light_settings.use_ambient_occlusion = False
    fill = bpy.data.lamps.new("Skylight","HEMI")
    fill.energy = .27 if night else .78
    fill.color = (.48,.64,1) if night else (.85,.91,1)
    soft = bpy.data.objects.new("Skylight",fill)
    scene.objects.link(soft)
    soft.rotation_euler = Vector((-.45,1,-.57)).to_track_quat("-Z","Y").to_euler()
    sun((.66,.42,-.82),.52 if night else 1.19,(.47,.61,1) if night else (1,.778,.54) if sunset else (1,.964,.884),True)
    sun((-.36,-.736,-.63),.6,(1,.68,.33) if sunset else (.7,.82,1),False)


def view(width,photo):
    camera = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera",camera)
    link(cam)
    scene.camera = cam
    if photo:
        cam.location = (0,0,18)
        camera.type = "ORTHO"
        camera.ortho_scale = width
    else:
        target = Vector((0,0,0.956 if width<6 else 1.3))
        if plan["terrain"]=="ocean":
            camera.lens=47
            cam.location=(9,-16,11)
            target=Vector((.25,0,3.63))
        elif plan["terrain"]=="island":
            camera.type = "ORTHO"
            camera.ortho_scale = max(19,width)
            cam.location = (5,-16,15)
            target = Vector((0,0,.48))
        else:
            camera.lens = 44
            cam.location = (width*.185,-width*1.24,1.2+width*.196)
        cam.rotation_euler = (target-cam.location).to_track_quat("-Z","Y").to_euler()
    if modern:
        scene.render.filepath = path("preview.png")
        return
    for area in bpy.context.screen.areas:
        if area.type=="VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
            area.spaces.active.viewport_shade = "MATERIAL"
            area.spaces.active.show_floor = False
            area.spaces.active.show_relationship_lines = False
    scene.render.engine = "BLENDER_RENDER"
    scene.render.resolution_percentage = 100
    scene.render.resolution_x = 960
    scene.render.resolution_y = 600
    scene.render.antialiasing_samples = "5"
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = path("preview.png")


def fit_subjects():
    """Back off the camera if a requested focal object crosses a frame edge."""
    from bpy_extras.object_utils import world_to_camera_view
    cam=scene.camera
    groups=[o for o in scene.objects if "bv_id" in o]
    people=[o for o in groups if o["bv_kind"] in ("mother","boy")]
    buildings=[o for o in groups if o["bv_kind"] in ("house","castle","windmill","tower","bridge")]
    focal=people or buildings or groups[:1]
    corners=[]
    for obj in focal:
        for child in obj.children:
            if child.type=="MESH":
                for co in child.bound_box:
                    if modern:
                        corners.append(child.matrix_world @ Vector(co))
                    else:
                        corners.append(child.matrix_world * Vector(co))
    if not corners:
        return
    for attempt in range(11):
        points=[world_to_camera_view(scene,cam,c) for c in corners]
        if all(.04<p.x<.96 and .06<p.y<.94 and p.z>0 for p in points):
            break
        if attempt<10:
            if cam.data.type=="ORTHO":
                cam.data.ortho_scale*=1.085
            else:
                cam.data.lens/=1.085
    scene["bv_framing_steps"]=attempt
    scene["bv_framing_ok"]=all(0<p.x<1 and 0<p.y<1 and p.z>0 for p in points)


def make_group(index, spec):
    global root
    kind,x,y,z,sx,sy,sz,angle,color=spec
    checkpoint()
    root=bpy.data.objects.new("BV "+kind,None)
    root["bv_kind"]=kind
    root["bv_id"]=index
    link(root)
    if modern:
        root.empty_display_size=.001
    else:
        root.empty_draw_size=.001
    root.location=(x,y,z)
    root.scale=(sx,sy,sz)
    root.rotation_euler.z=math.radians(angle)
    yield from asset(kind,color)
    root=None


def apply_edit(edit):
    target=edit["target"]
    if edit["op"]=="add":
        yield from make_group(len(plan["items"])-1,plan["items"][-1])
        return
    changed=0
    for group in list(scene.objects):
        kind=group.get("bv_kind")
        if not kind or (target!=kind and not (kind=="house" and target in ("roof","door"))):
            continue
        if edit["op"]=="move":
            group.location[edit["axis"]]+=edit["value"]
            changed+=1
            continue
        for obj in group.children:
            if obj.type!="MESH" or not obj.material_slots:
                continue
            style=obj.get("bv_style","")
            if target=="roof" and (style!="tile" or obj.get("bv_color")=="#8a4a38"):
                continue
            if target=="door" and obj.get("bv_part")!="door":
                continue
            if target=="house" and style!="plaster":
                continue
            if target in ("mother","boy") and style!="cloth":
                continue
            slot=obj.material_slots[0]
            slot.link="OBJECT"
            slot.material=mat(edit["value"],style if style in ("cloth","tile","wood","plaster") else "")
            obj["bv_color"]=edit["value"]
            changed+=1
    if not changed:
        raise ValueError("No matching editable part for "+target)


photo=plan["terrain"]=="reference"
live = not bpy.app.background


def frame_view():
    if not live:
        return
    for area in bpy.context.screen.areas:
        if area.type == "VIEW_3D":
            space = area.spaces.active
            view3d=space.region_3d
            view3d.view_perspective = "PERSP"
            ship_scene=plan["terrain"]=="ocean"
            focus=Vector((.35,0,3.45) if ship_scene else (0,0,0 if photo else 1.1))
            eye=Vector((.67,-1,.57) if not photo else (.3,-.6,1))
            view3d.view_rotation=(-eye).to_track_quat("-Z","Y")
            view3d.view_location=focus
            view3d.view_distance=13.8 if ship_scene else max(7,plan["width"]*1.12)
            if modern:
                space.shading.type = "SOLID"
                space.shading.color_type = "MATERIAL"
                space.overlay.show_overlays = False
                space.shading.show_cavity = True
                space.shading.cavity_type = "BOTH"
            else:
                space.viewport_shade = "SOLID"
                space.show_only_render = True


def show_reference():
    # Use an existing editor in the new window. The user's working file is untouched.
    area=next((a for a in bpy.context.screen.areas if a.type=="PROPERTIES"),None)
    if area is None:
        return
    img=bpy.data.images.load(path("reference.png"))
    img.pack()
    area.type="IMAGE_EDITOR"
    area.spaces.active.image=img
    if modern:
        area.spaces.active.show_region_ui=False
        area.spaces.active.show_region_toolbar=False
    area.tag_redraw()
    yield "Open the selected reference beside the viewport"
    region=next((r for r in area.regions if r.type=="WINDOW"),None)
    if region:
        try:
            if modern:
                with bpy.context.temp_override(area=area,region=region):
                    bpy.ops.image.view_all(fit_view=True)
            else:
                override=bpy.context.copy()
                override.update(area=area,region=region,space_data=area.spaces.active)
                bpy.ops.image.view_all(override,fit_view=True)
        except (RuntimeError,TypeError):
            print("Using default image zoom")


def stages():
    if live and os.path.isfile(path("reference.png")):
        yield from show_reference()
    if change:
        frame_view()
        yield "Open the previous scene"
        yield from apply_edit(change)
        scene.render.filepath=path("preview.png")
        yield "Apply the edit to "+change["target"]
    else:
        width = relief() if photo else plan["width"]
        setup(width,photo)
        view(width,photo)
        frame_view()
        if photo:
            yield "Map the image onto the depth mesh"
        else:
            terrain()
            yield "Build the "+plan["terrain"]+" base"
            for idx,spec in enumerate(plan["items"]):
                yield from make_group(idx,spec)
                yield "Finish "+spec[0]+" ("+str(idx+1)+" of "+str(len(plan["items"]))+")"
    checkpoint()
    if modern:
        bpy.context.view_layer.update()
        if change:
            prior=os.path.join(os.path.dirname(folder),parent,"credits.json")
            if os.path.exists(prior):
                with open(prior) as credits:
                    backend.used.update(url.split("/")[-1] for url in json.load(credits))
        with open(path("credits.json"),"w") as out:
            json.dump(["https://polyhaven.com/a/"+n for n in sorted(backend.used)],out)
    else:
        scene.update()
    if not photo and not change:
        fit_subjects()
    if any(item[0]=="ship" for item in plan["items"]):
        yield "Export the ship without the ocean"
        import runpy
        export=runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)),"ship_export.py"))
        for group in scene.objects:
            if group.get("bv_kind")=="ship":
                filename="ship.glb" if group["bv_id"]==0 else "ship-{}.glb".format(group["bv_id"])
                export["write_ship"](group,path(filename),modern)
    yield "Check framing and save the scene"
    bpy.ops.wm.save_as_mainfile(filepath=path("scene.blend"))
    if not live:
        bpy.ops.render.render(write_still=True)
        checkpoint()
        bpy.ops.wm.open_mainfile(filepath=path("scene.blend"))
    objects = list(bpy.context.scene.objects)
    groups = [o for o in objects if o.type=="EMPTY" and "bv_id" in o and len(o.children)]
    with open(path("verified.tmp"),"w") as f:
        json.dump({"framing_steps":bpy.context.scene.get("bv_framing_steps",0),"framing_ok":bool(bpy.context.scene.get("bv_framing_ok",True)),"groups":[[o["bv_id"],o["bv_kind"]] for o in groups],"items":len(groups),"meshes":sum(o.type=="MESH" for o in objects)},f)
    os.replace(path("verified.tmp"),path("verified.json"))


class BV_OT_live_build(bpy.types.Operator):
    bl_idname = "blendvoice.live_build"
    bl_label = "BlendVoice live build"

    def invoke(self, context, event):
        self.steps = stages()
        self.due = time.monotonic() + .25
        self.number = 0
        self.timer = context.window_manager.event_timer_add(.05, window=context.window)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def label(self, context, text):
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                area.header_text_set(text)
                area.tag_redraw()

    def modal(self, context, event):
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        try:
            if os.path.exists(path("stop")) or context.scene != scene:
                raise StopIteration
            if time.monotonic() < self.due or os.path.exists(path("paused")):
                return {"PASS_THROUGH"}
            title = next(self.steps)
            self.number += 1
            text = "Step {}   {}".format(self.number,title)
            self.label(context,text)
            with open(path("steps.txt"),"a") as out:
                print(text,file=out)
            self.due = time.monotonic() + (1.8 if os.path.exists(path("slow")) else .16)
            return {"PASS_THROUGH"}
        except StopIteration:
            pass
        except Exception:
            import traceback
            with open(path("error.txt"),"w") as out:
                traceback.print_exc(file=out)
        context.window_manager.event_timer_remove(self.timer)
        self.label(context,None)
        return {"FINISHED"}


if live:
    prefs = bpy.context.preferences if modern else bpy.context.user_preferences
    prefs.view.show_splash = False
    bpy.utils.register_class(BV_OT_live_build)
    bpy.ops.blendvoice.live_build("INVOKE_DEFAULT")
else:
    for _ in stages():
        pass
