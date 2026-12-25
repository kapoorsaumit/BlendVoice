"""Runtime configuration. API keys come from the environment or a masked session field."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
MODERN_EXE = PACKAGE_ROOT / ".tools/blender/blender-4.5.18-windows-x64/blender.exe"
SKILLS_DIR = PACKAGE_ROOT / "skills"
HELPER_SCRIPT = PACKAGE_ROOT / "helper" / "blendvoice_helper.py"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "on", "yes")


def _default_base_url() -> str:
    """BlendVoice uses Token Harbor by default (https://tokenharbor.ai).
    Explicit BLENDVOICE_BASE_URL always wins (e.g. https://api.deepseek.com
    for an official DeepSeek key or another OpenAI-compatible gateway)."""
    explicit = os.environ.get("BLENDVOICE_BASE_URL", "").strip()
    if explicit:
        return explicit.rstrip("/")
    return "https://tokenharbor.ai"


@dataclass
class Config:
    model: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_MODEL", "deepseek-flash"))
    fallback_model: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_FALLBACK_MODEL", "").strip())
    base_url: str = field(default_factory=_default_base_url)
    adapter: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_ADAPTER", "deepseek"))
    daily_cap_usd: float = field(default_factory=lambda: _env_float("BLENDVOICE_DAILY_CAP", 1.0))
    max_turns: int = field(default_factory=lambda: max(0, _env_int("BLENDVOICE_MAX_TURNS", 0)))
    fast_mode: bool = field(default_factory=lambda: _env_flag("BLENDVOICE_FAST"))
    max_images_in_context: int = field(default_factory=lambda: 1 if _env_flag("BLENDVOICE_FAST") else 2)
    # Per-turn prompt size = the main driver of live model latency: keep it lean.
    max_skills: int = field(default_factory=lambda: 1 if _env_flag("BLENDVOICE_FAST") else 2)
    skill_budget_chars: int = field(default_factory=lambda: 6000 if _env_flag("BLENDVOICE_FAST") else 15000)
    history_budget_chars: int = field(default_factory=lambda: 3000 if _env_flag("BLENDVOICE_FAST") else 6000)
    max_output_tokens: int = field(default_factory=lambda: _env_int("BLENDVOICE_MAX_TOKENS", 700))
    image_max_edge: int = field(default_factory=lambda: _env_int("BLENDVOICE_IMAGE_MAX_EDGE", 1280))
    jpeg_quality: int = 78
    speech_language: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_SPEECH_LANG", "en-IN"))
    stt_model: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_STT_MODEL", "base.en"))
    stt_compute_type: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_STT_COMPUTE", "int8"))
    ptt_key: str = field(default_factory=lambda: os.environ.get("BLENDVOICE_PTT_KEY", "Alt+Space"))
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("BLENDVOICE_DATA_DIR", str(Path.home() / ".blendvoice"))))
    helper_enabled: bool = field(default_factory=lambda: os.environ.get("BLENDVOICE_HELPER", "1") not in ("0", "false", "off"))
    record_dir: Path | None = field(default_factory=lambda: Path(os.environ["BLENDVOICE_RECORD_DIR"]) if os.environ.get("BLENDVOICE_RECORD_DIR") else None)
    confirm_destructive: bool = True
    store_audio: bool = False  # audio is never kept after transcription

    reference: Path | None = None
    share_reference: bool = False
    no_open: bool = False
    scene_dir: Path = field(default_factory=lambda: Path(os.getenv("BLENDVOICE_SCENE_DIR", PACKAGE_ROOT / "scene-output")).resolve())
    scene_mode: bool = True
    engine: str = field(default_factory=lambda: os.getenv("BLENDVOICE_ENGINE","auto"))
    resume_scene: bool = False
    session_key: str = field(default="", repr=False)

    def api_key(self) -> str | None:
        if self.session_key:
            return self.session_key
        for name in ("DEEPSEEK_API_KEY", "BLENDVOICE_API_KEY"):
            value = os.environ.get(name, "").strip()
            if value:
                return value
        return None

    def key_source(self) -> str:
        for name in ("DEEPSEEK_API_KEY", "BLENDVOICE_API_KEY"):
            if os.environ.get(name, "").strip():
                return name
        return ""

    @property
    def status_file(self) -> Path:
        import tempfile

        return Path(os.environ.get("BLENDVOICE_STATUS_FILE") or (Path(tempfile.gettempdir()) / "blendvoice_status.json"))

    @property
    def budget_file(self) -> Path:
        return self.data_dir / "budget.json"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def backup_dir(self) -> Path:
        env = os.environ.get("BLENDVOICE_BACKUP_DIR", "").strip()
        return Path(env) if env else self.data_dir / "backups"
