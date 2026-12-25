"""Install verified portable tools in this checkout only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import zipfile
import httpx

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
FILES = [
    (".tools/blender.zip", "https://download.blender.org/release/Blender4.5/blender-4.5.18-windows-x64.zip",
     "a30713554b8fe83e92114d7792a75cbc5204333b6edd886852c82195572a6c34"),
    (".tools/llama.zip", "https://github.com/ggml-org/llama.cpp/releases/download/b13710/llama-b13710-bin-win-cpu-x64.zip",
     "bcb60afc6f5d6ef4bb534fc150429d91862a2d1596aa6a7994a03464664593b8"),
    (".models/qwen.gguf", "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf",
     "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"),
    (".models/segment.onnx", "https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512/resolve/d3e5499fa8701ff0453ca940a8dfeae39b2f1504/onnx/model_quantized.onnx",
     "9a98d6daf3d926869ab8cc4c2ed7374a2bc23b889bb7ca3b0915d15e3c4756bb"),
]


def fetch(entry):
    name, url, expected = entry
    dest = ROOT / name
    dest.parent.mkdir(exist_ok=True)
    tmp = dest.with_suffix(".part")
    if not dest.exists():
        for attempt in range(3):
            try:
                offset = tmp.stat().st_size if tmp.exists() else 0
                with httpx.stream("GET", url, headers={"Range":"bytes=%d-"%offset} if offset else {},
                                  follow_redirects=True,timeout=120) as response:
                    if response.status_code not in (200,206):
                        raise RuntimeError("HTTP %s"%response.status_code)
                    with tmp.open("ab" if response.status_code==206 else "wb") as out:
                        for chunk in response.iter_bytes(1<<20):
                            out.write(chunk)
                break
            except (httpx.HTTPError,RuntimeError) as exc:
                print(name,type(exc).__name__,str(exc)[:30],flush=True)
                if attempt==2:
                    return False
    with (dest if dest.exists() else tmp).open("rb") as src:
        h=hashlib.sha256()
        for chunk in iter(lambda:src.read(1<<20),b""):
            h.update(chunk)
    if h.hexdigest()!=expected:
        print(name,"Checksum mismatch",flush=True)
        return False
    if not dest.exists():
        tmp.replace(dest)
    if dest.suffix==".zip":
        target=TOOLS/dest.stem
        with zipfile.ZipFile(dest) as archive:
            archive.extractall(target)
        if dest.stem=="blender":
            (target/"blender-4.5.18-windows-x64"/"portable").mkdir(exist_ok=True)
    print(name,"verified",dest.stat().st_size,flush=True)
    return True


if __name__=="__main__":
    with ThreadPoolExecutor(4) as pool:
        raise SystemExit(0 if all(list(pool.map(fetch,FILES))) else 1)
