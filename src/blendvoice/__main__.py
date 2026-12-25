"""BlendVoice entry point.

    python -m blendvoice                 # always-on-top bar (voice + typed input)
    python -m blendvoice --text "make a star"   # headless typed run
    python -m blendvoice --text "..." --console # keep reading corrections/answers from stdin
    python -m blendvoice --check         # environment report

API keys come from the environment only: DEEPSEEK_API_KEY for api.deepseek.com
(or BLENDVOICE_API_KEY for a custom OpenAI-compatible endpoint).
"""

from __future__ import annotations

import argparse
import os
import platform
import sys
import time
from pathlib import Path

from . import __version__
from .agent import TERMINAL, Agent, Callbacks
from .config import HELPER_SCRIPT, SKILLS_DIR, Config
from .pricing import DEEPSEEK_FLASH, DailyBudget
from .windows import discover_blender


def _apply_env_args(args: argparse.Namespace) -> None:
    if getattr(args, "blender_exe", None):
        os.environ["BLENDVOICE_BLENDER_EXE"] = args.blender_exe
    if getattr(args, "cap", None) is not None:
        os.environ["BLENDVOICE_DAILY_CAP"] = str(args.cap)
    if getattr(args, "max_turns", None) is not None:
        os.environ["BLENDVOICE_MAX_TURNS"] = str(args.max_turns)
    if getattr(args, "model", None):
        os.environ["BLENDVOICE_MODEL"] = args.model
    if getattr(args, "adapter", None):
        os.environ["BLENDVOICE_ADAPTER"] = args.adapter
    if getattr(args, "base_url", None):
        os.environ["BLENDVOICE_BASE_URL"] = args.base_url
    if getattr(args, "no_helper", False):
        os.environ["BLENDVOICE_HELPER"] = "0"
    if getattr(args, "stt_model", None):
        os.environ["BLENDVOICE_STT_MODEL"] = args.stt_model
    if getattr(args, "ptt_key", None):
        os.environ["BLENDVOICE_PTT_KEY"] = args.ptt_key
    if getattr(args, "fast", False):
        os.environ["BLENDVOICE_FAST"] = "1"


class ConsoleCallbacks(Callbacks):
    def __init__(self, echo: bool = True, for_ui: bool = False):
        self.echo = echo
        self.for_ui = for_ui

    def _p(self, text: str) -> None:
        if self.echo:
            print(text, flush=True)

    def on_state(self, state: str, detail: str = "") -> None:
        if self.for_ui:
            return
        if state in ("done", "error", "stopped", "paused") or not detail:
            self._p(f"[{state}] {detail}".rstrip())
        elif state == "running":
            self._p(f"[running] {detail}")

    def on_transcript(self, role: str, text: str) -> None:
        if self.for_ui:
            return
        if role in ("assistant", "system"):
            self._p(f"  {role}: {text}")

    def on_action(self, text: str) -> None:
        if self.for_ui:
            return
        self._p(f"  > {text}")

    def on_cost(self, info: dict) -> None:
        if self.for_ui:
            return
        est = " est." if info.get("estimated") else ""
        self._p(
            f"  cost: ${info['usd']:.5f}{est} this request ({info['tokens']} tokens, {'peak' if info['peak'] else 'off-peak'})"
            f" · today ${info['spent_today']:.4f} / ${info['cap']:.2f}"
        )

    def on_turn(self, turn: int, max_turns: int) -> None:
        if self.for_ui:
            return
        self._p(f"--- step {turn}/{max_turns} ---" if max_turns else f"--- step {turn} ---")


def run_console(config: Config, task: str, console: bool = False, speak: bool = False, record: bool = False) -> int:
    from .voice import Speaker

    callbacks = ConsoleCallbacks()
    budget = DailyBudget(config.daily_cap_usd, path=config.budget_file)
    agent = Agent(config, callbacks, budget=budget)
    speaker = Speaker(enabled=speak)

    def on_speak(text: str) -> None:
        speaker.speak(text)

    callbacks.on_speak = on_speak  # type: ignore[assignment]
    t0 = time.time()
    print(f"BlendVoice {__version__} · model {config.model} · cap ${config.daily_cap_usd:.2f}/day · recording={'on' if record else 'off'}", flush=True)
    agent.start_task(task, record=record)
    answered = 0
    pending_answer: list[str] = []
    rc = 0
    while True:
        state = agent.state
        if state in TERMINAL:
            break
        if state == "waiting_input" and agent.question:
            q = agent.question
            print(f"\nQUESTION: {q}", flush=True)
            if console and not pending_answer:
                line = sys.stdin.readline()
                if not line:
                    print("(no answer available on stdin; stopping)", flush=True)
                    agent.stop("no answer available")
                    rc = 3
                    break
                pending_answer.append(line.strip())
            elif console:
                pass
            else:
                print("(answer needed; run again with --console to answer from stdin)", flush=True)
                agent.stop("awaiting user answer")
                rc = 3
                break
            if pending_answer:
                text = pending_answer.pop(0)
                if text:
                    agent.submit_text(text)
        time.sleep(0.05)
    agent.wait(5)
    cost = agent.total_usd
    print(
        f"\nRESULT: {agent.state} | {agent.detail}\n"
        f"turns={agent.turn} elapsed={time.time() - t0:.1f}s cost=${cost:.5f} today=${agent.budget.spent_today:.4f}/${agent.budget.cap_usd:.2f}",
        flush=True,
    )
    if agent._record_dir is not None:
        print(f"recording: {agent._record_dir}", flush=True)
    if agent.state == "error":
        return 1
    return rc


def run_check(config: Config) -> int:
    print(f"BlendVoice {__version__}")
    print(f"python: {sys.version.split()[0]} ({sys.executable})")
    print(f"platform: {platform.platform()}")
    print(f"model: {config.model} via adapter={config.adapter} base_url={config.base_url}")
    print(f"pricing: {DEEPSEEK_FLASH.name} ({DEEPSEEK_FLASH.served_version}); peak now: {DEEPSEEK_FLASH.is_peak()}")
    try:
        from .model_adapter import create_adapter

        _ad = create_adapter(config)
        print(f"resolved model: {_ad.model} | price card: {_ad.price.name} | thinking_off={getattr(_ad, 'thinking_off', False)}")
        print(f"fallback model: {config.fallback_model or '(none; set BLENDVOICE_FALLBACK_MODEL to auto-switch on HTTP 402/429)'}")
    except Exception as exc:
        print(f"resolved model: error {exc}")
    from .scene_brain import ROOT
    for name in ("text_model_quantized.onnx", "vision_model_quantized.onnx", "tokenizer.json", "model_quantized.onnx"):
        print(f"{name}: {'installed' if (ROOT/name).is_file() else 'missing (python scripts/install_scene_models.py)'}")
    from . import mini
    from .config import MODERN_EXE
    print("Portable Blender 4.5:", MODERN_EXE.is_file(), "engine:",config.engine)
    print("Local Qwen:",mini.available(),"SegFormer:",(ROOT/"segment.onnx").is_file())
    print("Outdoor assets:",len(list((ROOT/"outdoors").glob("*/asset.json"))))
    print(f"scene output: {config.scene_dir}")
    print(f"push-to-talk: {config.ptt_key}")
    print(f"speed profile: {'FAST (1 screenshot, 1 skill, small history)' if config.fast_mode else 'default (2 screenshots, 2 skills, 6k history)'} | skills<= {config.skill_budget_chars} chars | history<= {config.history_budget_chars} chars")
    try:
        from .logs import log_file

        print(f"log file: {log_file(config)} (BLENDVOICE_LOG_LEVEL=DEBUG for every action; nothing is uploaded)")
    except Exception:
        pass
    key = config.api_key()
    print(f"DEEPSEEK_API_KEY present: {bool(os.environ.get('DEEPSEEK_API_KEY'))}; key source: {config.key_source() or 'none'}")
    if not key:
        print("  -> local commands enabled. Try --text help. Set BLENDVOICE_API_KEY for open-ended tasks.")
    exe = discover_blender()
    print(f"blender: {exe or 'NOT FOUND (set BLENDVOICE_BLENDER_EXE)'}")
    try:
        from .windows import blender_window_warning, find_blender_windows

        wins = find_blender_windows()
        print(f"blender windows: {[(w.pid, w.client_size, w.title) for w in wins] or 'none running'}")
        for w in wins:
            warn = blender_window_warning(w)
            if warn:
                print(warn)
    except Exception as exc:
        print(f"blender windows: error {exc}")
    print(f"helper script: {HELPER_SCRIPT} ({'present' if HELPER_SCRIPT.is_file() else 'MISSING'}) enabled={config.helper_enabled}")
    from .skills import load_skills

    skills = load_skills()
    print(f"skills: {len(skills)} files in {SKILLS_DIR}: {', '.join(s.name for s in skills)}")
    budget = DailyBudget(config.daily_cap_usd, path=config.budget_file)
    print(f"budget: cap ${budget.cap_usd:.2f}/day, spent today ${budget.spent_today:.5f}, file {budget.path}")
    try:
        import faster_whisper

        print(f"stt: faster-whisper {getattr(faster_whisper, '__version__', '?')} installed; model {config.stt_model} ({config.stt_compute_type}); not loaded until first use")
    except Exception as exc:
        print(f"stt: unavailable ({exc})")
    try:
        import sounddevice as sd

        ins = []
        for i, d in enumerate(sd.query_devices()):
            if d.get("max_input_channels", 0) > 0:
                ins.append(f"{i}:{d.get('name')}")
        print(f"microphones: {len(ins)} found; default input={sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device}")
        print("  " + "; ".join(ins[:4]))
    except Exception as exc:
        print(f"microphones: unavailable ({exc})")
    try:
        from .voice import list_voices

        voices = list_voices()
        print(f"tts voices: {voices[:3] if voices else 'none found'}")
    except Exception as exc:
        print(f"tts voices: unavailable ({exc})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="blendvoice", description="Voice-and-screen agent that drives Blender 2.79 through visible input.")
    p.add_argument("--text", "-t", help="headless: run this request once (typed input path, no Tk bar)")
    p.add_argument("--console", action="store_true", help="with --text: keep reading answers/corrections from stdin")
    p.add_argument("--reference", type=Path, help="Local PNG or JPEG to reconstruct")
    p.add_argument("--share-reference", action="store_true", help="Send a resized reference to the configured planner")
    p.add_argument("--no-open", action="store_true", help="Save scene and preview without opening a new window")
    p.add_argument("--engine", choices=["auto","modern","legacy"], help="New scene renderer")
    p.add_argument("--resume-scene",action="store_true",help="Edit a copy of the latest saved scene")
    p.add_argument("--manual", action="store_true", help="Use the legacy visible input workflow for builds")
    p.add_argument("--check", action="store_true", help="print environment diagnostics and exit")
    p.add_argument("--speak", action="store_true", help="speak replies (Windows SAPI); default off")
    p.add_argument("--record", action="store_true", help="with --text: save screenshots and events under ~/.blendvoice/runs")
    p.add_argument("--max-turns", type=int, default=None, help="optional hard model turn limit (default uses progress checks)")
    p.add_argument("--cap", type=float, default=None, help="daily spending cap in USD (default 1.00)")
    p.add_argument("--model", default=None, help="vision model id (default deepseek-flash)")
    p.add_argument("--adapter", default=None, choices=["deepseek", "generic"], help="model adapter")
    p.add_argument("--base-url", default=None, help="OpenAI-compatible base URL (generic adapter needs BLENDVOICE_API_KEY)")
    p.add_argument("--blender-exe", default=None, help="path to Blender 2.79 blender.exe")
    p.add_argument("--stt-model", default=None, help="faster-whisper model name (default base.en)")
    p.add_argument("--ptt-key", default=None, help="push-to-talk key or combo (default Alt+Space; e.g. F8, ctrl+space)")
    p.add_argument("--no-helper", action="store_true", help="do not load the read-only helper when launching Blender")
    p.add_argument("--bridge", action="store_true", help="headless: run only the localhost bridge (127.0.0.1:8765) for the web input bar, no Tk overlay")
    p.add_argument("--fast", action="store_true", help="fast profile: 1 screenshot, 1 skill, smaller history (shorter prompts = lower model latency)")
    p.add_argument("--version", action="version", version=f"BlendVoice {__version__}")
    return p


def run_bridge(config: Config) -> int:
    """Headless host for the web input bar: starts the localhost bridge (and the
    agent behind it) without the Tk overlay. The browser (web/) POSTs finished
    transcripts to http://127.0.0.1:8765/task."""
    import time

    from .agent import Agent, Callbacks
    from .bridge import Bridge
    from .logs import log_file, get_logger

    class CB(Callbacks):
        def on_transcript(self, role: str, text: str) -> None:
            print(f"[{role}] {text}", flush=True)

        def on_state(self, state: str, detail: str = "") -> None:
            if detail:
                print(f"[{state}] {detail}", flush=True)

    agent = Agent(config, CB())
    bridge = Bridge(agent)
    if not bridge.start():
        print(f"Could not start the web bridge: {bridge.error or 'disabled'}", file=sys.stderr)
        if "disabled" in str(bridge.error or ""):
            print("Set BLENDVOICE_BRIDGE=1 to opt in (e.g. $env:BLENDVOICE_BRIDGE='1'; python -m blendvoice --bridge).", file=sys.stderr)
        return 1
    print(f"BlendVoice web bridge: http://{bridge.host}:{bridge.port}  (POST /task JSON; token file: {bridge.token_path}; send X-BlendVoice-Token header)", flush=True)
    print(f"model: {config.model} | resolved: {getattr(agent, 'adapter', None) and 'on first task'} | log: {log_file(config)} | Ctrl+C to stop", flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()
        agent.stop("bridge stopped")
        try:
            get_logger().info("bridge host stopped")
        except Exception:
            pass
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _apply_env_args(args)
    config = Config(reference=args.reference, share_reference=args.share_reference,
                    no_open=args.no_open, scene_mode=not args.manual)
    config.resume_scene = args.resume_scene
    if args.engine:
        config.engine = args.engine
    try:
        from .logs import setup_logging

        setup_logging(config)
    except Exception:
        pass
    if args.check:
        return run_check(config)
    if args.bridge:
        return run_bridge(config)
    if args.text:
        return run_console(config, args.text, console=args.console, speak=args.speak, record=args.record)
    try:
        from .ui import run_ui

        return run_ui(config)
    except Exception as exc:  # Tk unavailable (e.g. headless session)
        print(f"Could not start the BlendVoice bar: {exc}", file=sys.stderr)
        print('Use headless mode instead: python -m blendvoice --text "your request"', file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
