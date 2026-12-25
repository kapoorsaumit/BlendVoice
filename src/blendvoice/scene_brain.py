"""Small local models. All inference is CPU-only and all weights stay on disk."""
from functools import lru_cache
from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2] / ".models"
LABELS = {
    "family": "a mother and her little boy standing together in the garden",
    "village": "a landscape with houses, a village or a cottage in the countryside",
    "island": "a three dimensional map of an island with mountains surrounded by water",
    "forest": "a woodland clearing surrounded by many tall trees",
    "custom": "a photo of a single object or an indoor scene",
}


@lru_cache(maxsize=3)
def model(name):
    import onnxruntime as ort
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    return ort.InferenceSession(str(ROOT / ("segment.onnx" if name=="segment" else name + "_quantized.onnx")), options,
                                providers=["CPUExecutionProvider"])


def norm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-8)


@lru_cache(maxsize=1)
def tokenizer():
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    tok.enable_truncation(77)
    return tok


@lru_cache(maxsize=32)
def text_vector(text):
    ids = np.array([tokenizer().encode(text).ids], dtype=np.int64)
    return norm(model("text_model").run(None, {"input_ids": ids})[0][0])


def pixels(image, size, mean, std):
    rgb = np.asarray(image.resize(size, Image.Resampling.BICUBIC), dtype=np.float32) / 255
    return ((rgb - mean) / std).transpose(2, 0, 1)[None].astype(np.float32)


def classify(text, image=None):
    if not ROOT.joinpath("text_model_quantized.onnx").exists():
        return "custom"
    if image is not None:
        inp = pixels(ImageOps.fit(image, (224, 224)), (224, 224),
                     [.48145, .45783, .40821], [.26863, .26130, .27578])
        query = norm(model("vision_model").run(None, {"pixel_values": inp})[0][0])
    else:
        query = text_vector(text)
    return max(LABELS, key=lambda k: float(query @ text_vector(LABELS[k])))


def reference(path, folder):
    with Image.open(path) as src:
        if src.width * src.height > 32000000:
            raise ValueError("Use a reference under 32 megapixels.")
        image = ImageOps.exif_transpose(src).convert("RGB")
    image.thumbnail((1600, 1600))
    image.save(folder / "reference.png")
    w, h = image.size
    size = tuple(max(56, round(n * 364 / max(w, h) / 14) * 14) for n in (w, h))
    inp = pixels(image, size, [.485, .456, .406], [.229, .224, .225])
    if not ROOT.joinpath("model_quantized.onnx").is_file():
        raise ValueError("Install local image models with python scripts/install_scene_models.py")
    depth = model("model").run(None, {"pixel_values": inp})[0][0]
    lo, hi = np.percentile(depth, [2, 98])
    depth = np.clip((depth - lo) / max(hi - lo, 1e-6), 0, 1)
    grid = Image.fromarray(np.uint8(depth * 255))
    grid.thumbnail((192, 192))
    grid.save(folder / "depth.png")
    return image


def strip_intro(text):
    """Strip a spoken preamble only. Preserve negations and quoted conversation."""
    return re.sub(r"^(?:(?:hello|hey|hi|there|ok|okay|yes|um|uh|please|blendvoice|blender|"
                  r"can you|could you|would you|i want you to|i'd like you to)[,.:!? ]+)+",
                  "",text.strip(),flags=re.I).strip(" .!?")


def voice_request(text, active=False):
    """Ignore background conversation. Only explicit imperatives and controls pass."""
    text=strip_intro(text)
    from . import references
    if references.selection(text) is not None or references.query(text):
        return text
    if re.fullmatch(r"(?:stop(?: listening| it| now)?|pause|resume|continue|cancel|help|mic off|slow down|go slower|speed up|go faster|normal speed|"
                    r"microphone off|what(?:'s| is) selected)", text, re.I):
        return text
    if re.match(r"^(?:build|make|create|generate|model|draw|recreate|add|move|scale|rotate|"
                r"paint|color|colour|recolor|render|change|turn|show|give me|put|place|design)\s+\S", text, re.I):
        return text
    if active and re.match(r"^(?:actually|instead|more|less|replace|remove|use)\b", text, re.I):
        return text
    return ""


def command_likely(text):
    """Filter ambiguous, unaddressed speech using local text embeddings."""
    from . import references
    if references.selection(text) is not None or references.query(text):
        return True
    if re.search(r"\b(?:blender|3d|scene|render|cube|sphere|mesh|house|forest|island|"
                 r"trees?|ship|boat|camera|lighting|map|texture|selected|rotate|scale|model)\b",text,re.I):
        return True
    from .mini import available, intentional
    if available():
        return intentional(text)
    if not ROOT.joinpath("text_model_quantized.onnx").is_file():
        return False
    prompts = ("make a detailed Blender scene","create a 3d model for me",
               "add a house to the scene","move the selected object","generate a map with trees",
               "i am talking about my day","what do you think of that","make dinner for me",
               "change the music please","add milk to the grocery list")
    q = text_vector(text.lower())
    scores = [float(q @ text_vector(s)) for s in prompts]
    return max(scores[:5]) > max(scores[5:])


def regions(image, folder):
    """Estimate coarse outdoor object footprints on a 128x128 label grid."""
    import json
    from collections import deque
    if not (ROOT/"segment.onnx").is_file():
        return []
    inp=pixels(image,(512,512),[.485,.456,.406],[.229,.224,.225])
    labels=model("segment").run(None,{"pixel_values":inp})[0][0].argmax(axis=0)
    h,w=labels.shape
    Image.fromarray(labels.astype(np.uint8)).save(folder/"segments.png")
    found=[]
    for ids,kind in [((1,25),"house"),((4,),"tree"),((16,),"mountain"),((61,),"bridge"),
                     ((72,),"palm"),((21,60),"water"),((12,),"person")]:
        mask=np.isin(labels,ids)
        for start_y,start_x in zip(*np.where(mask)):
            if not mask[start_y,start_x]:
                continue
            todo=deque([(int(start_x),int(start_y))])
            mask[start_y,start_x]=False
            points=[]
            while todo:
                x,y=todo.popleft()
                points.append((x,y))
                for a,b in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                    if 0<=a<w and 0<=b<h and mask[b,a]:
                        todo.append((a,b))
                        mask[b,a]=False
            if len(points)<.005*w*h:
                continue
            xs,ys=zip(*points)
            rect=[min(xs)/w,min(ys)/h,(max(xs)+1)/w,(max(ys)+1)/h]
            found.append(dict(kind=kind,rect=rect,area=len(points)/(w*h)))
    found.sort(key=lambda r:-r["area"])
    (folder/"regions.json").write_text(json.dumps(found,indent=2))
    return found


def reference_layout(found):
    items=[]
    styles={"house":(4,"#efbc88"),"mountain":(3,"#7f8069"),"tree":(4,"#456934"),
            "palm":(5,"#577848"),"bridge":(1.4,"#946243")}
    for region in found:
        kind=region["kind"]
        if kind not in styles:
            continue
        left,top,right,bottom=region["rect"]
        height,color=styles[kind]
        size=round(max(.25,min(1.4,(bottom-top)*5.65/height)),3)
        if kind in ("tree","palm"):
            size=round(min(1.4,size*1.35),3)
        items.append([kind,round((11.9 if kind in ("tree","palm") else 9)*(left+right-1)/2,2),round((.78-bottom)*8,2),
                      0,size,size,size,0,color])
    if not items:
        raise ValueError("No supported outdoor groups detected. Try a relief instead.")
    island=any(r["kind"]=="water" and r["area"]>.18 for r in found)
    return dict(terrain="island" if island else "garden",light="day",width=10,items=items[:16])
