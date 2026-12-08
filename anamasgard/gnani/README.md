# Gnani AI for Dify

Community-maintained integration by **anamasgard**. Prisma transcribes short recordings in English and nine Indian languages.

Install the package in Dify Community Edition 1.20.0 or later. In **Settings → Model Provider → Gnani AI**, enter your [Gnani API key](https://app.gnani.ai). The plugin requires outbound HTTPS to `api.vachana.ai`. Credential validation sends a short synthetic silent recording.

Choose Prisma as the workspace speech-to-text model and enable speech input in your app. Use Prisma v3.0 for automatic language detection, or select a language explicitly. Prisma v2.5 uses the configured language and defaults to Indian English. Upload a mono or stereo recording of up to 30 seconds. The plugin decodes the actual audio and sends a 16 kHz mono WAV. Dify controls the formats accepted by each upload interface.

Choose Timbre as the workspace text-to-speech model and select a voice in your app. Each model has its own multilingual voice list. The provider settings control synthesis language, speed, and MP3 or WAV output. Long replies are synthesized in parts of up to 2,048 characters and returned as one audio file.

[Source code](https://github.com/ANAMASGARD/dify-plugins/tree/feat/gnani-ai-model-provider/anamasgard/gnani) · [Privacy](PRIVACY.md) · [Gnani documentation](https://docs.gnani.ai/) · [Contact the maintainer](mailto:chaudharygaurav2004@gmail.com)
