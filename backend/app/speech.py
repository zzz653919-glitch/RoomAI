"""Optional local speech-to-text (pip install faster-whisper)."""
import importlib.util
import tempfile

_model = None


def available() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def transcribe(data: bytes) -> str:
    global _model
    from faster_whisper import WhisperModel

    if _model is None:  # raises if the weights were never downloaded
        _model = WhisperModel("base", device="cpu", compute_type="int8", local_files_only=True)
    with tempfile.NamedTemporaryFile(suffix=".webm") as tmp:
        tmp.write(data)
        tmp.flush()
        segments, _ = _model.transcribe(tmp.name)
        return " ".join(s.text.strip() for s in segments)
