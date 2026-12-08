import io
import re
import wave

import av
import regex
from dify_plugin import TTSModel
from dify_plugin.entities.model import ModelPropertyKey
from dify_plugin.errors.model import InvokeBadRequestError, InvokeServerUnavailableError

from models.tts.voices import VOICES
from provider.client import GnaniModel, post

LIMIT = 2048
RATE = 24000
CHUNK_BYTES = 64 * 1024
SPEEDS = {
    "timbre-v2.5": {"slow": 0.85, "normal": 1.0, "fast": 1.15},
    "timbre-v3.0": {"slow": 0.8, "normal": 1.0, "fast": 1.2},
}
DEFAULT_VOICE = {"timbre-v2.5": "Nalini", "timbre-v3.0": "Shivani"}
TOKEN = regex.compile(r"<[a-z_]+>|\X")
SENTENCE_END = re.compile(r"[.!?।॥]\s*|\n+")
SPACE = re.compile(r"\s+")


def split_text(text):
    start = 0
    while len(text) - start > LIMIT:
        end = start + LIMIT
        for boundaries in (SENTENCE_END, SPACE):
            boundary = next(reversed(list(boundaries.finditer(text, start, end))), None)
            if boundary:
                end = boundary.end()
                break
        else:
            # Keep grapheme clusters and Timbre expression tags together.
            end = start
            for token in TOKEN.finditer(text, pos=start):
                if token.end() > start + LIMIT:
                    break
                end = token.end()
            if end == start:
                raise InvokeBadRequestError(
                    "A single text cluster exceeds Timbre's 2,048-character limit."
                )
        yield text[start:end]
        start = end
    if start < len(text):
        yield text[start:]


def audio_format(credentials):
    output = credentials.get("tts_format") or "mp3"
    if output not in ("mp3", "wav"):
        raise InvokeBadRequestError("Choose MP3 or WAV output.")
    return output


def synthesize(key, body, container):
    with post(
        key,
        "/api/v1/tts/inference",
        json={**body, "audio_config": {"container": container, "sample_rate": RATE}},
    ) as response:
        audio = response.content
    if not audio:
        raise InvokeServerUnavailableError("Gnani returned empty audio.")
    return audio


def read_pcm_wav(audio):
    try:
        with wave.open(io.BytesIO(audio)) as wav:
            count = wav.getnframes()
            if wav.getparams()[:3] != (1, 2, RATE) or not count:
                raise ValueError
            pcm = wav.readframes(count)
            if len(pcm) != count * 2:
                raise ValueError
            return pcm
    except (EOFError, wave.Error, ValueError):
        raise InvokeServerUnavailableError(
            "Gnani returned invalid PCM WAV audio."
        ) from None


def validate_mp3(audio):
    try:
        with av.open(io.BytesIO(audio), options={"format_whitelist": "mp3"}) as media:
            samples = 0
            for frame in media.decode(audio=0):
                if (
                    frame.is_corrupt
                    or frame.sample_rate != RATE
                    or len(frame.layout.channels) != 1
                ):
                    raise ValueError
                samples += frame.samples
            if not samples:
                raise ValueError
    except (av.FFmpegError, EOFError, ValueError, IndexError):
        raise InvokeServerUnavailableError(
            "Gnani returned invalid MP3 audio."
        ) from None


def encode_parts(parts, container):
    """Mux all parts through one encoder so the result has one header and timeline."""
    output = io.BytesIO()
    codec = "libmp3lame" if container == "mp3" else "pcm_s16le"
    with av.open(output, "w", format=container) as result:
        stream = result.add_stream(codec, rate=RATE)
        stream.layout = "mono"
        if container == "mp3":
            stream.bit_rate = 128000
        for part in parts:
            pcm = read_pcm_wav(part)
            frame = av.AudioFrame(format="s16", layout="mono", samples=len(pcm) // 2)
            frame.sample_rate = RATE
            frame.planes[0].update(pcm)
            result.mux(stream.encode(frame))
        result.mux(stream.encode())
    return output.getvalue()


class TimbreModel(GnaniModel, TTSModel):
    def get_tts_model_voices(self, model, credentials, language=None):
        # Every voice in a model's catalog speaks all its supported languages.
        return [{"name": name, "value": name} for name in VOICES.get(model, ())]

    def get_model_schema(self, model, credentials=None):
        schema = super().get_model_schema(model, credentials)
        if schema is None:
            return None
        properties = {
            **schema.model_properties,
            ModelPropertyKey.AUDIO_TYPE: audio_format(credentials or {}),
        }
        return schema.model_copy(update={"model_properties": properties})

    def _invoke(self, model, tenant_id, credentials, content_text, voice, user=None):
        if model not in VOICES or not content_text.strip():
            raise InvokeBadRequestError(
                "Choose a Timbre model and supply text to speak."
            )
        voice = voice or DEFAULT_VOICE[model]
        if voice not in VOICES[model]:
            raise InvokeBadRequestError(
                "Choose a voice from the selected Timbre model."
            )
        speed = SPEEDS[model].get(credentials.get("tts_speed") or "normal")
        if speed is None:
            raise InvokeBadRequestError("Choose slow, normal, or fast speech.")
        language = credentials.get("tts_language") or "auto"
        if language == "hi-en" and model != "timbre-v2.5":
            raise InvokeBadRequestError(
                "The Hinglish language setting requires Timbre v2.5."
            )
        body = {"model": model, "voice": voice, "speed": speed, "language": language}
        key = credentials.get("api_key")
        container = audio_format(credentials)
        if len(content_text) <= LIMIT:
            audio = synthesize(key, {**body, "text": content_text}, container)
            if container == "wav":
                read_pcm_wav(audio)
            else:
                validate_mp3(audio)
        else:
            parts = (
                synthesize(key, {**body, "text": part}, "wav")
                for part in split_text(content_text)
                if part.strip()
            )
            audio = encode_parts(parts, container)
        # The SDK hex-encodes each chunk into one daemon protocol message.
        return (
            audio[offset : offset + CHUNK_BYTES]
            for offset in range(0, len(audio), CHUNK_BYTES)
        )
