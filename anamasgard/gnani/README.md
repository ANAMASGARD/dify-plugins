# Gnani AI for Dify

Community-maintained integration by **anamasgard**. Use one Gnani key for Evon v3.5 chat, Prisma v2.5/v3.0 transcription, and Timbre v2.5/v3.0 synthesis.

Install the package in Dify Community Edition 1.20.0 or later. In **Settings → Model Provider → Gnani AI**, enter your [Gnani API key](https://app.gnani.ai). The plugin requires an internet connection with outbound HTTPS access to `api.vachana.ai`. Credential validation sends a short synthetic silent recording.

Choose **Evon v3.5** in a Chat or Workflow LLM node. It supports blocking and streaming replies, configurable reasoning, function tools, JSON objects, and named JSON schemas. Use reasoning effort **none** for a direct answer. Gnani includes thinking in its output token count.

Choose Prisma as the workspace speech-to-text model and enable speech input in your app. Use Prisma v3.0 for automatic language detection, or select a language explicitly. Prisma v2.5 uses the configured language and defaults to Indian English. Upload a mono or stereo recording of up to 30 seconds. The plugin decodes the actual audio and sends a 16 kHz mono WAV. Dify controls the formats accepted by each upload interface.

Choose Timbre as the workspace text-to-speech model and select a voice in your app. Each model has its own multilingual voice list. The provider settings control synthesis language, speed, and MP3 or WAV output. Long replies are synthesized in parts of up to 2,048 characters and returned as one audio file.

**Interface compatibility.** Prisma receives a complete audio file and returns text. Gnani Batch handles longer recordings and exposes job management. Gnani speech WebSockets require a live audio session. Timbre uses file synthesis over REST. Its separate SSE API emits audio fragments and is suitable for a future progressive MP3 integration.

Requests are paced per key in each plugin worker. Other workers or applications on the same Gnani account can share the quota. A daily Evon token limit resets at midnight India time.

[Source code](https://github.com/ANAMASGARD/dify-plugins/tree/feat/gnani-ai-model-provider/anamasgard/gnani) · [Privacy](PRIVACY.md) · [Gnani documentation](https://docs.gnani.ai/) · [Contact the maintainer](mailto:chaudharygaurav2004@gmail.com)

### Testing from source

Use Python 3.12. From the plugin directory, install `requirements.txt` and `pytest` in a virtual environment, then run `python -m pytest`. For the live voice conversation test, install the package in Dify and publish an English chat app with Evon and both speech features enabled. Set `DIFY_APP_URL` to the app service API base (for example `http://localhost/v1`) and `DIFY_APP_API_KEY` to a key for that app. Run `python -m pytest tests/test_dify_integration.py` to synthesize a question, transcribe it, answer it, and speak the reply.
