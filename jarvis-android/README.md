# Ҷарвис: Tajik voice assistant for Android

The agent is [OpenJarvis](https://github.com/open-jarvis/OpenJarvis), running inside the app (Chaquopy), so no server is needed.
It has nothing to do with the Telegram bot in this repository, except that the Tajik speech model is shared.

| Part | Where it runs |
|---|---|
| Speech to text (`Asr.java`, port of `../tajik_asr.py`) | phone |
| OpenJarvis orchestrator, web search, calculator, phone tools (`jarvis_core.py`, `Phone.java`) | phone |
| Language model: Groq or OpenRouter, with the user's own key | internet |
| Text to speech (`Tts.java`, `tajik_text.py`) | phone |

The screen is a local web page (`app/src/main/assets/ui`). `core.js` draws the AI core with WebGL. Its state is the real state of
the app: microphone and voice samples come from `Engine.sound()`, tool progress from the OpenJarvis event bus.
It draws 60 frames a second while working, 30 when idle and none when hidden. `hero.webp` comes from the owner's own design.

`Engine.java` lives as long as the process and works without the screen. `JarvisService.java` keeps it alive with a microphone
notification ("always ready"), `Ears.java` records questions and `Wake.java` finds the name "Ҷарвис" in what was recognised on the
phone; speech without the name never leaves it. After a restart of the phone Android wants one touch before the microphone opens again.
The voice model is cut in two (`tools/make_tts.py`), so that speaking starts after the first half second of sound is ready.

Android 8 or newer, 64-bit ARM. Calls and text messages are only prepared; the user presses the button.

## Build

Needs JDK 17+, Android SDK 35, Gradle 8.14, Python 3.12.

    ./prepare.sh
    gradle assembleRelease -PkeyFile=/path/jarvis.keystore -PkeyPassword=...

`-Pemulator` makes a small x86_64 build without the models; copy them to `files/models` yourself. `python3 tests/test_core.py` checks the agent against a local fake model server.

The Tajik voice is licensed for non-commercial use only. See `app/src/main/assets/NOTICE.txt` before selling the app.
