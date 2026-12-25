"""Local speech input and optional speech output.

Input: hold-to-talk records raw PCM from the default microphone with
``sounddevice``; ``faster-whisper`` transcribes it locally on the CPU. Audio is
kept in memory only, overwritten with zeros right after transcription, never
written to disk and never uploaded. The first transcription downloads the
Whisper model from Hugging Face (a model download, not audio).

Output (optional, off by default): Windows SAPI voice through pywin32.
"""

from __future__ import annotations

import queue
import re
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
            self._chunks = []
            self.error = None
        try:
            import sounddevice as sd

            def cb(indata, frames, time_info, status):  # runs on the audio thread
                with self._lock:
                    if self._stream is not None:
                        self._chunks.append(indata.copy())

            stream = sd.InputStream(
                samplerate=self.samplerate,
                channels=1,
                dtype="float32",
                callback=cb,
                device=self.device,
            )
            # Publish the stream before start() but do NOT hold the lock while
            # starting it: the audio callback may fire immediately and needs it.
            with self._lock:
                self._stream = stream
            try:
                stream.start()
            except Exception:
                with self._lock:
                    if self._stream is stream:
                        self._stream = None
                raise
            self._started_at = time.monotonic()
            return True
        except Exception as exc:
            self.error = f"Microphone unavailable: {exc}"
            with self._lock:
                self._stream = None
            return False

    def stop(self) -> np.ndarray:
        # Take the stream under the lock, then STOP/CLOSE IT OUTSIDE the lock:
        # sounddevice's audio callback needs the same lock, so holding it while
        # stopping the stream can deadlock (4.4).
        with self._lock:
            stream, self._stream = self._stream, None
            chunks, self._chunks = self._chunks, []
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate([c.reshape(-1) for c in chunks]).astype(np.float32)
        return audio

    def cancel(self) -> None:
        zero_audio(self.stop())

    def drain(self) -> np.ndarray:
        """Take pending samples while keeping the microphone open."""
        with self._lock:
            chunks, self._chunks = self._chunks, []
        return np.concatenate(chunks).reshape(-1) if chunks else np.empty(0, dtype=np.float32)


def addressed_command(text: str) -> str:
    match = re.fullmatch(r"(?:hey[, ]+)?blender[,.:!? ]+(.+)", text.strip(), re.I)
    return match[1].strip(" .!?") if match else ""


class SpeechBuffer:
    """Keep 300 ms of pre-roll and finish a request after 700 ms of quiet."""

    def __init__(self):
        self.samples = np.empty(0, dtype=np.float32)
        self.voiced = self.quiet = 0

    def clear(self):
        zero_audio(self.samples)
        self.__init__()

    def feed(self, samples):
        if not len(samples):
            return None
        self.samples = np.concatenate((self.samples, samples), dtype=np.float32)
        if float(np.sqrt(np.mean(samples ** 2))) >= .012:
            self.voiced += len(samples)
            self.quiet = 0
        else:
            self.quiet += len(samples)
        if not self.voiced:
            self.samples = self.samples[-4800:]
        elif self.quiet >= 11200 or len(self.samples) >= 20 * SAMPLE_RATE:
            if self.voiced >= 3200 and self.quiet >= 11200:
                audio = self.samples
                self.__init__()
                return audio
            self.clear()
        return None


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
                # Avoid network checks on every launch when the model is cached.
                from huggingface_hub.errors import LocalEntryNotFoundError
                try:
                    self._model = WhisperModel(self.model_name, local_files_only=True, **kwargs)
                except LocalEntryNotFoundError:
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
            self.error = None
            self.last_transcribe_seconds = time.monotonic() - t0
            return " ".join(parts).strip()
        except Exception as exc:
            self.error = f"Transcription failed: {exc}"
            return ""


class Speaker:
    """Optional Windows SAPI speech output (off by default).

    One persistent speech worker thread owns SAPI (COM initialised on that
    same thread) and receives texts through a queue; stop_speaking() purges the
    voice when the user starts talking (4.5)."""

    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        self._voice = None
        self.available = False
        self.error: str | None = None
        self._queue: "queue.Queue" = queue.Queue()
        self._worker: threading.Thread | None = None
        self._worker_lock = threading.Lock()
        self._stop_flag = threading.Event()
        self.threads_started = 0
        try:
            import win32com.client  # type: ignore

            self._win32com = win32com.client
            self.available = True
        except Exception as exc:
            self.error = f"Speech output unavailable: {exc}"
            self._win32com = None

    def _ensure_worker(self) -> None:
        with self._worker_lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._run, name="blendvoice-speech", daemon=True)
                self.threads_started += 1
                self._worker.start()

    def _purge(self, voice, why: str) -> None:
        if voice is None:
            return
        try:
            voice.Speak("", 3)  # SVSFPurgeBeforeSpeak: stop current utterance
        except Exception as exc:
            self.error = f"Speech output error: {exc}"

    def _run(self) -> None:
        com_inited = False
        pythoncom = None
        try:
            import pythoncom as _pythoncom  # type: ignore

            pythoncom = _pythoncom
            pythoncom.CoInitialize()
            com_inited = True
        except Exception:
            pythoncom = None
        voice = None
        try:
            while True:
                try:
                    item = self._queue.get(timeout=0.05)
                except queue.Empty:
                    if self._stop_flag.is_set():
                        self._stop_flag.clear()
                        self._purge(voice, "stop flag")
                    continue
                if item is None:
                    break
                kind, text, done = item
                if kind == "stop" or self._stop_flag.is_set():
                    self._stop_flag.clear()
                    self._purge(voice, "stop request")
                    if done is not None:
                        done.set()
                    continue
                if kind == "speak":
                    try:
                        if voice is None:
                            voice = self._win32com.Dispatch("SAPI.SpVoice")
                            self._voice = voice
                        voice.Speak(text, 0 if done is not None else 1)
                    except Exception as exc:
                        self.error = f"Speech output error: {exc}"
                    finally:
                        if done is not None:
                            done.set()
        finally:
            if com_inited and pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    def speak(self, text: str, blocking: bool = False) -> None:
        if not self.enabled or not self.available or not text:
            return
        text = " ".join(str(text).split())[:400]
        self._ensure_worker()
        done = threading.Event() if blocking else None
        self._queue.put(("speak", text, done))
        if done is not None:
            done.wait(timeout=60.0)

    def stop_speaking(self) -> None:
        """Stop the current utterance (called when the user starts talking)."""
        if self._worker is None or not self._worker.is_alive():
            return
        self._stop_flag.set()
        self._queue.put(("stop", "", None))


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
