"""Build a local Poly Haven CC0 catalog. Use named packs to avoid surprise downloads."""
import hashlib
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import httpx

ROOT = Path(__file__).resolve().parents[1] / ".models" / "outdoors"
PACK = {
    "textures":"grass_ground grass_path_2 aerial_grass_rock dirt coast_sand_01 gravel clay_plaster blue_plaster_wall brick_wall_001 brick_wall_005 castle_brick_01 castle_wall_slates bark_brown_01 bark_willow wood_table_001 brown_planks_03 brown_planks_07 dark_wooden_planks clay_roof_tiles ceramic_roof_01 cobblestone_01 cobblestone_03 dark_rock dry_ground_rocks".split(),
    "hdris":"evening_meadow alps_field autumn_field_puresky forest_grove grasslands_sunset".split(),
    "models":"pine_sapling_small tree_small_02 large_castle_door island_tree_01 grass_medium_01 street_lamp_01 jacaranda_tree".split()
}
AGENT={"User-Agent":"BlendVoice/0.2 (local Blender landscape builder)"}


def download(client,folder,name,file):
    destination=(folder/name).resolve()
    if not destination.is_relative_to(folder.resolve()) or not file["url"].startswith("https://dl.polyhaven.org/"):
        raise ValueError("Invalid asset location")
    destination.parent.mkdir(exist_ok=True,parents=True)
    if destination.is_file() and destination.stat().st_size==file["size"]:
        return
    tmp=destination.with_suffix(destination.suffix+".part")
    digest=hashlib.md5(usedforsecurity=False)
    with client.stream("GET",file["url"]) as response:
        response.raise_for_status()
        with tmp.open("wb") as out:
            for chunk in response.iter_bytes(262144):
                digest.update(chunk)
                out.write(chunk)
    if tmp.stat().st_size!=file["size"] or digest.hexdigest()!=file["md5"]:
        raise ValueError("Invalid file from asset server")
    tmp.replace(destination)


def install(pair):
    kind,name=pair
    folder=ROOT/name
    with httpx.Client(timeout=60,headers=AGENT,follow_redirects=True) as client:
        for attempt in range(3):
            try:
                reply=client.get("https://api.polyhaven.com/files/"+name)
                reply.raise_for_status()
                info=reply.json()
                if kind=="models":
                    model=info["gltf"]["1k"]["gltf"]
                    files={name+".gltf":model,**model["include"]}
                elif kind=="hdris":
                    files={"sky.hdr":info["hdri"]["2k"]["hdr"]}
                else:
                    files={k+".jpg":info[k]["2k"]["jpg"] for k in ("Diffuse","nor_gl","Rough") if "jpg" in info.get(k,{}).get("2k",{})}
                    if "Diffuse.jpg" not in files:
                        raise ValueError("No diffuse file")
                total=sum(f["size"] for f in files.values())
                if total>240000000:
                    print("Skipped large model",name,total,flush=True)
                    return
                for path,f in files.items():
                    download(client,folder,path,f)
                doc=dict(id=name,type=kind,bytes=total,source="https://polyhaven.com/a/"+name,license="CC0",files=list(files))
                (folder/"asset.json").write_text(json.dumps(doc))
                print(name,total,flush=True)
                return
            except Exception as exc:
                if attempt==2:
                    print("Failed",name,str(exc)[:100],flush=True)


if __name__=="__main__":
    ROOT.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(install,[(kind,name) for kind,names in PACK.items() for name in names]))
    index=[json.loads(p.read_text()) for p in ROOT.glob("*/asset.json")]
    (ROOT/"catalog.json").write_text(json.dumps(index,indent=2))
    print(len(index),"complete assets",sum(item["bytes"] for item in index),"bytes")
    missing = {name for names in PACK.values() for name in names} - {item["id"] for item in index}
    if missing:
        raise SystemExit("Missing assets: "+", ".join(sorted(missing)))
