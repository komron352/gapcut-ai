# OSONI МОНТАЖ

Telegram bot and Mini App for AI-assisted video editing and Reels covers.

## Tokens, purchases and invitations

- New user: `WELCOME_TOKENS` (0, they have to buy). One video costs `VIDEO_COST` (15), one cover `COVER_COST` (0, free). A failed job returns its tokens.
- Packs are sold for Telegram Stars: `TOKEN_PACKS`, `tokens:stars` separated by commas (`15:150,45:375,90:630`). The page also links to @aikomron, who sells tokens by hand with `/give`.
- Inviter reward: `INVITE_REWARD` (0), after the friend's first finished work.
- All of these are optional Render environment variables. The owner (`OWNER_TELEGRAM_ID`) and the accounts in `FREE_USER_IDS` are never charged.
- Owner commands in the bot: `/give <user id> <tokens>` and `/refund <payment id>`.

Render wipes the disk on restart, so balances and the list of finished videos live in `osoni_data.json`, a pinned
message in the owner's chat with the bot (`wallet.py`). **Do not delete that message.** Purchases are also checked against
Telegram's own payment list. Finished videos stay in the app for 2 days.

`/health` shows `wallet: true` when the storage works and `covers: true` when the Cloudflare keys are set.

## AI cover generator — Cloudflare Workers AI

`cover.html` sends a headline and up to 3 photos. The first photo is used as it is: **the person is never redrawn**, only the surroundings are tinted and melt into a dark coloured background. The LLM picks two objects, the translation and the list for the topic, **FLUX.2 [klein] 4B** (Cloudflare Workers AI) makes them on a green background, and `covers.py` cuts them out and adds the slanted white and gold headline, its Russian meaning, a short check list and curves of light in 9:16 or 16:9. The LLM picks one of five colour themes. Extra photos take the places of the objects. Without any photo FLUX draws the whole scene from the headline. If no object can be made, the cover is free.

### Required Render environment variables

Set these on the existing `gapcut-ai` backend service:

- `CLOUDFLARE_ACCOUNT_ID` — your Cloudflare Account ID.
- `CLOUDFLARE_API_TOKEN` — API token with **Workers AI Read** and **Workers AI Edit** permissions.

Optional:

- `CLOUDFLARE_FLUX_MODEL` — defaults to `@cf/black-forest-labs/flux-2-klein-4b`.

Do not put the API token in the frontend, GitHub source, or Telegram Mini App.

### Setup

1. Open Cloudflare Dashboard → Workers AI → Use REST API.
2. Create a Workers AI API token and copy the Account ID.
3. In Render → `gapcut-ai` → Environment, add the two required variables.
4. Save changes and redeploy the backend service.
5. Open OSONI МОНТАЖ in Telegram and test the cover generator with one photo and a short headline.

### Free usage

Cloudflare Workers AI currently includes **10,000 Neurons per day** on the Free plan. The allowance is shared across Workers AI models and resets daily at 00:00 UTC. When the daily allowance is exhausted, further calls are blocked until reset on the Free plan. Usage beyond the free allowance requires a Paid plan and is billed by neuron usage. Actual cover count depends on image size and model usage.

Official references:
- https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/
- https://developers.cloudflare.com/workers-ai/platform/pricing/
- https://developers.cloudflare.com/workers-ai/get-started/rest-api/

## Neon Glass edit style

`style=neon` (module `neon_style.py`) adds motion graphics on top of the normal cut: a typed search bar,
big titles behind the speaker's head, icon cards, a full-screen number card, word captions and a final
call-to-action panel with the contact entered in the editor.

Environment variables:

- `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` — OpenAI-compatible API that decides which graphic fits each
  phrase. Strongly recommended: without it simple rules are used and the texts are less precise.
- `NEON_LONG_EDGE` — output long edge, default `1280`. Use `960` on a very small server.

Bundled in `assets/neon`: Inter font (SIL OFL, see `Inter-OFL.txt`) and Google's MediaPipe
`selfie_segmenter.tflite` (Apache 2.0).

## Several takes

`POST /api/jobs` accepts up to 10 `file` fields (200 MB and 3 minutes together). `assemble.py` decides which
phrases stay and in which order: the LLM removes repeated takes, false starts and off-topic talk; without an
LLM, simple rules remove repeated lines. The result is at most 60 seconds.

## Speech recognition

- `ELEVENLABS_API_KEY` (optional, paid): ElevenLabs Scribe is used first, Groq Whisper is the fallback.
- Tajik speech is heard by a model on the server itself (`tajik_asr.py`, `assets/tajik_asr`, CC BY 4.0, see its NOTICE). It needs about 260 MB of free memory
  and runs as a separate process; when it cannot run, Whisper alone is used. Whisper also helps with names. `TAJIK_LOCAL=0` turns it off; `/health` shows `speech_tajik`.
- `GROQ_API_KEY`: Whisper. Tajik is recognised twice and the better result is used.
- When no `LLM_*` variable is set, the Groq key also provides the LLM (`GROQ_CHAT_MODEL`, default
  `openai/gpt-oss-120b`).

## Style gallery

The editor shows the templates from `web/styles.js` with looping previews. To add a template, append an entry
there and run `python tools/make_previews.py <id>`; the preview is made by the bot's own renderer. Pass
`--source clip.mp4` to use real footage (with a soundtrack) instead of the drawn speaker.

## Studio styles

`studio_style.py` draws six styles with the planning and speaker mask of `neon_style.py`: `gold`, `studio`
(replaces the background), `glow`, `poster`, `sale` and `store`. Fonts are in `assets/studio` (SIL OFL).

## Reels styles and text sounds

`reels_style.py` adds nine complete styles on top of the studio ones: `glass`, `gift`, `present` (speaker moves
into the lower half), `market`, `app`, `marker`, `cream`, `paper` and `fresh`. Each has its own text animation,
scenes, cards and transitions. `sound_cues` gives every text that appears a synthesised sound (`SFX_SPECS` in
`bot.py`); the editor sends the volume as `sound` and the text animation as `anim` (`mix` = the style's own).

### Transitions

`transitions.py` lays film burns and light leaks (`assets/transitions`) over the finished picture with "screen".
The brightest frame falls on the moment where two clips meet; inside a long shot they come between two phrases.
Each has its own sound. `trans` in `render_settings`: `auto`, `film`, `light` or `off`.
