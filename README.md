# veniceresch

A typed, async-first Python client for the [Venice.ai](https://venice.ai) API.

## Why this exists

- **Venice has no official Python SDK.** `github.com/veniceai` publishes a
  CLI, docs, MCP server, and x402 client — no Python library.
- **But they do publish an OpenAPI 3.0 spec** at
  `https://api.venice.ai/api/v1/swagger.yaml`.
- This project treats that spec as the source of truth for types and wraps
  it in a small hand-written `httpx` client with Venice-specific ergonomics
  (`venice_parameters`, typed errors, binary response handling, video
  polling helper).

### Is it the right SDK for you?

veniceresch is deliberately thin:

- **Spec-generated.** Types come from Venice's own swagger. A daily CI job
  flags upstream spec drift, and a test ties every documented endpoint (49 of
  49) to a client method.
- **Small footprint.** Native sync *and* async clients on `httpx`, three runtime
  dependencies (`httpx`, `pydantic`, `typing-extensions`), Python 3.10+.
- **No hidden behavior.** No retries, rate limiting or background threads.
  Failures are typed exceptions; `is_retryable(exc)` and `exc.retry_after` give
  your own retry policy what it needs.
- **Wire details handled.** Typed errors when a body isn't what the endpoint
  promised, job `retrieve` calls that cope with models answering with the
  finished file, image response-header metadata (`is_blurred`, the enhanced
  prompt, remaining balance). Checked by a live integration suite.

Pick it when you embed Venice in a service that already has its own retry,
logging and concurrency policy, or when you want types that track the spec
closely.

Pick [venice-py](https://github.com/sethbang/venice-py) instead if you want
batteries included: a CLI, built-in retries and rate limiting, x402 wallet
signing (EVM / Solana), TEE / end-to-end encryption, or a large set of
examples.

### What "typed" means here

You get **typed resource methods** (autocompleted kwargs, typed return
wrappers) while the client stays **tolerant of Venice API drift**. The
response wrappers are deliberately shallow: top-level fields are typed, but
nested collections are exposed as `dict[str, Any]` rather than strict
generated models — which is why the examples below index into dicts
(`response.choices[0]["message"]["content"]`, `created.data["apiKey"]`).
That keeps a renamed or dropped upstream field from breaking your call
mid-stream. Unknown fields are preserved on `.model_extra` instead of
raising. When you do want the strict nested form, validate an element
explicitly — e.g. `ModelResponse.model_validate(result.data[0])`. This is an
alpha-stage choice; don't expect deep end-to-end type safety on nested
payloads.

## Install

```bash
pip install veniceresch
```

## Quickstart

```python
import asyncio
from veniceresch import AsyncVeniceClient


async def main():
    async with AsyncVeniceClient(api_key="...") as client:  # or set VENICE_API_KEY
        response = await client.chat.create(
            model="llama-3.3-70b",
            messages=[{"role": "user", "content": "Hello!"}],
            venice_parameters={"include_venice_system_prompt": False},
        )
        print(response.choices[0]["message"]["content"])


asyncio.run(main())
```

The OpenAI-namespaced form works too — same call, identical HTTP:

```python
await client.chat.completions.create(
    model="llama-3.3-70b",
    messages=[{"role": "user", "content": "Hello!"}],
)
```

The most common OpenAI-compatible fields (`temperature`, `top_p`, `n`,
`stop`, `max_tokens`, `frequency_penalty`, `presence_penalty`, `seed`,
`tools`, `tool_choice`, `response_format`, `logprobs`) are named
parameters so your IDE can autocomplete them. Everything else Venice
accepts (`min_p`, `repetition_penalty`, `reasoning_effort`,
`prompt_cache_key`, `top_k`, …) still flows through as `**extra` and is
forwarded verbatim:

```python
await client.chat.create(
    model="llama-3.3-70b",
    messages=[{"role": "user", "content": "Summarize today's news."}],
    temperature=0.5,
    max_tokens=512,
    response_format={"type": "json_object"},
    tools=[{"type": "function", "function": {"name": "get_time"}}],
    tool_choice="auto",
    # Venice-specific extras still accepted via **extra:
    min_p=0.05,
    reasoning_effort="medium",
)
```

## Streaming

Pass ``stream=True`` to get an async iterator. **``await`` the call, then
``async for`` the iterator** (same contract as the ``openai`` SDK):

```python
stream = await client.chat.completions.create(
    model="llama-3.3-70b",
    messages=[{"role": "user", "content": "Tell me a story."}],
    stream=True,
)
async for event in stream:
    print(event.id, event.choices)  # ChatCompletionChunk: OpenAI-shaped deltas
```

`client.chat.stream(...)` is an explicit alias; it uses the same
await-then-iterate contract.

When you only want the text, wrap the stream in `text_deltas()`. It yields the
first choice's non-empty `delta.content` strings and skips everything else
(role openers, tool-call deltas, `reasoning_content`, the final usage chunk
with empty `choices`). The same function works on the sync client's iterator:

```python
from veniceresch import text_deltas

stream = await client.chat.stream(model="llama-3.3-70b", messages=[...])
async for text in text_deltas(stream):
    print(text, end="", flush=True)

for text in text_deltas(sync_client.chat.stream(model="llama-3.3-70b", messages=[...])):
    print(text, end="", flush=True)
```

Closing the `text_deltas()` iterator (e.g. `contextlib.aclosing` around an
early `break`) also closes the underlying stream and its HTTP connection.

`/responses` is its **own** Venice API (not an OpenAI-compatibility alias
for chat), but it streams through the same await-then-iterate contract:

```python
stream = await client.responses.create(
    model="venice-reasoning-1",
    input="Tell me a short joke.",
    stream=True,
)
async for event in stream:
    # Venice's per-chunk schema isn't in their swagger yet; known
    # identifier fields (id/object/created_at/model) are typed, and
    # everything else (deltas, block events, sequence numbers, …)
    # lands on event.model_extra.
    print(event.model_extra)
```

`client.responses.stream(...)` is the explicit alias.

## Image: generate, edit, multi-edit

```python
# JSON response (base64-encoded images in the dict)
result = await client.image.generate(model="flux-dev", prompt="a red cube", width=1024, height=1024)

# Raw bytes (PNG/JPEG/WebP)
png_bytes = await client.image.generate_binary(model="flux-dev", prompt="a red cube")

# Edit — accepts bytes, Path, base64 string, or URL
edited = await client.image.edit(
    image=Path("cat.png"),
    prompt="make it blue",
    model="flux-edit",
    safe_mode=False,  # omitted = the API key's safeMode decides whether NSFW is blurred
)

# Multi-edit (max image count is per model: capabilities.maxInputImages)
combined = await client.image.multi_edit(
    images=[img1_bytes, img2_bytes],
    prompt="merge them",
    model="flux-multi-edit",  # or model_id=, same thing (sent as modelId)
    quality="high",
)

# Upscale / background-remove
upscaled = await client.image.upscale(image=source_png, scale=2.0)
cutout = await client.image.background_remove(image_url="https://x/pic.png")
```

`edit` and `multi_edit` name every field of the spec's request schemas
(`aspect_ratio`, `resolution`, `output_format`, `safe_mode`, `enhance_prompt`,
`transparent_background`, …, plus `quality` on multi-edit); `**extra` still
forwards anything newer.

The binary methods (`generate_binary`, `edit`, `multi_edit`, `upscale`,
`background_remove`) return `ImageBytes`: a real `bytes` subclass, so it
writes to disk and compares like bytes, with Venice's response headers on
`.metadata`. `image.generate()` exposes the same `.metadata`:

```python
edited = await client.image.edit(image=src, prompt="...", enhance_prompt=True)
edited.save("out.png")  # or Path("out.png").write_bytes(edited)
edited.metadata.is_blurred  # x-venice-is-blurred → bool | None
edited.metadata.enhanced_prompt  # x-venice-enhanced-prompt, URL-decoded
edited.metadata.headers  # every x-venice-* header, raw
```

Fields are `None` when Venice didn't send the header. Slicing or
concatenating returns plain `bytes` without the metadata.

To write `image.generate()`'s base64 images to disk, use `save_all()`. It names
the files `{prefix}-{i}.{ext}`, takes the extension from the image bytes
(png / jpg / webp), and creates the directory if needed:

```python
result = await client.image.generate(model="flux-dev", prompt="a red cube", variants=2)
paths = result.save_all("out/", prefix="cube")  # [out/cube-0.png, out/cube-1.png]
```

Both helpers do blocking file I/O; in async code, wrap them with
`await asyncio.to_thread(result.save_all, "out/")` if that matters.

### OpenAI-compatible image alias

Drop-in replacement for `openai.images.generate(...)`. Hits Venice's
separate `/images/generations` endpoint, which accepts the full OpenAI
parameter set (many are accepted for compatibility but not used by
Venice — see the endpoint's swagger for the list). `n` is clamped to 1.

```python
result = await client.images.generate(
    prompt="a red cube",
    n=1,
    size="1024x1024",
    response_format="b64_json",
)
print(result.data[0]["b64_json"])
```

`client.image` (singular) is the primary Venice-native image surface and
covers more endpoints (edit, multi-edit, upscale, background-remove,
styles). `client.images` (plural) exists only for OpenAI compatibility.

## Video: queue + poll

```python
queued = await client.video.queue(model="video-v1", prompt="a cat", duration="5s")

# Poll until done (raises VeniceVideoTimeoutError at timeout):
result = await client.video.wait_for_completion(
    model="video-v1",
    queue_id=queued.queue_id,
    timeout_s=600,
    poll_interval_s=2.0,
)
print(result.status)  # "COMPLETED"

# Fetch the MP4 bytes:
mp4 = await client.video.retrieve_binary(model="video-v1", queue_id=queued.queue_id)
```

`wait_for_completion` waits for a *terminal* state, not necessarily a
*successful* one: by default it returns the final response for any
non-PROCESSING status (so unknown terminal statuses are tolerated). Pass
`raise_on_failed=True` to instead raise `VeniceVideoFailedError` /
`VeniceAudioFailedError` on a known failure status (`FAILED`, `CANCELLED`,
`ERROR`); the final response is on the error's `.result`.

Direct-bytes video models answer `/video/retrieve` with the finished MP4
itself once the job completes, not a JSON status. `retrieve()` /
`wait_for_completion()` fold that into `status="COMPLETED"` with the bytes on
`result.video`. VPS-backed models return a JSON `COMPLETED` status
(`result.video` is `None`); fetch their media with `video.download(...)`,
which handles both model families:

```python
mp4 = result.video or await client.video.download(
    model="video-v1", queue_id=queued.queue_id, download_url=queued.download_url
)
```

Queue / retrieve / quote / complete all return typed
Pydantic models (`VideoQueueResponse`, `VideoRetrieveResponse`, etc.).
Attribute access everywhere — ``queued.queue_id`` and
``result.status``, not dict indexing.

`model` is optional on the follow-up calls (`retrieve`, `complete`,
`download`, `wait_for_completion`) — Venice resolves the job from `queue_id`.
`prompt` is optional on `queue`, for enhancement/upscale models (e.g. Topaz)
that take a `video_url` plus `enhancement_model`, `target_fps`,
`slowdown_factor`, … (all forwarded via `**extra`).

Two typed options change what gets rendered:

- `draft=True` (models with `supportsDraftMode`) renders a fast 480p draft.
  Queue again with `draft_task_id=` to upgrade it to HD.
- `hdr=True` (models whose `/models` entry has `capabilities.supportsHdr`)
  renders HDR at a resolution from `settings.hdrResolutions`. The HDR rate
  isn't in the model list, so quote it first:

```python
for m in (await client.models.list(type="video")).parsed_data():
    if m.capabilities is not None and m.settings is not None:  # HDR-capable
        res = m.settings.hdrResolutions[0]
        quote = await client.video.quote(model=m.id, duration="5s", resolution=res, hdr=True)
```

`video.transcribe()` is **deprecated**: Venice retired `/video/transcriptions`
(HTTP 410). It now raises `VeniceGoneError` without a network call. For video
analysis use `chat.create(...)` with a `video_url` content part on a model
whose `model_spec.capabilities.supportsVideoInput` is true.

## Audio: TTS, transcription, queued generation

```python
mp3_bytes = await client.audio.create_speech(input="Hello world", voice="nova")
transcript = await client.audio.transcribe(file=Path("clip.wav"), model="whisper-1")
print(transcript.text)
```

Every `file=` argument (here, voice cloning, and `augment.parse`/`parse_text`)
accepts raw `bytes`, a path (`str` or `Path`), or a binary file-like object —
e.g. `transcribe(file=open("clip.wav", "rb"), ...)` or a `BytesIO`. Paths and
file handles are **streamed** to the server rather than buffered in memory; a
handle you pass in is left open for you to close. (The base64 `image.*`
endpoints accept the same input forms but must buffer in full — pass an
`https://` URL to skip uploading large local files.)

Queued audio generation mirrors video — `client.audio.queue(...)` →
`AudioQueueResponse`, poll `client.audio.retrieve(...)` /
`wait_for_completion(...)` → `AudioRetrieveResponse`, then
`retrieve_binary(...)` for the audio bytes. Models that answer the final poll
with the audio itself (e.g. `elevenlabs-tts-*`) put it on `result.audio`
directly.

**Voice cloning.** `client.audio.create_cloned_voice(...)` uploads a sample
(multipart) and returns a `vv_<id>` handle to reuse as the `voice` argument
of `create_speech` with the same `model`. Handles expire after ~7 days.

```python
voice = await client.audio.create_cloned_voice(
    file=Path("sample.mp3"),
    model="tts-chatterbox-hd",
)
mp3 = await client.audio.create_speech(
    input="Now in the cloned voice.",
    voice=voice.id,
    model="tts-chatterbox-hd",
)
```

**Voice changer (speech-to-speech).** `client.audio.voice_changer` re-records
a source recording in another voice, preserving delivery and timing. Pass
exactly one of `file=` (multipart upload) or `audio_url=`. Its retrieve returns
JSON while running and the audio bytes when done; the SDK folds both into
`VoiceChangerRetrieveResponse` (`.status`, `.audio`, `.audio_format`, …):

```python
quote = await client.audio.voice_changer.quote(model="vc-model", duration_seconds=90)
job = await client.audio.voice_changer.queue(
    model="vc-model",
    file=Path("take.wav"),
    voice="aria",
    remove_background_noise=True,
)
done = await client.audio.voice_changer.wait_for_completion(
    model="vc-model",
    queue_id=job.queue_id,
    delete_media_on_completion=True,
)
Path("converted.mp3").write_bytes(done.audio)
```

A queued conversion is charged immediately — if the `queue` response is lost,
poll `retrieve` rather than queueing again.

## Models / embeddings / billing

```python
models = await client.models.list(type="video")
emb = await client.embeddings.create(input="hello", model="embed-v1")
balance = await client.billing.balance()

# Usage ledger: cursor-paginated, ascending by timestamp.
async for entry in client.billing.iter_usage_history(
    currency="USD",
    start_timestamp=datetime(2026, 10, 1, tzinfo=timezone.utc),
):
    print(entry["timestamp"], entry["sku"], entry["amount"])

# One page at a time (filters on the first call, then only the cursor):
page = await client.billing.usage_history(page_size=500)
if page.nextCursor:
    page = await client.billing.usage_history(cursor=page.nextCursor)

# CSV export of a page; the next cursor comes from the x-next-cursor header.
csv_page = await client.billing.usage_history_csv(currency="DIEM")
```

`models.list()` returns `.data` as plain dicts (drift-tolerant). For typed
metadata, `parsed_data()` validates each record into a `ModelResponse`; the
`model_spec.constraints` / `.pricing` unions narrow with the public aliases in
`veniceresch.types`:

```python
from veniceresch.types import InpaintModelConstraints, ModelType, TextModelPricing

for m in (await client.models.list(type="all")).parsed_data():
    spec = m.model_spec
    if m.type == ModelType.text and isinstance(spec.pricing, TextModelPricing):
        print(m.id, spec.pricing.input.usd, spec.pricing.output.usd)
    if isinstance(spec.constraints, InpaintModelConstraints):
        print(m.id, "max input images:", spec.constraints.maxInputImages)
```

Constraint variants: `TextModelConstraints`, `ImageModelConstraints`,
`VideoModelConstraints`, `InpaintModelConstraints` (union: `ModelConstraints`).
Pricing variants: `TextModelPricing`, `ImageModelPricing`, `TtsModelPricing`,
`AsrModelPricing`, `InpaintModelPricing`, `MusicGenerationPricing`,
`MusicPerSecondPricing`, `DurationTierPricing`, `PerThousandCharactersPricing`
(union: `ModelPricing`). Also `ModelSpec`, `ModelCapabilities`, `ModelType`
(the model kind), `VideoModelType` (`text-to-video` / `image-to-video`), and
`VideoModelCapabilities` / `VideoModelSettings` for the top-level HDR fields
on video models.
Import these rather than the numbered `Constraints1` / `Pricing4` classes in
`_generated`, whose names can shift when the spec is regenerated.

`billing.usage()` / `iter_usage()` are **deprecated**: Venice sunset
`/billing/usage` on 2026-09-16 (HTTP 410). They raise `VeniceGoneError`
without a network call. Migrate `page`/`limit` → `page_size` + cursor and
`start_date`/`end_date` → `start_timestamp`/`end_timestamp`.

## Augment: scrape, search, parse

```python
scraped = await client.augment.scrape(url="https://example.com")
results = await client.augment.search(query="venice ai", limit=5)

# Parse a PDF/DOCX/XLSX/text file — JSON form returns {text, tokens}
parsed = await client.augment.parse(file=Path("doc.pdf"))
print(parsed.text, parsed.tokens)

# Plain-text form returns a str directly (Accept: text/plain)
raw_text = await client.augment.parse_text(file=Path("doc.pdf"))
```

## Decisions (beta)

`client.decisions.create(...)` evaluates a `state` (a string, or structured
JSON such as a chat log) against a map of typed questions and returns one
structured answer per key — typed judgments, not generated text. Question
types: `noul` (yes/no probability), `choice` (one option + full distribution)
and `score` (position on an ordered rubric). Venice marks the endpoint beta,
so answers are plain dicts.

```python
result = await client.decisions.create(
    model="jev-latest",
    state=[{"role": "user", "content": "BUY NOW!!! limited offer"}],
    questions={
        "is_spam": {"type": "noul", "instructions": "Is this message spam?"},
        "tone": {
            "type": "choice",
            "instructions": "Tone?",
            "criteria": {"angry": None, "calm": None, "excited": None},
        },
    },
)
print(result.answers["is_spam"]["noul"], result.answers["tone"]["choice"])
```

List decision models with `client.models.list(type="decision")`. Upstream's
`/systemone` path is an alias of `/decisions`; the SDK calls `/decisions`.

## Characters

```python
listing = await client.characters.list(sort_by="featured", limit=20)
for item in listing.data:
    print(item["slug"], item["name"])

character = await client.characters.get("lucy")
reviews = await client.characters.reviews("lucy", page=1, page_size=20)
print(reviews.summary, reviews.pagination)
```

Query parameters use Python snake_case (`is_adult`, `is_pro`,
`is_web_enabled`, `sort_by`, `sort_order`, `model_id`, `page_size`); the
client translates them to the camelCase Venice expects.

## API key management

`client.api_keys.*` wraps Venice's `/api_keys/*` routes — these normally
require an **admin**-scope key (inference keys don't grant access to key
management, so expect `VeniceAuthError` on the wrong key type).

```python
keys = await client.api_keys.list()
detail = await client.api_keys.get("k1")
created = await client.api_keys.create(
    api_key_type="INFERENCE",
    description="my bot",
    consumption_limit={"usd": 50, "diem": 10},
)
print(created.data["apiKey"])  # only returned once — save it now

await client.api_keys.update(id="k1", description="renamed")
await client.api_keys.delete("k1")

# Access controls (create / update / generate_web3_key):
await client.api_keys.create(
    api_key_type="INFERENCE",
    description="locked-down bot",
    consumption_limit={"usd": 20},
    limit_period="MONTH",  # EPOCH (daily, default) | MONTH | LIFETIME
    model_privacy="PRIVATE_ONLY",  # ALL | PRIVATE_TEXT | PRIVATE_ONLY
    ip_allowlist=["203.0.113.7", "10.0.0.0/8"],
    safe_mode=True,  # blur adult images by default; new keys default to False
)
await client.api_keys.update(id="k1", ip_allowlist=[])  # [] clears the allowlist

limits = await client.api_keys.rate_limits()
exceedances = await client.api_keys.rate_limits_log()
```

The `/api_keys/generate_web3_key` endpoints mint a key from a wallet
signature instead of an admin token; they skip the default `Authorization`
header automatically. Venice returns a readable message bound to your wallet
and key type; sign that with `personal_sign`, using your own signer:

```python
challenge = await client.api_keys.generate_web3_key_challenge(
    address="0x...",
    api_key_type="INFERENCE",  # or "ADMIN"
)
signature = my_wallet.personal_sign(challenge.data["message"])  # your signing code

minted = await client.api_keys.generate_web3_key(
    api_key_type="INFERENCE",  # must match the signed message
    address="0x...",
    signature=signature,
    token=challenge.data["token"],
)
print(minted.data["apiKey"])
```

Calling `generate_web3_key_challenge()` without `address=` still works but
returns Venice's legacy token, which stops being accepted on 2026-12-26; it
emits a `DeprecationWarning`.

## x402 (wallet-paid credit)

`client.x402.*` wraps Venice's `/x402/*` routes. These use wallet-based
auth — not the bearer token — so this SDK accepts the signed header
payloads as strings and sends them verbatim. We don't bundle a wallet
signer; generate the SIWE / `X-402-Payment` payloads with whatever
tooling you already use.

```python
balance = await client.x402.balance("0xabc...", siwx_header=siwe_payload)
print(balance.data["balanceUsd"], balance.data["canConsume"])

history = await client.x402.transactions(
    "0xabc...",
    siwx_header=siwe_payload,
    limit=25,
)
```

`top_up` returns the credited-balance payload on success. Calling it with
no header triggers Venice's 402 discovery flow, which raises
`VeniceX402PaymentRequiredError` carrying the accepted payment options on
`.accepts`:

```python
from veniceresch import VeniceX402PaymentRequiredError

try:
    await client.x402.top_up()  # no header → discovery
except VeniceX402PaymentRequiredError as exc:
    for option in exc.accepts:
        print(option["network"], option["asset"], option["amount"], option["payTo"])
    signed = my_wallet.sign_x402_payment(exc.accepts[0])
    credited = await client.x402.top_up(payment_header=signed)
    print(credited.data["newBalance"])
```

## Crypto JSON-RPC proxy

`client.crypto` proxies JSON-RPC 2.0 calls to supported chains, billed per
credit. `networks()` lists valid network slugs (public, no auth). `rpc()`
mirrors the request shape — a `dict` for a single call, a `list` for a batch
of up to 100. Pass `siwx_header=` to pay with an x402 wallet instead of the
default API key, or `idempotency_key=` for safe retries.

```python
slugs = (await client.crypto.networks()).networks

chain_id = await client.crypto.rpc(
    "ethereum-mainnet",
    {"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1},
)
print(chain_id["result"])
```

Per-request JSON-RPC failures come back as HTTP 200 with an `error` field on
the response item — they do not raise.

## Auto-pagination

Four list endpoints ship companion `iter_*` methods that walk every
page for you. They return an `AsyncPaginator` (or `Paginator` on the
sync client) — iterate it to get one item at a time, or call
`.iter_pages()` to get whole response objects:

```python
async for tx in client.x402.iter_transactions("0xabc...", siwx_header=siwe_payload):
    print(tx["id"], tx["amount"])

# Or page-by-page:
async for page in client.x402.iter_transactions("0xabc...", siwx_header=siwe_payload).iter_pages():
    print(f"{len(page.data['transactions'])} transactions on this page")
```

The same pattern works for `client.characters.iter_list(...)`,
`client.characters.iter_reviews(slug)`, and
`client.billing.iter_usage_history(...)` (cursor-based). No HTTP request
fires until iteration starts. The single-page methods (`transactions`,
`list`, `reviews`, `usage_history`) still work unchanged.

## Error handling

Every failure raises a subclass of `VeniceError`. HTTP responses map to
`VeniceAPIError`; transport-level failures (DNS, TLS, timeouts) map to
`VeniceConnectionError` / `VeniceTimeoutError`:

| Exception | When |
|---|---|
| `VeniceAuthError` | 401 — bad or missing API key |
| `VeniceInsufficientBalanceError` | 402 — balance exhausted |
| `VeniceX402PaymentRequiredError` | 402 from an x402 endpoint — body is an x402 discovery payload (`x402_version`, `accepts`), not an error |
| `VeniceValidationError` | 400 / 422 — bad request shape |
| `VeniceProviderContentPolicyError` | 422 — upstream provider rejected on content policy (`recommended_model`, `credits_refunded`); detected by body shape |
| `VenicePermissionError` | 403 — authenticated but not allowed (e.g. key's `ip_allowlist` excludes the source IP; a wrong key *type* is 401 `VeniceAuthError`) |
| `VeniceNotFoundError` | 404 |
| `VeniceConflictError` | 409 — e.g. `video.complete` before the media is ready |
| `VeniceGoneError` | 410 — endpoint retired (`sunset`, `deprecation`, `link` from headers) |
| `VenicePayloadTooLargeError` | 413 — request payload exceeds Venice's size limit |
| `VeniceRateLimitError` | 429; `retry_after` holds the server's `Retry-After` (see [Retrying](#retrying)) |
| `VeniceServerError` | 5xx |
| `VeniceContentViolationError` | body contained `suggested_prompt` (any status); image rejections may also set `recommended_model` and `retryable` |
| `VeniceUnexpectedContentTypeError` | 2xx body doesn't match the request: a JSON call got binary/HTML/empty (raw bytes on `exc.response.content`), or a binary call got JSON/text |
| `VeniceConnectionError` | DNS / TLS / connection reset / proxy failure |
| `VeniceTimeoutError` | request or response timed out |

```python
from veniceresch import VeniceContentViolationError

try:
    await client.image.generate(model="m", prompt="...")
except VeniceContentViolationError as exc:
    if exc.suggested_prompt:
        retry = await client.image.generate(model="m", prompt=exc.suggested_prompt)
```

`VeniceConnectionError.__cause__` is the underlying `httpx` exception if
you need to introspect it.

Every `VeniceAPIError` built from a response also carries:

- `exc.request_id`: Venice's ID for the request (UUIDv7, from `X-Request-Id`
  or the body's `venice_request_id`). Log it; support asks for it.
- `exc.inference_request_id`: set when the request reached inference.
- `exc.credits_refunded`: `True` / `False` when the body says whether you were
  charged (content-policy rejections, failed video jobs), else `None`.

A video job that failed at submit time comes back from `video.retrieve` (and so
from `wait_for_completion`) as an HTTP error with `credits_refunded` set, as a
400 / 413 / 422 / 500 / 503 depending on the failure.

### Retrying

The SDK never retries by itself, so your policy stays yours. Two helpers
make it easy to write one:

- `veniceresch.is_retryable(exc)` is True for transport failures, 408, 429
  and 5xx, and for a content violation whose body says `retryable: true`.
  Everything else is False: auth, balance, validation, not found, failed jobs
  (including any error carrying `credits_refunded`, even a 5xx: the work already
  ended), and `wait_for_completion` deadlines (the job may still be running, so poll
  again instead of resubmitting).
- `exc.retry_after` (on every `VeniceAPIError`) holds the seconds the server
  asked you to wait, from `Retry-After`, or `None`. Any `x-ratelimit-*` /
  `ratelimit-*` headers are on `exc.rate_limit_headers`.

A dependency-free loop:

```python
import asyncio
import random

from veniceresch import is_retryable


async def with_retries(call, *, attempts=5, base=0.5, cap=30.0):
    for attempt in range(attempts):
        try:
            return await call()
        except Exception as exc:
            if attempt == attempts - 1 or not is_retryable(exc):
                raise
            delay = getattr(exc, "retry_after", None)
            if delay is None:
                delay = min(cap, base * 2**attempt) * random.uniform(0.5, 1.0)
            await asyncio.sleep(delay)


models = await with_retries(lambda: client.models.list())
```

The same with [tenacity](https://tenacity.readthedocs.io/):

```python
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential_jitter

from veniceresch import is_retryable

_backoff = wait_exponential_jitter(max=30)


def _wait(retry_state):
    delay = getattr(retry_state.outcome.exception(), "retry_after", None)
    return delay if delay is not None else _backoff(retry_state)


retrying = AsyncRetrying(
    retry=retry_if_exception(is_retryable),
    wait=_wait,
    stop=stop_after_attempt(5),
    reraise=True,
)
models = await retrying(client.models.list)
```

Retrying requests that aren't idempotent (`video.queue`, `x402.top_up`,
anything billed) is your call: a 5xx can arrive after Venice accepted the work.

## Sync client

```python
from veniceresch import VeniceClient

with VeniceClient(api_key="...") as client:
    for event in client.chat.completions.create(
        model="...",
        messages=[...],
        stream=True,
    ):
        ...
```

Sync `stream()` returns an iterator directly (no `await` — that form is
async-only).

## Development

Types come from Venice's upstream OpenAPI spec, regenerated via
`bash scripts/regen_types.sh` (pulls the latest swagger, runs
`datamodel-code-generator`, writes `src/veniceresch/_generated.py`). Pass
`--offline` to use the pinned `vendor/venice-swagger.yaml` instead.

Work in a project virtualenv, not your system Python. A system-wide
editable install points every other program on the machine at your working
tree. On a shared host that can break services that import `veniceresch`
(sandboxed ones can't even see the checkout), so the test suite refuses to run
on a distro system interpreter.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && ruff format --check .
mypy src/veniceresch
pytest                                    # unit tests (offline, respx-mocked)
VENICE_API_KEY=... pytest tests/integration -m integration  # smoke
VENICE_API_KEY=... VENICE_INTEGRATION_PAID=1 pytest tests/integration -m integration  # + billed jobs
VENICE_ADMIN_API_KEY=... pytest tests/integration -m integration  # + admin-only (billing) checks
```

Run `bash scripts/regen_types.sh` with the venv active too (it uses
`datamodel-codegen` from the dev extras).

## Endpoint coverage

| Group | Covered | Gap |
|---|---|---|
| chat | `/chat/completions` | — |
| responses | `/responses` (streaming + non-streaming) | — |
| image | `/image/generate`, `/image/edit`, `/image/multi-edit`, `/image/upscale`, `/image/background-remove`, `/image/styles`, `/images/generations` (OpenAI alias via `client.images.generate`) | — |
| video | `/video/queue`, `/video/retrieve`, `/video/quote`, `/video/complete` | `/video/transcriptions` retired upstream (410) — deprecated stub |
| audio | `/audio/speech`, `/audio/voices` (voice cloning), `/audio/transcriptions`, `/audio/queue`, `/audio/retrieve`, `/audio/quote`, `/audio/complete`, `/audio/voice-changer/{queue,quote,retrieve,complete}` | — |
| models | `/models`, `/models/traits`, `/models/compatibility_mapping` | — |
| embeddings | `/embeddings` | — |
| billing | `/billing/balance`, `/billing/usage-history` (JSON + CSV), `/billing/usage-analytics` | `/billing/usage` sunset upstream (410) — deprecated stub |
| decisions | `/decisions` (beta; `/systemone` is an upstream alias) | — |
| augment | `/augment/scrape`, `/augment/search`, `/augment/text-parser` | — |
| characters | `/characters`, `/characters/{slug}`, `/characters/{slug}/reviews` | — |
| api_keys | `/api_keys` (list/create/update/delete), `/api_keys/{id}`, `/api_keys/rate_limits`, `/api_keys/rate_limits/log`, `/api_keys/generate_web3_key` (GET + POST) | — |
| x402 | `/x402/balance/{walletAddress}`, `/x402/top-up`, `/x402/transactions/{walletAddress}` | — |
| crypto | `/crypto/rpc/networks`, `/crypto/rpc/{network}` (JSON-RPC proxy) | — |

All 49 live paths in Venice's current OpenAPI spec (`20261216`) are covered
(`/systemone` via its `/decisions` alias). The two retired paths keep
deprecated stubs that raise `VeniceGoneError` and go away in 1.0. The x402 and
web3 endpoints use wallet-based auth — this SDK accepts the signed header
payloads you produce (SIWE / `X-402-Payment`) and forwards them verbatim;
it does not bundle a wallet signer.

Non-goals (unchanged from v0.1): retry/backoff, CLI, SSE parsing beyond
decoded JSON events, tool-use schema builders.

## License

MIT.
