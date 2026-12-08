import io
import wave
from contextlib import contextmanager
from unittest.mock import Mock

import av
import pytest
from dify_plugin.errors.model import InvokeBadRequestError, InvokeServerUnavailableError

from models.tts import tts


def wav_chunk():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 2, 24000, 0, "NONE", ""))
        audio.writeframes(bytes(4800))
    return buffer.getvalue()


@pytest.mark.parametrize(
    "text",
    [
        "क" * 2047,
        "क" * 2048,
        "क" * 2049,
        "वाक्य। " * 800,
        "a" * 2046 + "<laugh>" + "z" * 2048,
    ],
)
def test_lossless_chunking(text):
    parts = list(tts.split_text(text))
    assert "".join(parts) == text
    assert all(0 < len(p) <= 2048 for p in parts)
    assert all(p.count("<") == p.count(">") for p in parts)


@pytest.mark.parametrize("container", ["mp3", "wav"])
def test_long_synthesis_produces_one_decodable_file(monkeypatch, container):
    bodies = []

    @contextmanager
    def post(key, path, json):
        bodies.append(json)
        yield Mock(content=wav_chunk(), headers={"Content-Type": "audio/wav"})

    monkeypatch.setattr(tts, "post", post)
    model = tts.TimbreModel([])
    text = "क" * 4100
    result = model.invoke(
        "timbre-v3.0",
        "tenant",
        {
            "api_key": "sample",
            "tts_format": container,
            "tts_language": "hi-IN",
            "tts_speed": "fast",
        },
        text,
        "Shivani",
    )
    assert "".join(body["text"] for body in bodies) == text
    assert all(body["language"] == "hi-IN" and body["speed"] == 1.2 for body in bodies)
    with av.open(io.BytesIO(b"".join(result))) as media:
        assert container in media.format.name
        assert sum(frame.samples for frame in media.decode(audio=0)) == 7200


def test_model_voices_and_errors(monkeypatch):
    model = tts.TimbreModel([])
    assert len(model.get_tts_model_voices("timbre-v2.5", {}, "en-US")) == 42
    assert len(model.get_tts_model_voices("timbre-v3.0", {}, "hi-IN")) == 34
    with pytest.raises(InvokeBadRequestError):
        model.invoke("timbre-v3.0", "tenant", {}, "Hi", "Nalini")

    @contextmanager
    def bad_audio(*args, **kwargs):
        yield Mock(content=b"invalid", headers={})

    monkeypatch.setattr(tts, "post", bad_audio)
    with pytest.raises(InvokeServerUnavailableError):
        model.invoke(
            "timbre-v2.5", "tenant", {"tts_format": "wav"}, "Hello " * 450, "Nalini"
        )


def test_audio_is_sent_in_bounded_daemon_messages(monkeypatch):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", ""))
        wav.writeframes(bytes(240000))

    @contextmanager
    def generated(*args, **kwargs):
        yield Mock(content=audio.getvalue())

    monkeypatch.setattr(tts, "post", generated)
    result = tts.TimbreModel([]).invoke(
        "timbre-v3.0", "tenant", {"tts_format": "wav"}, "Hello", "Shivani"
    )
    assert not isinstance(result, bytes)
    chunks = list(result)
    assert all(0 < len(chunk) <= 64 * 1024 for chunk in chunks)
    assert b"".join(chunks) == audio.getvalue()


def test_midway_failure_produces_no_partial_file(monkeypatch):
    calls = []

    @contextmanager
    def generated(*args, **kwargs):
        calls.append(kwargs["json"]["text"])
        yield Mock(content=wav_chunk() if len(calls) == 1 else b"invalid")

    monkeypatch.setattr(tts, "post", generated)
    with pytest.raises(InvokeServerUnavailableError):
        tts.TimbreModel([]).invoke("timbre-v3.0", "tenant", {}, "a" * 2049, "Shivani")
    assert [len(chunk) for chunk in calls] == [2048, 1]


def test_short_truncated_wav_is_rejected(monkeypatch):
    @contextmanager
    def truncated(*args, **kwargs):
        yield Mock(content=wav_chunk()[:-20])

    monkeypatch.setattr(tts, "post", truncated)
    with pytest.raises(InvokeServerUnavailableError, match="invalid"):
        tts.TimbreModel([]).invoke(
            "timbre-v3.0", "tenant", {"tts_format": "wav"}, "Hello", "Shivani"
        )
