"""Download only model data for local inference. No remote code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1] / ".models"
CLIP = "Xenova/clip-vit-base-patch32"
DEPTH = "onnx-community/depth-anything-v2-small"
FILES = [(CLIP, "tokenizer.json"), (CLIP, "onnx/text_model_quantized.onnx"),
         (CLIP, "onnx/vision_model_quantized.onnx"), (DEPTH, "onnx/model_quantized.onnx")]


def download(pair):
    repo, path = pair
    target = ROOT / Path(path).name
    if target.exists():
        return
    tmp = target.with_suffix(".part")
    with httpx.stream("GET", f"https://huggingface.co/{repo}/resolve/main/{path}",
                      follow_redirects=True, timeout=120) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"{path} download returned HTTP {resp.status_code}")
        with tmp.open("wb") as file:
            for chunk in resp.iter_bytes(1024 * 256):
                file.write(chunk)
    if tmp.stat().st_size < 500000:
        raise ValueError("Incomplete model file " + path)
    tmp.replace(target)
    print(target.name, target.stat().st_size, flush=True)


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(download, FILES))
