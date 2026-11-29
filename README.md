# GAPCUT AI

Telegram bot and Mini App for AI-assisted video editing and Reels covers.

## AI cover generator — Cloudflare Workers AI

The cover generator uses **FLUX.2 [klein] 4B** through the Cloudflare Workers AI REST API. It accepts a user photo or a selected video frame, generates a cinematic 9:16 background while using the uploaded image as an identity reference, then typesets the exact headline on the backend for legible Tajik/Russian text.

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
5. Open GAPCUT AI in Telegram and test the cover generator with one photo and a short headline.

### Free usage

Cloudflare Workers AI currently includes **10,000 Neurons per day** on the Free plan. The allowance is shared across Workers AI models and resets daily at 00:00 UTC. When the daily allowance is exhausted, further calls are blocked until reset on the Free plan. Usage beyond the free allowance requires a Paid plan and is billed by neuron usage. Actual cover count depends on image size and model usage.

Official references:
- https://developers.cloudflare.com/workers-ai/models/flux-2-klein-4b/
- https://developers.cloudflare.com/workers-ai/platform/pricing/
- https://developers.cloudflare.com/workers-ai/get-started/rest-api/
