import io
import wave
from typing import BinaryIO

import av
from dify_plugin import Speech2TextModel
from dify_plugin.errors.model import InvokeBadRequestError, InvokeServerUnavailableError

from provider.client import GnaniModel, post

SAMPLE_RATE = 16000
MAX_SAMPLES = 30 * SAMPLE_RATE


def normalize_recording(file: BinaryIO) -> bytes:
    """Decode at most 30 seconds and supply Gnani with an unambiguous mono WAV."""
    output = io.BytesIO()
    samples = 0
    try:
        with av.open(
            file,
            options={
                "format_whitelist": "wav,mp3,mov,ogg,flac,aac,amr",
                "protocol_whitelist": "pipe",
            },
        ) as media:
            if len(media.streams.audio) != 1:
                raise InvokeBadRequestError("Upload a recording with one audio track.")
            resampler = av.AudioResampler(format="s16", layout="mono", rate=SAMPLE_RATE)
            with wave.open(output, "wb") as wav:
                wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
                for frame in _frames(media):
                    if frame is not None and len(frame.layout.channels) not in (1, 2):
                        raise InvokeBadRequestError("Use a mono or stereo recording.")
                    for converted in resampler.resample(frame):
                        samples += converted.samples
                        if samples > MAX_SAMPLES:
                            raise InvokeBadRequestError(
                                "Prisma accepts recordings up to 30 seconds. Split the recording or use Gnani Batch."
                            )
                        wav.writeframesraw(
                            bytes(converted.planes[0])[: converted.samples * 2]
                        )
    except (av.FFmpegError, ValueError, EOFError, OSError):
        raise InvokeBadRequestError(
            "The uploaded file could not be decoded as supported audio."
        ) from None
    if not samples:
        raise InvokeBadRequestError("The recording has no audio samples.")
    return output.getvalue()


def _frames(media):
    yield from media.decode(audio=0)
    yield None  # Flush the resampler's final samples.


class PrismaModel(GnaniModel, Speech2TextModel):
    def _invoke(self, model, credentials, file, user=None):
        if model == "prisma-v3.0":
            fields = {
                "model": model,
                "language_code": credentials.get("prisma_v30_language") or "indic-auto",
            }
        elif model == "prisma-v2.5":
            fields = {
                "language_code": credentials.get("prisma_v25_language") or "en-IN"
            }
        else:
            raise InvokeBadRequestError("Unknown Prisma model.")
        audio = normalize_recording(file)
        with post(
            credentials.get("api_key"),
            "/stt/v3",
            data=fields,
            files={"audio_file": ("recording.wav", audio, "audio/wav")},
        ) as response:
            try:
                transcript = response.json()["transcript"]
            except (ValueError, KeyError, TypeError):
                transcript = None
            if not isinstance(transcript, str):
                raise InvokeServerUnavailableError(
                    "Gnani returned an invalid transcription response."
                )
            return transcript
