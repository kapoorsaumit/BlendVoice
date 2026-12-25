"""CPU-only Qwen planner. Only a small fixed vocabulary can leave the model."""
import os
import re
import subprocess
from functools import lru_cache

from .config import PACKAGE_ROOT

EXE = PACKAGE_ROOT / ".tools/llama/llama-completion.exe"
WEIGHTS = PACKAGE_ROOT / ".models/qwen.gguf"
TAGS = ("island", "village", "cottage", "forest", "pine", "mother", "boy",
        "castle", "tower", "bridge", "windmill", "river", "lake", "rock", "garden",
        "night", "sunset", "day", "brick", "stone", "wood", "unknown")


def available():
    return EXE.is_file() and WEIGHTS.is_file()


@lru_cache(maxsize=32)
def infer(task, options, text, count):
    if not available():
        return ""
    choices = " | ".join('"'+word+'"' for word in options)
    grammar = 'root ::= tag' + (' ("," tag)*' if count>1 else '') + '\ntag ::= '+choices
    safe = re.sub(r"[<>\x00-\x1f]", " ",text[:500])
    prompt = ("<|im_start|>system\n"+task+" Choose only from "+", ".join(options)+
              ".<|im_end|>\n<|im_start|>user\n"+safe+"<|im_end|>\n<|im_start|>assistant\n")
    cmd = [str(EXE), "-m",str(WEIGHTS),"-t","4","-c","1024","-n",str(count*4),
           "--no-display-prompt","--no-conversation","--no-warmup","--temp","0",
           "--grammar",grammar,"-p",prompt]
    try:
        proc = subprocess.run(cmd, capture_output=True,timeout=20,stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                              env={k:v for k,v in os.environ.items() if not k.endswith("API_KEY")})
    except (OSError,subprocess.TimeoutExpired):
        return ""
    if proc.returncode:
        return ""
    raw = proc.stdout.decode("utf-8","replace").strip().splitlines()
    if not raw:
        return ""
    words = [w.strip() for w in raw[0].split(" [end of text]")[0].split(",") if w.strip() in options]
    return " ".join(dict.fromkeys(words[:count]))


def scene_tags(text):
    return infer("Select the ONE closest primary object or setting for this 3D request. Use unknown for unsupported objects.", TAGS, text, 1)


def intentional(text):
    return infer("Classify speech. A direct request to edit or create a Blender 3D scene is command. Conversation, negation, other tasks or uncertainty are ignore.",
                 ("command","ignore"),text,1) == "command"
