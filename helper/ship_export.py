"""Static ship prop for Blender 2.79 and 4.5. One glTF primitive, vertex colors."""
import bpy
import bmesh
import json
import struct


def write_ship(group, filename, modern):
    graph = bpy.context.evaluated_depsgraph_get() if modern else bpy.context.scene
    vertices = bytearray()
    lower = [float("inf")]*3
    upper = [-float("inf")]*3
    for obj in group.children:
        if obj.type != "MESH":
            continue
        bm = bmesh.new()
        try:
            bm.from_object(obj, graph)
            bm.transform(obj.matrix_local)
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bm.normal_update()
            for face in bm.faces:
                if face.calc_area() < 1e-10:
                    continue
                color = obj.material_slots[face.material_index].material.diffuse_color
                rgb = [round(max(0,min(1,c))*255) for c in color[:3]]
                x,y,z = face.normal
                for vertex in face.verts:
                    a,b,c = vertex.co
                    point = (a,c,-b)
                    for k,value in enumerate(point):
                        lower[k] = min(lower[k],value)
                        upper[k] = max(upper[k],value)
                    vertices.extend(struct.pack("<6f4B",a,c,-b,x,z,-y,*rgb,255))
        finally:
            bm.free()
    if not vertices:
        raise ValueError("Ship has no triangles")
    count = len(vertices)//28
    def attribute(offset,kind="VEC3"):
        return dict(bufferView=0,byteOffset=offset,componentType=5126,count=count,type=kind)
    doc = dict(asset=dict(version="2.0",generator="BlendVoice"),scene=0,
               scenes=[dict(nodes=[0])],nodes=[dict(name="Ship",mesh=0)],
               meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=1,COLOR_0=2),material=0)])],
               materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(metallicFactor=0,roughnessFactor=.78))],
               buffers=[dict(byteLength=len(vertices))],
               bufferViews=[dict(buffer=0,byteLength=len(vertices),byteStride=28,target=34962)],
               accessors=[dict(attribute(0),min=lower,max=upper),attribute(12),
                          dict(attribute(24,"VEC4"),componentType=5121,normalized=True)])
    header = json.dumps(doc,allow_nan=False).encode("ascii")
    header += b" "*(-len(header)%4)
    with open(filename,"wb") as out:
        out.write(struct.pack("<4sIII4s",b"glTF",2,28+len(header)+len(vertices),len(header),b"JSON"))
        out.write(header)
        out.write(struct.pack("<I4s",len(vertices),b"BIN\0"))
        out.write(vertices)
