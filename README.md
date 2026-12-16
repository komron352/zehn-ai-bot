# ZEHN AI

Telegram bot and Mini App powered by a FastAPI backend.

## AI provider routing

ZEHN AI supports an ordered fallback chain of OpenAI-compatible chat-completions providers. The existing primary provider remains compatible with the original configuration:

- `AI_API_KEY`
- `AI_BASE_URL` (defaults to `https://api.openai.com/v1`)
- `AI_MODEL`

Set `AI_PROVIDER_ORDER` to a comma-separated list to enable fallbacks, for example:

```text
AI_PROVIDER_ORDER=primary,backup1,backup2
```

For each fallback alias, add these variables in Render Environment:

- `AI_BACKUP1_API_KEY`
- `AI_BACKUP1_BASE_URL`
- `AI_BACKUP1_MODEL`

And, if using a second fallback:

- `AI_BACKUP2_API_KEY`
- `AI_BACKUP2_BASE_URL`
- `AI_BACKUP2_MODEL`

Aliases in `AI_PROVIDER_ORDER` are case-insensitive. Use letters, numbers, and underscores only. A fallback is skipped unless both its API key and model are configured. The router tries providers in order, uses a 30-second request timeout, disables SDK-level hidden retries, and logs provider names and exception types without logging API keys or raw provider error bodies.

All provider credentials must be stored as Render environment variables. Never put API keys in this repository, the Mini App, or client-side JavaScript.

This router is intended for providers that expose an OpenAI-compatible `/chat/completions` API. Provider quotas and supported models remain subject to each provider's own account and terms. It does not make free quotas unlimited.

## Local checks

Run the test suite with:

```bash
python -m unittest discover -s tests -v
```
