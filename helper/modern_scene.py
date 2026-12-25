"""Portable Blender 4.5 worker support. Imported only by the Blender worker."""
import bpy
from pathlib import Path
from mathutils import Vector

LIB = Path(__file__).resolve().parents[1] / ".models" / "outdoors"
TEXTURES = dict(grass="grass_ground", wood="brown_planks_03", stone="castle_brick_01",
                plaster="clay_plaster", tile="clay_roof_tiles", sand="coast_sand_01",
                paving="cobblestone_03", brick="brick_wall_005", bark="bark_brown_01")
MODELS = dict(tree=("tree_small_02",4.1), pine=("pine_sapling_small",3.5),
              palm=("island_tree_01",4.8), lamp=("street_lamp_01",3.4),
              doorway=("large_castle_door",2.15),jacaranda=("jacaranda_tree",5.2))
assets = {}
used = set()


def texture(name, filename):
    path=LIB/name/filename
    if not path.is_file():
        return None
    used.add(name)
    image=bpy.data.images.load(str(path),check_existing=True)
    if filename in ("Rough.jpg","nor_gl.jpg"):
        image.colorspace_settings.name="Non-Color"
    if not image.packed_file:
        image.pack()
    return image


def material(color,style,registry):
    if (color,style) in registry:
        return registry[color,style]
    m=bpy.data.materials.new((style or "paint")+" "+color)
    registry[color,style]=m
    rgba=tuple((int(color[i:i+2],16)/255.)**2.2 for i in (1,3,5))+(1,)
    m.diffuse_color=rgba
    m.use_nodes=True
    tree=m.node_tree
    nodes=tree.nodes
    link=tree.links.new
    shader=nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value=rgba
    shader.inputs["Roughness"].default_value=.78
    if style=="glow":
        shader.inputs["Emission Color"].default_value=rgba
        shader.inputs["Emission Strength"].default_value=2
    if style=="water":
        shader.inputs["Roughness"].default_value=.16
        noise=nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value=115
        bump=nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value=.26
        bump.inputs["Distance"].default_value=.14
        link(noise.outputs["Fac"],bump.inputs["Height"])
        link(bump.outputs[0],shader.inputs["Normal"])
    if style not in TEXTURES:
        return m
    coord=nodes.new("ShaderNodeTexCoord")
    coord.location=(-980,60)
    for idx,filename in enumerate(["Diffuse.jpg","Rough.jpg","nor_gl.jpg"]):
        image=texture(TEXTURES[style],filename)
        if not image:
            continue
        tex=nodes.new("ShaderNodeTexImage")
        tex.location=(-660,460-idx*380)
        tex.projection="BOX"
        tex.projection_blend=.08
        tex.image=image
        link(coord.outputs["Object"],tex.inputs[0])
        if idx==0:
            mix=nodes.new("ShaderNodeMixRGB")
            mix.location=(-290,440)
            mix.blend_type="MULTIPLY"
            mix.inputs[0].default_value=.42
            mix.inputs[2].default_value=rgba
            if style=="tile" and color not in ("#a44330","#b64c32","#983827","#8a4a38"):
                mono=nodes.new("ShaderNodeRGBToBW")
                mono.location=(-425,450)
                link(tex.outputs[0],mono.inputs[0])
                link(mono.outputs[0],mix.inputs[1])
                mix.inputs[0].default_value=.62
                mix.blend_type="MIX"
            else:
                link(tex.outputs[0],mix.inputs[1])
            link(mix.outputs[0],shader.inputs["Base Color"])
        elif idx==1:
            link(tex.outputs[0],shader.inputs["Roughness"])
        else:
            sep=nodes.new("ShaderNodeSeparateColor")
            sep.location=(-330,-350)
            link(tex.outputs[0],sep.inputs[0])
            bump=nodes.new("ShaderNodeBump")
            bump.location=(-130,-340)
            bump.inputs["Strength"].default_value=.16
            bump.inputs["Distance"].default_value=.035
            link(sep.outputs[2],bump.inputs["Height"])
            link(bump.outputs[0],shader.inputs["Normal"])
    return m


def import_asset(kind,root):
    if kind not in MODELS:
        return False
    name,height=MODELS[kind]
    src=LIB/name/(name+".gltf")
    if not (src.parent/"asset.json").is_file():
        return False
    used.add(name)
    scene=bpy.context.scene
    if name not in assets:
        before=set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=str(src),import_pack_images=True)
        bpy.context.view_layer.update()
        added=[o for o in scene.objects if o not in before]
        parts=[o for o in added if o.type=="MESH"]
        if not parts:
            raise ValueError("No geometry in "+name)
        if kind=="pine":
            parts=parts[:1]
        corners=[o.matrix_world @ Vector(c) for o in parts for c in o.bound_box]
        base=Vector(((min(v.x for v in corners)+max(v.x for v in corners))/2,
                     (min(v.y for v in corners)+max(v.y for v in corners))/2,
                     min(v.z for v in corners)))
        scale=height/max(.001,max(v.z for v in corners)-base.z)
        assets[name]=[(o.data,o.matrix_world.copy(),base,scale) for o in parts]
        for obj in added:
            bpy.data.objects.remove(obj,do_unlink=True)
    for data,matrix,base,scale in assets[name]:
        obj=bpy.data.objects.new(name,data)
        scene.collection.objects.link(obj)
        obj.parent=root
        obj.matrix_local=matrix
        obj.location=(matrix.translation-base)*scale
        obj.scale*=scale
    return True


def environment(scene,plan):
    sky={"day":"alps_field","sunset":"evening_meadow","night":"forest_grove"}[plan["light"]]
    night=plan["light"]=="night"
    world=bpy.data.worlds.new("Outdoor lighting")
    scene.world=world
    world.use_nodes=True
    bg=world.node_tree.nodes.get("Background")
    env=texture(sky,"sky.hdr")
    bg.inputs[1].default_value=.08 if night else .69
    if env:
        tex=world.node_tree.nodes.new("ShaderNodeTexEnvironment")
        tex.image=env
        world.node_tree.links.new(tex.outputs[0],bg.inputs[0])
    lamp=bpy.data.lights.new("Sun","SUN")
    lamp.energy=.26 if night else 2.8
    lamp.color=(.32,.48,1) if night else (1,.71,.42) if plan["light"]=="sunset" else (1,.92,.82)
    lamp.angle=.125
    obj=bpy.data.objects.new("Sun",lamp)
    scene.collection.objects.link(obj)
    obj.rotation_euler=Vector((.68,.38,-.79)).to_track_quat("-Z","Y").to_euler()
    scene.render.engine="CYCLES"
    scene.cycles.device="CPU"
    scene.cycles.samples=4
    scene.cycles.max_bounces=3
    scene.cycles.transparent_max_bounces=8
    scene.cycles.use_denoising=True
    scene.render.resolution_percentage=100
    scene.render.resolution_x=720
    scene.render.resolution_y=450
    scene.view_settings.view_transform="AgX"
    scene.view_settings.look="AgX - Medium High Contrast"
    for area in bpy.context.screen.areas:
        if area.type=="VIEW_3D":
            area.spaces.active.region_3d.view_perspective="CAMERA"
            area.spaces.active.overlay.show_overlays=False
            area.spaces.active.shading.color_type="MATERIAL"


def landscape(plan,box,orb,shape,rng):
    if plan["terrain"]=="studio":
        box((0,0,-.11),(110,110,.2),"#efebdf","plaster")
        return
    island=plan["terrain"]=="island"
    if island:
        box((0,0,-.7),(200,200,.4),"#126879","water")
        shape("cylinder",(0,0,-.34),(13,11,.49),"#e1bb71","sand")
        shape("cylinder",(0,0,-.175),(11.7,10.1,.34),"#82a23b","grass")
    else:
        box((0,0,-.21),(75,75,.4),"#879347","grass")
    for i in range(22):
        y=-4.6+.29*i
        x=.08*(y-.5)**2
        box((x,y,.004),(.89,.272,.038),"#b4a484","paving",(0,0,rng.uniform(-.045,.045)))
    for i in range(100):
        x,y=rng.uniform(-5,5),rng.uniform(-4,4)
        if island and (x/5.6)**2+(y/4.8)**2>.95:
            continue
        if abs(x-.08*(y-.5)**2)>.56:
            s=rng.uniform(.035,.145)
            orb((x,y,.006),(s*2,s,s*.85),"#9b927e","stone")
