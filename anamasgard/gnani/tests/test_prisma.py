import io
import wave
from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from dify_plugin.errors.model import InvokeBadRequestError

from models.speech2text import speech2text


def wav(seconds=0.2, channels=1, rate=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((channels, 2, rate, 0, "NONE", ""))
        audio.writeframes(bytes(int(seconds * rate) * channels * 2))
    buffer.seek(0)
    return buffer


@pytest.mark.parametrize("model", ["prisma-v2.5", "prisma-v3.0"])
def test_transcription_upload(model, monkeypatch):
    calls = []

    @contextmanager
    def post(key, path, **kwargs):
        calls.append((key, path, kwargs))
        yield Mock(json=lambda: {"success": True, "transcript": ""})

    monkeypatch.setattr(speech2text, "post", post)
    plugin = speech2text.PrismaModel([])
    assert (
        plugin.invoke(
            model,
            {"api_key": "example", "prisma_v25_language": "hi-IN"},
            wav(channels=2, rate=44100),
        )
        == ""
    )
    key, path, req = calls[0]
    assert (key, path) == ("example", "/stt/v3")
    assert req["data"] == (
        {"language_code": "hi-IN"}
        if model == "prisma-v2.5"
        else {"language_code": "indic-auto", "model": model}
    )
    name, content, mime = req["files"]["audio_file"]
    assert (name, mime) == ("recording.wav", "audio/wav")
    with wave.open(io.BytesIO(content)) as normalized:
        assert normalized.getparams()[:4] == (1, 2, 16000, 3200)


@pytest.mark.parametrize(
    "upload", [lambda: io.BytesIO(b"forged MP3"), lambda: wav(30.1)]
)
def test_invalid_recording_is_rejected(upload):
    with pytest.raises(InvokeBadRequestError):
        speech2text.PrismaModel([]).invoke(
            "prisma-v3.0", {"api_key": "example"}, upload()
        )


def test_mobile_amr_upload():
    # Ten 20 ms AMR-NB frames in the 4.75 kbit/s storage format.
    amr = b"#!AMR\n" + (b"\x04" + bytes(12)) * 10
    normalized = speech2text.normalize_recording(io.BytesIO(amr))
    with wave.open(io.BytesIO(normalized)) as recording:
        assert recording.getparams()[:4] == (1, 2, 16000, 3200)
