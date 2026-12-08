"""Exercise a published Dify chat app configured with the Gnani provider."""

import io
import os

import av
import pytest
import requests

APP_URL = os.getenv("DIFY_APP_URL")
APP_KEY = os.getenv("DIFY_APP_API_KEY")


@pytest.mark.skipif(not APP_URL or not APP_KEY, reason="requires a configured Dify app")
def test_spoken_conversation():
    with requests.Session() as session:
        session.headers["Authorization"] = f"Bearer {APP_KEY}"
        user = "gnani-integration-test"

        def post(path, **kwargs):
            response = session.post(
                f"{APP_URL.rstrip('/')}/{path}", timeout=180, **kwargs
            )
            response.raise_for_status()
            return response

        def speak(text):
            response = post("text-to-audio", json={"user": user, "text": text})
            kind = {"audio/wav": "wav", "audio/mpeg": "mp3"}[
                response.headers["Content-Type"].split(";")[0]
            ]
            with av.open(io.BytesIO(response.content)) as audio:
                assert audio.format.name == kind
                assert sum(frame.samples for frame in audio.decode(audio=0)) > 0
            return kind, response.content

        kind, audio = speak("What color is a green mango?")
        transcript = post(
            "audio-to-text",
            data={"user": user},
            files={"file": ("question." + kind, audio, "audio/" + kind)},
        ).json()["text"]
        assert "mango" in transcript.lower()
        reply = post(
            "chat-messages",
            json={
                "query": transcript,
                "inputs": {},
                "user": user,
                "response_mode": "blocking",
                "auto_generate_name": False,
            },
        ).json()
        assert "green" in reply["answer"].lower()
        speak(reply["answer"])
