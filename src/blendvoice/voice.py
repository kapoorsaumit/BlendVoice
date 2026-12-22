"""Local speech input and optional speech output.

Input: hold-to-talk records raw PCM from the default microphone with
``sounddevice``; ``faster-whisper`` transcribes it locally on the CPU. Audio is
kept in memory only, overwritten with zeros right after transcription, never
written to disk and never uploaded. The first transcription downloads the
Whisper model from Hugging Face (a model download, not audio).

Output (optional, off by default): Windows SAPI voice through pywin32.
"""

from __future__ import annotations

import threading
import time

import numpy as np

SAMPLE_RATE = 16000


class Recorder:
    """Hold-to-talk microphone recorder (16 kHz mono float32)."""

    def __init__(self, samplerate: int = SAMPLE_RATE, device: int | None = None):
        self.samplerate = samplerate
        self.device = device
        self._stream = None
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._started_at = 0.0
        self.error: str | None = None

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> bool:
        with self._lock:
            if self._stream is not None:
                return True
            try:
                import sounddevice as sd

                self._chunks = []
                self.error = None

                def cb(indata, frames, time_info, status):  # runs on the audio thread
                    with self._lock:
                        if self._stream is not None:
                            self._chunks.append(indata.copy())

                self._stream = sd.InputStream(
                    samplerate=self.samplerate,
                    channels=1,
                    dtype="float32",
                    callback=cb,
                    device=self.device,
                )
                self._stream.start()
                self._started_at = time.monotonic()
                return True
            except Exception as exc:
                self.error = f"Microphone unavailable: {exc}"
                self._stream = None
                return False

    def stop(self) -> np.ndarray:
        with self._lock:
            stream, self._stream = self._stream, None
            if stream is not None:
                try:
                    stream.stop()
                except Exception:
                    pass
                try:
                    stream.close()
                except Exception:
                    pass
            chunks, self._chunks = self._chunks, []
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate([c.reshape(-1) for c in chunks]).astype(np.float32)
        return audio

    def cancel(self) -> None:
        self.stop()


def audio_is_silent(audio: np.ndarray, min_seconds: float = 0.35, threshold: float = 0.006) -> bool:
    if audio is None or len(audio) < int(SAMPLE_RATE * min_seconds):
        return True
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak < threshold:
        return True
    rms = float(np.sqrt(np.mean(np.square(audio))))
    return rms < threshold * 0.4


def zero_audio(audio: np.ndarray) -> None:
    try:
        audio.fill(0.0)
    except Exception:
        pass


class LocalWhisper:
    """faster-whisper wrapper. The model is loaded lazily (first use)."""

    def __init__(self, model_name: str = "base.en", compute_type: str = "int8", language: str = "en", download_root: str | None = None):
        self.model_name = model_name
        self.compute_type = compute_type
        self.language = (language or "en").split("-")[0]
        self.download_root = download_root
        self._model = None
        self._lock = threading.Lock()
        self.error: str | None = None
        self.load_seconds: float | None = None
        self.last_transcribe_seconds: float | None = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def ensure_model(self) -> bool:
        with self._lock:
            if self._model is not None:
                return True
            try:
                from faster_whisper import WhisperModel

                t0 = time.monotonic()
                kwargs = {"device": "cpu", "compute_type": self.compute_type}
                if self.download_root:
                    kwargs["download_root"] = self.download_root
                self._model = WhisperModel(self.model_name, **kwargs)
                self.load_seconds = time.monotonic() - t0
                self.error = None
                return True
            except Exception as exc:
                self.error = f"Speech model unavailable: {exc}"
                return False

    def transcribe(self, audio: np.ndarray) -> str:
        if audio is None or len(audio) == 0:
            return ""
        if not self.ensure_model():
            return ""
        t0 = time.monotonic()
        try:
            segments, _info = self._model.transcribe(
                audio,
                language=self.language,
                beam_size=1,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            parts = [seg.text.strip() for seg in segments if seg.text and seg.text.strip()]
            self.last_transcribe_seconds = time.monotonic() - t0
            return " ".join(parts).strip()
        except Exception as exc:
            self.error = f"Transcription failed: {exc}"
            return ""


class Speaker:
    """Optional Windows SAPI speech output (off by default)."""

    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        self._lock = threading.Lock()
        self._voice = None
        self.available = False
        self.error: str | None = None
        try:
            import win32com.client  # type: ignore

            self._win32com = win32com.client
            self.available = True
        except Exception as exc:
            self.error = f"Speech output unavailable: {exc}"
            self._win32com = None

    def speak(self, text: str, blocking: bool = False) -> None:
        if not self.enabled or not self.available or not text:
            return
        text = " ".join(str(text).split())[:400]

        def run() -> None:
            with self._lock:
                try:
                    if self._voice is None:
                        self._voice = self._win32com.Dispatch("SAPI.SpVoice")
                    self._voice.Speak(text, 1)  # 1 = asynchronous, do not block the UI
                except Exception as exc:
                    self.error = f"Speech output error: {exc}"

        if blocking:
            run()
        else:
            threading.Thread(target=run, name="blendvoice-tts", daemon=True).start()


def list_voices() -> list[str]:
    try:
        import win32com.client  # type: ignore

        voice = win32com.client.Dispatch("SAPI.SpVoice")
        out = []
        for token in voice.GetVoices():
            try:
                out.append(token.GetDescription())
            except Exception:
                continue
        return out
    except Exception:
        return []
