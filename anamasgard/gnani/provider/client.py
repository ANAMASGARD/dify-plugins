"""HTTP and credential handling shared by the Gnani model types."""

import hashlib
import io
import time
import wave
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from threading import Lock

import requests
from dify_plugin.errors.model import (
    CredentialsValidateFailedError,
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)

BASE_URL = "https://api.vachana.ai"
REQUEST_TIMEOUT = 120
_ERRORS = (
    InvokeAuthorizationError,
    InvokeBadRequestError,
    InvokeConnectionError,
    InvokeRateLimitError,
    InvokeServerUnavailableError,
)


@dataclass
class _Lane:
    lock: Lock = field(default_factory=Lock)
    next_start: float = 0
    users: int = 0


_lanes = {}
_registry_lock = Lock()


@contextmanager
def _slot(key, deadline):
    fingerprint = hashlib.sha256(key.encode()).digest()
    now = time.monotonic()
    with _registry_lock:
        for stale in [
            k for k, v in _lanes.items() if not v.users and v.next_start < now - 60
        ]:
            del _lanes[stale]
        lane = _lanes.setdefault(fingerprint, _Lane())
        lane.users += 1
    try:
        if not lane.lock.acquire(timeout=max(0, deadline - time.monotonic())):
            raise InvokeRateLimitError(
                "Gnani is busy. Try again after the current request."
            )
        try:
            delay = max(0, lane.next_start - time.monotonic())
            if time.monotonic() + delay >= deadline:
                raise InvokeRateLimitError(
                    "Gnani's cooldown exceeds the request deadline."
                )
            time.sleep(delay)
            yield lane
        finally:
            lane.lock.release()
    finally:
        with _registry_lock:
            lane.users -= 1


def _error_code(response):
    try:
        body = response.json()
    except ValueError:
        return ""
    if not isinstance(body, dict):
        return ""
    detail = body.get("detail") or body.get("error") or body
    if not isinstance(detail, dict):
        return ""
    return str(
        detail.get("error_code") or detail.get("code") or detail.get("type") or ""
    ).upper()


def _backoff(header, attempt):
    if header:
        try:
            return max(0, int(header))
        except ValueError:
            try:
                return max(
                    0,
                    (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds(),
                )
            except (ValueError, TypeError, OverflowError):
                pass
    return 2**attempt


@contextmanager
def post(key, path, *, stream=False, **kwargs):
    if (
        not isinstance(key, str)
        or not key.strip()
        or not key.isascii()
        or not key.isprintable()
    ):
        raise InvokeAuthorizationError("Enter a valid Gnani API key.")
    key = key.strip()
    deadline = time.monotonic() + REQUEST_TIMEOUT
    with _slot(key, deadline) as lane:
        for attempt in range(3):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise InvokeRateLimitError("Gnani's request deadline expired.")
            lane.next_start = time.monotonic() + 1
            try:
                response = requests.post(
                    BASE_URL + path,
                    headers={"X-API-Key-ID": key},
                    allow_redirects=False,
                    stream=stream,
                    timeout=(min(10, remaining), remaining),
                    **kwargs,
                )
            except requests.RequestException:
                raise InvokeConnectionError("Could not connect to Gnani.") from None
            with response:
                status = response.status_code
                if status == 200:
                    try:
                        yield response
                    except requests.RequestException:
                        raise InvokeConnectionError(
                            "Gnani interrupted the response."
                        ) from None
                    return
                if status in (401, 403):
                    raise InvokeAuthorizationError(
                        "Check the API key and its model permissions."
                    )
                if status == 429:
                    if _error_code(response) == "DAILY_TOKEN_QUOTA_EXCEEDED":
                        raise InvokeRateLimitError(
                            "Gnani's daily token quota is exhausted. It resets at midnight IST."
                        )
                    delay = max(
                        1, _backoff(response.headers.get("Retry-After"), attempt)
                    )
                    lane.next_start = time.monotonic() + delay
                    if attempt == 2 or time.monotonic() + delay >= deadline:
                        raise InvokeRateLimitError(
                            f"Gnani rate limit reached. Retry in {delay:g} seconds."
                        )
                elif 400 <= status < 500:
                    raise InvokeBadRequestError(
                        f"Gnani rejected the request (HTTP {status}). Check the model inputs."
                    )
                else:
                    raise InvokeServerUnavailableError(f"Gnani returned HTTP {status}.")
            time.sleep(delay)


def validate_key(credentials):
    sample = io.BytesIO()
    with wave.open(sample, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", ""))
        audio.writeframes(bytes(6400))
    try:
        with post(
            credentials.get("api_key"),
            "/stt/v3",
            files={"audio_file": ("validation.wav", sample.getvalue(), "audio/wav")},
            data={"model": "prisma-v3.0", "language_code": "indic-auto"},
        ) as response:
            if not isinstance(response.json().get("transcript"), str):
                raise TypeError
    except InvokeError as exc:
        raise CredentialsValidateFailedError(str(exc)) from None
    except (ValueError, TypeError, AttributeError):
        raise CredentialsValidateFailedError(
            "Gnani returned an invalid transcription response."
        ) from None


class GnaniModel:
    def validate_credentials(self, model, credentials):
        validate_key(credentials)

    @property
    def _invoke_error_mapping(self):
        return {error: [error] for error in _ERRORS}
