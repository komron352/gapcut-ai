# Ҷарвис: Tajik voice assistant for Android

The agent is [OpenJarvis](https://github.com/open-jarvis/OpenJarvis), running inside the app (Chaquopy), so no server is needed.
It has nothing to do with the Telegram bot in this repository, except that the Tajik speech model is shared.

| Part | Where it runs |
|---|---|
| Speech to text (`Asr.java`, port of `../tajik_asr.py`) | phone |
| OpenJarvis orchestrator, web search, calculator, phone tools (`jarvis_core.py`, `Phone.java`) | phone |
| Language model: Groq or OpenRouter, with the user's own key | internet |
| Text to speech (`Tts.java`, `tajik_text.py`) | phone |

Android 8 or newer, 64-bit ARM. Calls and text messages are only prepared; the user presses the button.

## Build

Needs JDK 17+, Android SDK 35, Gradle 8.14, Python 3.12.

    ./prepare.sh
    gradle assembleRelease -PkeyFile=/path/jarvis.keystore -PkeyPassword=...

`-Pemulator` makes a small x86_64 build without the models; copy them to `files/models` yourself. `python3 tests/test_core.py` checks the agent against a local fake model server.

The Tajik voice is licensed for non-commercial use only. See `app/src/main/assets/NOTICE.txt` before selling the app.
