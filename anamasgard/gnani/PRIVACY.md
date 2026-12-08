# Gnani AI plugin privacy policy

This community-maintained plugin sends chat messages, tool definitions and tool results to Gnani for Evon inference. It also sends recordings to Prisma and text, voice, language, and speed to Timbre over HTTPS at `api.vachana.ai`. Saving credentials sends a short synthetic silent WAV to validate the key. The API key is passed in the request header. When supplied by Dify, the chat request includes its user identifier. Dify manages the stored credential.

The plugin decodes uploads in its worker and keeps audio and results in memory while processing the request. Dify supplies a temporary upload file and manages application history and logs. The plugin does not persist recordings, transcripts or keys, log request bodies, or collect analytics. Gnani processes the submitted content under its own [privacy policy](https://www.gnani.ai/legal/privacy).
