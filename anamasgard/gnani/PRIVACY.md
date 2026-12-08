# Gnani AI plugin privacy policy

This community-maintained plugin sends recordings for transcription and text, voice, language, and speed for synthesis to Gnani over HTTPS at `api.vachana.ai`. Saving credentials sends a short synthetic silent WAV to validate the key. The API key is passed in the request header. Dify manages the stored credential.

The plugin decodes uploads in its worker and keeps audio and results in memory while processing the request. Dify supplies a temporary upload file and manages application history and logs. The plugin does not persist recordings, transcripts or keys, log request bodies, or collect analytics. Gnani processes the submitted content under its own [privacy policy](https://www.gnani.ai/legal/privacy).
