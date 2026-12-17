# Changelog

All notable changes to this project will be documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

## [0.12.0] — 2026-12-16

Synced to Venice API spec `20261216` (was `20261123`). Ships before
2026-12-26, when Venice stops accepting the legacy wallet key-request token.
Additive: no renames, removals or exception reclassification.

### Added

- **Address-bound wallet challenge:**
  `api_keys.generate_web3_key_challenge(address=, api_key_type=)` sends
  `?address=&apiKeyType=`, and Venice answers with `data["message"]`, a
  readable message bound to the wallet and key type, to sign with
  `personal_sign`. The `token` goes back to `generate_web3_key` as before.
  Calling it without `address=` still works, but it returns the legacy token,
  which Venice stops accepting on **2026-12-26**, so that form now emits a
  `DeprecationWarning`. Passing `api_key_type=` without `address=` raises
  `ValueError`. Live-checked.
- **`safe_mode=`** on `api_keys.create()` and `api_keys.generate_web3_key()`
  (`safeMode` on the wire): whether image requests made with the key blur
  adult content by default. It can only be set at creation.
- **`VeniceAPIError.request_id`** (from `X-Request-Id`, else the body's
  `venice_request_id`) and **`.inference_request_id`**
  (`X-Inference-Request-Id` / body). Venice now sends a UUIDv7
  `X-Request-Id` on every response. Live-checked on a rejected request.
- **`VeniceAPIError.credits_refunded`**, read from any error body (`None`
  when absent). It is set on image content-policy rejections and on video jobs
  that failed at submit time, which `/video/retrieve` now replays as an HTTP
  400 / 413 / 422 / 500 / 503 error (new `VideoTaskFailedError` schema).
  `VeniceProviderContentPolicyError` keeps the nested value it already read.
- New spec fields that need no wrapper change:
  - `venice_parameters.web_search_provider` (`"exa"` / `"brave"`) passes
    through the existing dict.
  - Video: durations up to `"60s"`, prompts up to 52,000 characters, up to 50
    reference images, `input_duration` on `video.quote()` (through
    `**extra`).
  - `reference_video_plus_output_max_seconds` on `VideoModelConstraints`.
  - Model-deprecation headers (`Deprecation`, `Sunset`,
    `x-venice-deprecated*`) are now declared on 18 operations. They aren't
    surfaced beyond images yet (BACKLOG #25).

### Changed

- **`is_retryable()` returns `False` for any error carrying `credits_refunded`**,
  including a 5xx. A failed video job replayed by `/video/retrieve` gives the
  same answer on every poll, so retrying it would loop. Exception classes are
  unchanged: a 503 replay is still `VeniceServerError`.
- **Image blurring now depends on the API key.** When an image request omits
  `safe_mode`, the API key's `safeMode` decides. Keys from before the setting
  existed blur; newer keys don't. Docstrings and the README no longer say
  blurring is on by default.
- **Spec source moved.** `github.com/veniceai/api-docs` now 404s.
  `regen_types.sh` and `spec_drift.py` fetch
  `https://api.venice.ai/api/v1/swagger.yaml` (the same bytes as
  `docs.venice.ai/swagger.yaml`), and the drift workflow runs daily instead of
  weekly.
- Regen moved the model-kind enum from `Type101` to `Type102`. The public
  `ModelType` alias was re-bound, so nothing changes for callers.
- `image.edit()` / `image.multi_edit()`: the spec's model list gains
  `flux-3-1-image-edit`, `flux-3-1-image-fast-edit` and `nano-banana-3-edit`
  (multi-edit also `luma-uni-1-edit` / `luma-uni-1-max-edit`) and drops
  `gpt-image-1-5-edit`. `model` was already a plain `str`.

## [0.11.0] — 2026-11-24

Synced to Venice API spec `20261123` (was `20261113`): video HDR, plus stream
and image conveniences (`text_deltas()`, image save helpers). Additive: no
renames or removals.

### Added

- **`veniceresch.text_deltas(stream)`** (BACKLOG #23): yields just the text
  from a chat-completion stream, for both the async iterator
  (`async for text in text_deltas(await client.chat.stream(...))`) and the sync
  one. It follows the first choice and skips chunks without text content (role
  openers, tool-call deltas, `reasoning_content`, the usage chunk with empty
  `choices`, `null` / empty `content`). Closing it closes the underlying
  stream. Passing the un-awaited coroutine raises a `TypeError` that says to
  `await` it. The raw `ChatCompletionChunk` iterator is unchanged.
- **Image save helpers** (BACKLOG #24): `ImageBytes.save(path)` writes the
  bytes and returns the `Path`. `GenerateImageResponse.save_all(directory,
  prefix="image")` decodes every base64 image to `{prefix}-{i}.{ext}`, with
  the extension taken from the magic bytes (png / jpg / webp), else the
  request's `format` (used only if it is plain letters/digits, since the
  server echoes it into a file name), else `bin`. It creates the directory if
  needed. Both are blocking; async callers can use `asyncio.to_thread`.
- **Video HDR** (spec `20261121`): `video.queue()` / `video.quote()` take
  `hdr=`. It works on models whose `/models` entry has
  `capabilities.supportsHdr`, at a resolution in `settings.hdrResolutions`.
  Venice answers 400 otherwise, and the HDR rate is only available from a
  quote. New public aliases for the new top-level model-list objects:
  `VideoModelCapabilities` (`supportsHdr`) and `VideoModelSettings`
  (`hdrResolutions`); `VideoModelConstraints` gains `supportsHdr` /
  `hdrResolutions`. Note that `VideoModelCapabilities.supportsHdr` is a
  one-member enum (the spec says `enum: [true]`), not a `bool`: check
  `model.capabilities is not None`, or its truthiness.
- New spec fields that need no wrapper change: `extra_content`
  (`google.thought_signature`) on assistant messages, both sent and received;
  `cache_creation_5m_input_tokens`, `cache_creation_1h_input_tokens` and
  `cache_write_tokens` in chat `usage.prompt_tokens_details`; `cache_write_1h`
  on `TextModelPricing` (and its `extended` tier).

### Changed

- Synced to Venice API spec `20261123` (was `20261113`). Besides the
  additions above:
  - `image.generate()`: `width` / `height` go up to 4096 (was 1280). The SDK
    never enforced the limit.
  - `image.edit()` / `image.multi_edit()`: four more edit models in the
    spec's list (`ideogram-v4-6-edit`, `kling-v4-image-edit`,
    `mai-image-2-7-edit`, `mai-image-2-7-flash-edit`). `model` was already a
    plain `str`.
  - x402 wallet auth (`SIGN-IN-WITH-X`) is no longer accepted on `/video/*`
    and `/audio/voice-changer/*`; they need an API key. The SDK never offered
    wallet auth on those methods, so nothing changes for callers.
  - The x402 sign-in 401 on `/x402/balance` and `/x402/transactions` can also
    carry `code: "X402_USER_NOT_ALLOWED"` (the wallet's Venice account is
    banned or deleted). It still raises `VeniceAuthError` with the code on
    `error_body`.
  - Internal: the regen gave the generator's bare `Capabilities` name to the
    new top-level HDR object, so the public `veniceresch.types.ModelCapabilities`
    alias (`model_spec.capabilities`) was re-bound to `Capabilities1`. Nothing
    changes for callers; the alias guard test caught it.

### Documentation

- README: a "Is it the right SDK for you?" section saying what veniceresch is
  for and when to pick venice-py instead (BACKLOG #27).

### Development

- New free-tier live check `test_chat_stream_text_deltas`: the first
  integration test that exercises real chat SSE framing.
- New paid live check `test_image_generate_save_all` (one small image per
  format: png, jpeg, webp) asserts `save_all()` picks the extension from the
  real payload's magic bytes; the paid image-edit check now also round-trips
  `ImageBytes.save()`.
- New free-tier live check `test_video_quote_hdr`: finds a video model that
  advertises HDR, checks its `/models` entry parses to the new aliases, and
  quotes it with and without `hdr=True`.

## [0.10.0] — 2026-11-16

Synced to Venice API spec `20261113` (was `20261108`): video draft mode, plus
helpers for caller-owned retries. Additive: no renames or removals.

### Added

- **Video draft mode** (Seedance 2.5 and other models with
  `supportsDraftMode`): `video.queue()` / `video.quote()` take `draft=` and
  `draft_task_id=`. `draft=True` renders a fast 480p draft; queueing again with
  `draft_task_id` upgrades it to HD. Passing both raises `ValueError` before any
  request (Venice rejects the combination). `VideoQueueResponse` and
  `VideoRetrieveResponse` gain typed `draft_task_id`, `draft_expires_at` and
  `can_upgrade_to_hd`.
- New spec fields that pass through `**extra` with no wrapper change:
  `image_references` / `video_references` on `video.queue()`, `image_url` on
  `video.quote()`, `reference_audio_urls` on `audio.queue()`, `assets` on
  `decisions.create()`. The typed model metadata picks up
  `model_spec.supports_reference_audios` / `max_reference_audios` and
  `VideoModelConstraints.per_reference_audio`.

- **Helpers for caller-owned retries** (BACKLOG #22). The SDK still never
  retries, but now gives you what a retry policy needs:
  `veniceresch.is_retryable(exc)` (True for transport failures, 408, 429, 5xx,
  and content violations marked `retryable: true`; False for everything else,
  including `wait_for_completion` deadlines and failed jobs), and on every
  `VeniceAPIError`: `retry_after` (seconds from the `Retry-After` header,
  delta-seconds or HTTP date) and `rate_limit_headers` (raw `x-ratelimit-*` /
  `ratelimit-*` headers). The README has a dependency-free loop and a
  `tenacity` recipe.

### Changed

- `image.edit()` / `image.multi_edit()`: `aspect_ratio` is no longer an enum
  upstream (the parameter was already a plain `str`).
- x402 sign-in failures (401 on `/x402/balance`, `/x402/transactions`,
  `/x402/top-up`) now carry `code` (`X402_SIGN_IN_*`) and `invalidReason` in
  the body; they still raise `VeniceAuthError` with those on `error_body`.
- Internal: the regen renumbered the generated model-kind enum (`Type99` →
  `Type101`); the public `veniceresch.types.ModelType` alias was re-bound, so
  nothing changes for callers. The guard test from 0.8.0 caught it.

### Development

- A weekly workflow (`spec-drift.yml`, script `scripts/spec_drift.py`) compares
  Venice's upstream OpenAPI spec with the vendored copy and opens a
  `spec-drift` issue when they differ.
- `tests/test_spec_coverage.py` ties every operation in the vendored spec to the
  client method that calls it, executing each one (async and sync) against a
  mock and checking the method and path, so a spec change can't silently leave
  an operation unwrapped.

## [0.9.0] — 2026-11-15

`wait_for_completion()` now succeeds for every video and audio model family.
Additive: two new response fields, no renames or removals.

### Changed

- **`video.retrieve()` / `audio.retrieve()` now succeed when Venice answers the
  final poll with the finished file** (BACKLOG #17). Direct-bytes video models
  (e.g. `seedance-2-0-mini-enhanced-reference-to-video`) and some queued audio
  models (e.g. `elevenlabs-tts-*`) send the MP4 / audio itself instead of a
  JSON status once the job completes. Since 0.8.0 that raised
  `VeniceUnexpectedContentTypeError`; now the result is
  `status="COMPLETED"` with the bytes on the new `VideoRetrieveResponse.video` /
  `AudioRetrieveResponse.audio` field (plus `content_type`), so
  `wait_for_completion()` returns normally for every model family. Media is
  recognized by its `video/*` / `audio/*` / `application/octet-stream` content
  type or by its container signature (so a mislabeled body works too); a
  non-JSON text body (CDN page) still raises. Code that caught the 0.8.0 error
  and fell back to `retrieve_binary()` / `download()` keeps working, but that
  branch no longer triggers for these models. The bytes fields are excluded
  from `repr()`.

### Development

- Develop only in a project `.venv`, never the system Python (#18). On a
  shared host a system-wide editable install can break services that import
  `veniceresch`; the test suite now refuses to run on a distro system
  interpreter outside CI.
- `ruff` and `mypy` are pinned to a minor in the `dev` extras
  (`ruff>=0.17.5,<0.18`, `mypy>=2.4,<2.5`); bump them deliberately.
- The live integration workflow prints the output of passing tests (`-rP`).

## [0.8.0] — 2026-11-15

Image edit ergonomics and typed model metadata, plus a fix for non-JSON 2xx
bodies. All changes are backward-compatible: no renames or removals; the
binary image methods now return a `bytes` subclass.

### Added

- **Image response headers on `.metadata`** (#13). The binary image methods
  (`generate_binary`, `edit`, `multi_edit`, `upscale`, `background_remove`)
  now return `ImageBytes`, a `bytes` subclass carrying an
  `ImageResponseMetadata` on `.metadata`: `is_blurred`,
  `is_content_violation`, `content_violation_count`, `enhanced_prompt`
  (URL-decoded), `model_id`, `model_name`, `balance_remaining`, the
  deprecation headers, `content_type`, and every `x-venice-*` header raw on
  `headers`. `image.generate()` (JSON) exposes the same `.metadata` on
  `GenerateImageResponse`. Code that treats the result as `bytes` keeps
  working unchanged.
- **Named parameters on `image.edit()` / `image.multi_edit()`** (#12) for every
  field of `EditImageRequest` / `MultiEditImageRequest`: `aspect_ratio`,
  `resolution`, `output_format`, `safe_mode`, `enhance_prompt`,
  `disable_prompt_optimization_thinking`, `transparent_background`,
  `anon_user_id`, plus `quality` on multi-edit. Previously these were only
  reachable through untyped `**extra` (which still works). Note `safe_mode`
  defaults to true on Venice's side, so NSFW edits come back blurred unless you
  pass `safe_mode=False`.
- **`multi_edit(model=...)`** as an alias for `model_id=`, matching `edit`.
  Passing both raises `ValueError`.

- **Public types for typed model metadata** (#9). `veniceresch.types` now
  exports `ModelSpec`, `ModelCapabilities`, `ModelType` (the model kind:
  `text`, `image`, `tts`, …) and `VideoModelType` (`text-to-video` /
  `image-to-video` / `video`), plus semantic aliases for every
  `model_spec.constraints` / `.pricing` variant that `ModelList.parsed_data()`
  can return: `TextModelConstraints`, `ImageModelConstraints`,
  `VideoModelConstraints`, `InpaintModelConstraints`, `TextModelPricing`,
  `ImageModelPricing`, `TtsModelPricing`, `AsrModelPricing`,
  `InpaintModelPricing`, `MusicGenerationPricing`, `MusicPerSecondPricing`,
  `DurationTierPricing`, `PerThousandCharactersPricing`, and the unions
  `ModelConstraints` / `ModelPricing`. Use these for `isinstance` narrowing
  instead of the numbered `_generated` classes (`Constraints1`, `Pricing4`,
  `Type99`), whose names are positional and can shift on a spec regen. A unit
  test pins each alias to its fields so a reshuffle fails CI. Note: the
  generated class called `ModelType` is the *video* enum; the public
  `ModelType` is the model kind.

### Changed

- `image.multi_edit()`'s `model_id` is now optional, as in the spec (Venice
  defaults to `firered-image-edit`). The docstring's "up to 3 images" is
  replaced by a pointer to the model's `capabilities.maxInputImages`.

### Fixed

- **JSON methods no longer leak a raw `UnicodeDecodeError` / `JSONDecodeError`
  on a 2xx body that isn't JSON** (#10). Venice's direct-bytes video models
  answer `/video/retrieve` with the finished MP4 once a job completes, so
  `video.retrieve()`, and with it `video.wait_for_completion()`, crashed with a
  cryptic `'utf-32-be' codec can't decode` error at completion. Every JSON
  helper (`_request_json`, `_request_any`, and `voice_changer.retrieve`'s
  JSON branch) now raises `VeniceUnexpectedContentTypeError` with
  `status_code`, `content_type` and a readable `error_body` (truncated text,
  or `"<N bytes of video/mp4>"` for binary). The raw bytes stay on
  `exc.response.content`. Valid JSON under an unusual or missing
  `Content-Type` still parses. For direct-bytes video use
  `video.download(...)`, which handles both model families.

## [0.7.0] — 2026-11-09

Synced to Venice API spec `20261108` (was `20260617`). Coverage: all 49 live
paths. Two endpoints Venice retired are kept as deprecated stubs and will be
removed in 1.0.

### Added

- **`billing.usage_history()` / `iter_usage_history()` / `usage_history_csv()`**
  for `GET /billing/usage-history`, the cursor-paginated replacement for
  `/billing/usage`. The first page takes `currency`, `start_timestamp`
  (inclusive), `end_timestamp` (exclusive) and `page_size` (10-1000);
  continuations send only `cursor=page.nextCursor` (combining a cursor with
  filters raises `ValueError` before the request). Timestamps accept ISO 8601
  strings or timezone-aware `datetime`s (rendered as UTC with `Z`; naive
  datetimes are rejected). `iter_usage_history` follows `nextCursor` until it
  is `None`. `usage_history_csv` returns a `BillingUsageHistoryCsvPage`
  (`content`, `next_cursor` from the `x-next-cursor` header, `filename`).
- **`client.audio.voice_changer`** — speech-to-speech conversion over
  `/audio/voice-changer/{queue,quote,retrieve,complete}`, plus
  `wait_for_completion`. `queue` takes exactly one of `file=` (multipart) or
  `audio_url=` (JSON). `retrieve` folds Venice's dual response (JSON while
  processing, audio bytes when done) into one `VoiceChangerRetrieveResponse`
  with the bytes on `.audio` and the `x-venice-*` headers parsed into fields.
- **`client.decisions.create()`** (beta) for `POST /decisions`: evaluate a
  `state` against typed `noul` / `choice` / `score` questions and get one
  structured answer per key (`DecisionResponse`). `/systemone` is an upstream
  alias and is not wrapped separately.
- **New exceptions:** `VenicePermissionError` (403 — Venice now lists this on
  every authenticated route for IP-restricted keys), `VeniceConflictError`
  (409 — e.g. `video.complete` before the media is ready) and
  `VeniceGoneError` (410, with `.sunset`, `.deprecation` and `.link` from the
  response headers). All subclass `VeniceAPIError`; these statuses previously
  raised the bare base class.
- **`VeniceContentViolationError.recommended_model` / `.retryable`** from the
  new image content-violation body.
- **API key access controls:** `limit_period` (`EPOCH` / `MONTH` /
  `LIFETIME`), `model_privacy` (`ALL` / `PRIVATE_TEXT` / `PRIVATE_ONLY`) and
  `ip_allowlist` on `api_keys.create`, `update` and `generate_web3_key`. These
  methods take no `**extra`, so the fields were previously unreachable;
  `limitPeriod` had been in the spec since June. On `update`, `ip_allowlist=[]`
  is sent so it clears the list.
- **`image.generate` / `generate_binary`:** first-class `transparent_background`,
  `enhance_prompt`, `disable_prompt_optimization_thinking`, `anon_user_id` and
  `style_references`. Each reference is an image input (bytes, path, file-like
  object, base64 string or URL — encoded like other image inputs), or a
  mapping `{"image": ..., "strength": ...}`.
- **`image.upscale(creativity=...)`** (0-0.02), which replaces Venice's removed
  `enhance*` / `replication` fields.
- **`image.background_remove`** now accepts `anon_user_id` and `**extra`.
- Regenerated `_generated.py`: new request/response schemas, e.g. the
  `bundledCredits` / `earnedCredits` balances, the `decision` model type, and
  Topaz video constraints on `ModelResponse`.

### Changed

- **`video.queue(prompt=...)` is now optional**, for enhancement models that
  take a `video_url` and no prompt.
- **`model` is now optional** on `video.retrieve`, `retrieve_binary`,
  `download`, `complete` and `wait_for_completion`; Venice resolves the job
  from `queue_id`.

### Deprecated (removed in 1.0)

- **`billing.usage()` / `billing.iter_usage()`.** Venice sunset `/billing/usage`
  on 2026-09-16 and it now answers 410. The methods keep their signatures, emit
  a `DeprecationWarning` (and a type-checker warning via `@deprecated`), and
  raise `VeniceGoneError` without making a network call. Use
  `usage_history()` / `iter_usage_history()`.
- **`video.transcribe()`.** Venice retired `/video/transcriptions` (410). It
  now raises `VeniceGoneError` locally. For video analysis, use `chat.create`
  with a `video_url` content part.
- **`image.upscale(enhance=...)`.** It is still forwarded, but now emits a
  `DeprecationWarning`; use `creativity=`.
- `BillingUsageResponse` and `VideoTranscriptionResponse` stay importable from
  `veniceresch.types` as hand-authored compatibility models.

## [0.6.2] — 2026-07-04

### Added

- **Image generation now exposes all current Venice text-to-image parameters as
  first-class kwargs.** `image.generate` and `image.generate_binary` now list the
  current `/image/generate` request fields explicitly, including
  `aspect_ratio`, `resolution`, `quality`, and `enable_web_search`, while still
  accepting `**extra` for future API additions.
- **Typed model metadata now includes nested image constraints and pricing.**
  `models.list(type="image").parsed_data()` now validates complete model
  records so `model_spec.constraints` and `model_spec.pricing` expose supported
  aspect ratios, resolutions, quality tiers, defaults, and price matrices as
  typed nested objects. Incomplete records still fall back to the previous
  drift-tolerant construction path.

## [0.6.1] — 2026-06-29

### Added

- **`VeniceJobFailedError` base exception.** `VeniceAudioFailedError` and
  `VeniceVideoFailedError` (raised by `wait_for_completion(raise_on_failed=True)`)
  now share a common `VeniceJobFailedError` base, so callers can catch both
  audio and video job failures with one `except`. The two named classes and
  their attributes (`queue_id`, `status`, `result`) are unchanged. Internally,
  the duplicated failure-status set, the `is_processing` / `is_failure_status`
  predicates, and the error body now live once in `resources/_polling.py`
  instead of being copied between the audio and video resources.

### Fixed

- **Async uploads / image encodes no longer block the event loop on file reads.**
  The 0.6.0 file-like upload support streamed a synchronous file handle into
  httpx's async multipart encoder, which iterates it with blocking `.read()`
  calls *inside* the request coroutine — so a large upload to `/audio/voices`,
  `/audio/transcriptions`, or `/augment/text-parser` stalled every other
  coroutine for the whole request. Likewise the image base64 endpoints
  (`edit` / `multi_edit` / `upscale` / `background_remove`) did the path read +
  base64 on the loop. The async surfaces now offload the blocking read (and, for
  images, the base64) to a worker thread via `asyncio.to_thread` (new
  `async_open_upload` helper in `resources/_uploads.py` and `_encode_image_async`
  in `resources/image.py`). The async path trades streaming for a buffered read
  to keep the loop free; the wire output is byte-identical. Sync surfaces are
  unchanged, and `bytes` inputs stay zero-copy on both.
- **Binary content-type guard no longer rejects real media or expected text.**
  The 0.6.0 guard raised `VeniceUnexpectedContentTypeError` for *any* textual
  2xx body on a binary request, which over-rejected two legitimate cases:
  `video.download()` of a presigned/CDN URL (object stores routinely serve real
  media as `text/plain` when no `Content-Type` metadata is set) and
  `augment.parse_text` (locked to `text/plain` only). The guard now honors the
  request's `Accept` header — a body whose content type the caller explicitly
  asked for is not "unexpected" and passes through (with `*/*` and `type/*`
  wildcard support). `video.download()` fetches presigned URLs as opaque
  downloads that skip the guard entirely (a presigned URL is an object-store
  handle, not a Venice API surface). Genuine error pages on binary endpoints
  (a `text/html` body where only media was requested) still fail loudly, so the
  original silent-corruption protection is intact. The single-consumer
  `allowed_content_types` parameter on the internal `_request_bytes` helper is
  removed in favor of the `Accept`-header rule.
- **`wait_for_completion`'s in-progress check is now case-insensitive.**
  `video.wait_for_completion` / `audio.wait_for_completion` (async and sync)
  compared the poll status against an exact-match uppercase `"PROCESSING"`, so a
  `"processing"` / `"Processing"` variant looked terminal and could end the wait
  mid-job (the caller then downloaded an unfinished asset). The in-progress
  comparison is now case-insensitive, matching the already case-insensitive
  failure check in the same method. The set of statuses treated as *terminal* is
  unchanged ("anything not processing"), so tolerance of unknown terminal
  statuses is preserved.

## [0.6.0] — 2026-06-29

### Added

- **File-like inputs for upload endpoints.** The multipart upload methods
  (`audio.transcribe`, `audio.create_cloned_voice`, `augment.parse`,
  `augment.parse_text`) and the base64 image methods (`image.edit`,
  `image.multi_edit`, `image.upscale`, `image.background_remove`) now accept a
  binary file-like object (anything with `.read()`, e.g. an open `"rb"` handle,
  `io.BytesIO`, or a framework `UploadedFile`) in addition to the existing
  `bytes` / `str` path / `pathlib.Path` forms. For the multipart endpoints,
  paths and file-like objects are now **streamed** to the server via httpx
  instead of read fully into memory first (`Path.read_bytes()`); a
  caller-supplied handle is streamed and left open (the caller owns its
  lifecycle), while a path the SDK opens is closed once the request completes.
  The image endpoints still buffer in full because they send base64 in a JSON
  body, which has no streaming path — pass an `https://` URL to skip uploading
  large local files. A new shared `resources/_uploads.open_upload` helper backs
  the multipart paths, removing the duplicated per-resource file-tuple builders.
- **Opt-in failure raising for `wait_for_completion`.** `video.wait_for_completion`
  and `audio.wait_for_completion` (async and sync) gained a
  `raise_on_failed: bool = False` parameter. The default is unchanged — the
  helper still returns the final retrieve response for *any* non-PROCESSING
  status, preserving tolerance of undocumented terminal statuses. With
  `raise_on_failed=True` a known failure status (case-insensitive `FAILED` /
  `CANCELLED` / `CANCELED` / `ERROR`) instead raises the new
  `VeniceVideoFailedError` / `VeniceAudioFailedError` (the final response is on
  the error's `.result`); success and any other unknown-but-non-PROCESSING
  status still return normally. The two new error classes are exported from the
  package root. Venice does not document failure status strings for the
  queue/retrieve endpoints, so the failure set is curated rather than derived
  from a success allow-list, keeping unknown terminal statuses non-fatal.

### Fixed

- **Binary endpoints now reject *all* unexpected textual 2xx bodies, not just
  JSON.** `_guard_binary_content_type` previously only tripped on an exact
  `application/json` content type, so a 2xx `text/html` / `text/plain` /
  `application/xml` body (a CDN error page, an auth-proxy interstitial, a
  presigned-URL error) was returned verbatim as "media bytes" — the same silent
  corruption the guard exists to prevent. Such textual bodies now raise
  `VeniceUnexpectedContentTypeError`; genuine media (`video/mp4`, `image/png`,
  `audio/mpeg`, `application/octet-stream`, …) and untyped/empty responses are
  unchanged. Endpoints that legitimately return text (`augment.parse_text`,
  which expects `text/plain`) opt in via a new internal `allowed_content_types`
  allow-list. Covers both async and sync paths.
- **SSE parser now joins multi-line `data:` events before decoding.** Per the
  SSE spec a single event may carry multiple `data:` lines that must be joined
  with `\n` and decoded once; `_parse_event` previously returned on the *first*
  `data:` line, so a spec-compliant multi-`data:` event would decode only its
  first fragment (and typically raise `json.JSONDecodeError` mid-stream on the
  partial JSON). It now accumulates every `data:` line in the block, joins with
  `\n`, and `json.loads` once. A `data:` line equal to `[DONE]` stops iteration
  regardless of position. No behavior change for Venice's current single-line
  chunks. Covers both async and sync paths.

## [0.5.4] — 2026-06-21

### Fixed

- **`__version__` and the `User-Agent` header now report the real version.**
  The version was duplicated in `pyproject.toml` and a hand-bumped
  `src/veniceresch/_version.py`; the latter was missed in the 0.5.3 release, so
  installs of 0.5.3 reported `veniceresch.__version__ == "0.5.2"` and sent
  `User-Agent: veniceresch-python/0.5.2`. `_version.py` now derives the version
  from the installed package metadata (`importlib.metadata`), making
  `pyproject.toml` the single source of truth so it can't drift again.

## [0.5.3] — 2026-06-21

### Added

- **`video.download(model, queue_id, download_url=...)`** (sync + async) — new
  optional `download_url` parameter. VPS-backed `-private` models do not expose
  the media URL on `/video/retrieve` at all; the only handle is the
  `download_url` on the `video.queue()` submit response
  (`VideoQueueResponse.download_url`). Passing it makes `download()` fetch the
  media directly (presigned URL, auth stripped) and skip `/video/retrieve`
  entirely, so `download()` now cleanly covers every model family without
  callers reaching into the private `_request_bytes`. (#8)

### Fixed

- **Corrected the `VideoRetrieveResponse` docstring** (and the `video` module /
  `retrieve_binary` docstrings) which wrongly claimed VPS-backed models populate
  `download_url` on `/video/retrieve` completion. They do not — that endpoint is
  status-polling only; the media URL lives on the `video.queue()` submit
  response. (#7)

## [0.5.2] — 2026-06-20

### Fixed

- **`video.retrieve_binary` no longer returns JSON as bogus "MP4 bytes".**
  VPS-backed video models (the `-private` grok models) answer `/video/retrieve`
  with a JSON status object even when `Accept: video/mp4` is sent. The binary
  helpers previously returned that body verbatim, so a completed job yielded an
  ~81-byte JSON blob written to disk as an unplayable `.mp4` with no error.
  `_request_bytes` now inspects the response `Content-Type` and raises the new
  `VeniceUnexpectedContentTypeError` when a binary request gets a JSON body
  (the parsed JSON is on `error_body`, the offending type on `content_type`).
  This guard protects every binary endpoint (image/audio too), not just video.

### Added

- **`video.download(model, queue_id)`** (sync + async) — returns the MP4 bytes
  for a completed video for *both* model families. It calls `retrieve_binary`
  (one request for direct-bytes models) and, when that surfaces a VPS-backed
  JSON body, reads the `download_url` from it and GETs the media directly
  (with auth stripped, since those URLs are presigned). Prefer it over
  `retrieve_binary` unless you know you have a direct-bytes model.
- `VeniceUnexpectedContentTypeError` exported from the package root.
- `download_url` is now a declared field on `VideoRetrieveResponse`.

### Internal

- `_request_bytes` gained a `no_auth` passthrough (used by `download` to fetch
  presigned CDN URLs without the Venice bearer).
- Bumped `_version.__version__` to match `pyproject` (it had drifted to 0.5.0).

## [0.5.1] — 2026-06-18

### Packaging

- First release published to **public PyPI** as `veniceresch` — downstream
  projects can now depend on a version range (e.g. `veniceresch>=0.5,<1.0`)
  instead of a pinned git commit. No code or API changes from 0.5.0.
- Added `.github/workflows/release.yml`: on every `vX.Y.Z` tag it verifies
  the tag matches `project.version`, builds the sdist + wheel, runs
  `twine check`, and publishes via PyPI Trusted Publishing (OIDC) — no API
  token stored in the repo.
- Added `build` + `twine` to the `dev` extra for local release dry-runs.

## [0.5.0] — 2026-06-17

### Added

- Synced to Venice OpenAPI spec `20260617` (was `20260418`). Endpoint
  coverage: **41 → 44 paths**.
- `client.crypto.*` — JSON-RPC proxy. `networks()` lists supported network
  slugs (`GET /crypto/rpc/networks`, public/no-auth); `rpc(network, request,
  siwx_header=…, idempotency_key=…)` proxies a single JSON-RPC 2.0 object or
  a batch list of up to 100 (`POST /crypto/rpc/{network}`). Return mirrors
  the request shape — `dict` for single, `list` for batch. Per-request
  JSON-RPC errors come back as HTTP 200 items, not exceptions. New
  `CryptoRpcNetworksResponse` type.
- `client.audio.create_cloned_voice(file=…, model=…, siwx_header=…)` —
  voice cloning (`POST /audio/voices`, multipart). Returns a `vv_<id>`
  handle (`ClonedVoiceResponse`) to reuse as the `voice` argument of
  `create_speech` with the same model.
- `VenicePayloadTooLargeError` (413) and `VeniceProviderContentPolicyError`
  (422, detected by `error.type == "provider_content_policy"`; carries
  `.recommended_model` and `.credits_refunded`) — new exceptions. The latter
  is distinct from `VeniceContentViolationError` (Venice's own safety layer,
  keyed on `suggested_prompt`).
- New endpoints accept the canonical `SIGN-IN-WITH-X` wallet-auth header
  (x402). The existing `client.x402.*` methods keep the still-accepted
  legacy `X-Sign-In-With-X` header.
- Internal `no_auth=True` kwarg added to the client's `_request_any` helper
  (already on `_request_json`) — needed for the public/wallet crypto routes.

## [0.4.0] — 2026-04-21

### Added

- `client.api_keys.*` — `list`, `get(id)`, `create`, `update`, `delete`,
  `rate_limits`, `rate_limits_log`, `generate_web3_key_challenge`,
  `generate_web3_key`. Bearer-auth endpoints require an **admin**-scope
  key; the two `generate_web3_key` methods skip auth (Venice's swagger
  marks them `security: []`). Body / query keys follow the existing
  snake_case → camelCase convention (`api_key_type → apiKeyType`,
  `consumption_limit → consumptionLimit`, `expires_at → expiresAt`).
- `client.x402.*` — `balance(wallet_address, siwx_header=…)`,
  `top_up(payment_header=…)`, `transactions(wallet_address, siwx_header=…,
  limit, offset)`. Wallet-signed payloads (SIWE / x402) are passed in as
  plain strings and forwarded verbatim; this SDK doesn't bundle a wallet
  signer.
- `VeniceX402PaymentRequiredError` — new exception surfaced when a 402
  response carries the x402 discovery payload (`x402Version` + `accepts`).
  Calling `client.x402.top_up()` without a payment header raises this so
  callers can read `.accepts` to pick a payment option and retry with
  `top_up(payment_header=…)`. Non-x402 402 responses still raise
  `VeniceInsufficientBalanceError`.
- New public response types in `veniceresch.types`:
  `ApiKeyListResponse`, `ApiKeyDetailResponse`, `ApiKeyCreateResponse`,
  `ApiKeyUpdateResponse`, `ApiKeyDeleteResponse`,
  `ApiKeyRateLimitsResponse`, `ApiKeyRateLimitLogsResponse`,
  `Web3KeyChallengeResponse`, `Web3KeyCreateResponse`,
  `X402BalanceResponse`, `X402TopUpResponse`, `X402TransactionsResponse`.
- Endpoint coverage: 33 of 41 paths → **41 of 41**. Full parity with the
  current Venice OpenAPI spec.
- Internal `no_auth=True` kwarg on the client's `_request_json` / `_send`
  helpers — strips the default `Authorization: Bearer …` header when a
  route uses another auth scheme.
- Auto-paginating `iter_*` helpers for the four Venice list endpoints
  that previously required driving `limit`/`offset` or `page`/`pageSize`
  loops by hand: `client.x402.iter_transactions`,
  `client.characters.iter_list`, `client.characters.iter_reviews`, and
  `client.billing.iter_usage`. Each returns an
  `AsyncPaginator[dict, ResponseT]` (sync: `Paginator[...]`); iterating
  it yields one record at a time across page boundaries, and
  `.iter_pages()` yields the raw response per page. Iteration is lazy —
  no HTTP call fires before `async for` / `for` starts. End-of-data is
  detected per endpoint: `hasMore=False` for x402, `page >= totalPages`
  for billing.usage and characters.reviews, and "short page" for
  characters.list (which has no pagination envelope).
  `api_keys.rate_limits_log` has no `iter_*` counterpart — Venice's
  swagger fixes it at the last 50 entries with no pagination params.
  The existing single-page methods (`transactions`, `list`, `reviews`,
  `usage`) are unchanged; `iter_*` is strictly additive.
- `veniceresch.pagination.AsyncPaginator` and
  `veniceresch.pagination.Paginator` — new generic classes, also
  re-exported from top-level as `from veniceresch import
  AsyncPaginator, Paginator` for use in caller type hints.
- `ModelList.parsed_data()` — convenience method returning
  ``.data`` elements as typed :class:`ModelResponse` objects via
  ``model_construct`` (drift-tolerant; unknown fields land on
  ``.model_extra``). The raw ``.data`` field is unchanged; this is
  purely additive opt-in for typed attribute access.

## [0.3.0] — 2026-04-21

### Added

- `client.augment.*` — `scrape`, `search`, `parse`, `parse_text`. The
  parser is split into two methods mirroring the
  `image.generate` / `image.generate_binary` pattern: `parse()` returns
  a typed `TextParserResponse` (`{text, tokens}`) from the JSON form,
  `parse_text()` returns a plain `str` (multipart upload forced to
  `response_format=text`, `Accept: text/plain`).
- `client.characters.*` — `list`, `get(slug)`, `reviews(slug)`. Query
  params accept snake_case and translate to the camelCase Venice
  expects (`is_adult → isAdult`, `sort_by → sortBy`, `page_size →
  pageSize`, etc.) — same convention as `model_id → modelId` for image
  multi-edit. Boolean filters (`is_adult` / `is_pro` / `is_web_enabled`)
  are serialized as the string enum Venice requires (`"true"` /
  `"false"`).
- `client.responses.stream(...)` and
  `client.responses.create(..., stream=True)` — SSE streaming for the
  Responses API. Same await-then-`async for` contract as
  `client.chat.stream`. New public type
  `veniceresch.types.ResponsesChunk` (tolerant — Venice's swagger
  documents SSE support but doesn't define a per-chunk schema, so
  unknown fields land on `.model_extra`).
- `client.images.generate(...)` — drop-in alias for
  `openai.images.generate`. Hits Venice's `/images/generations`
  OpenAI-compatible endpoint. Coexists with the existing
  `client.image.*` (singular) namespace, which stays the primary
  Venice-native image surface. New public type
  `veniceresch.types.OpenAIImageResponse`. The generated
  `SimpleGenerateImageRequest` is re-exported from
  `veniceresch.types` for callers that want the typed request form.
- New public response types in `veniceresch.types`:
  `TextParserResponse`, `CharacterListResponse`, `CharacterDetailResponse`,
  `CharacterReviewsResponse`, `ResponsesChunk`, `OpenAIImageResponse`.
  Plus re-exports of the generated request/response types
  `WebScrapeRequest`, `WebScrapeResponse`, `WebSearchRequest`,
  `WebSearchResponse`, `SimpleGenerateImageRequest`.
- Endpoint coverage: 26 of 41 paths → 33 of 41 paths.
- Tighter return types for video and audio queue/retrieve endpoints.
  `client.video.queue/retrieve/quote/complete/transcribe` and
  `client.audio.queue/retrieve/quote/complete/transcribe` now return
  typed Pydantic models (`VideoQueueResponse`, `VideoRetrieveResponse`,
  `AudioQueueResponse`, `AudioTranscriptionResponse`, etc.) instead of
  `dict[str, Any]`. Attribute access on `.queue_id`, `.status`,
  `.text`, `.transcript`, etc. `wait_for_completion` returns
  `VideoRetrieveResponse` / `AudioRetrieveResponse`.
- `chat.create` / `chat.stream` signature promotes the common
  OpenAI-compatible fields to named kwargs for IDE autocomplete:
  `temperature`, `top_p`, `n`, `stop`, `max_tokens`,
  `frequency_penalty`, `presence_penalty`, `seed`, `tools`,
  `tool_choice`, `response_format`, `logprobs`. All previously worked
  via `**extra`; behavior is unchanged for existing callers. Less
  common Venice-specific fields (`min_p`, `repetition_penalty`,
  `reasoning_effort`, `prompt_cache_key`, etc.) still flow through
  `**extra`.

### Changed (breaking)

- `client.video.queue`, `client.video.retrieve`, `client.video.quote`,
  `client.video.complete`, `client.video.transcribe`,
  `client.video.wait_for_completion`, and every `client.audio.*`
  counterpart now return Pydantic models rather than `dict[str, Any]`.
  Callers that did `result["queue_id"]` / `result.get("status")` must
  switch to `result.queue_id` / `result.status`. Unknown fields still
  land on `.model_extra` via ``extra="allow"``.

## [0.2.0] — 2026-04-20

### Added

- Resource methods return typed Pydantic models instead of raw dicts.
  `chat.create` → `ChatCompletionResponse`, `chat.stream` events →
  `ChatCompletionChunk`, `responses.create` → `ResponsesResponse`,
  `models.list` → `ModelList`, `billing.balance` → `BillingBalanceResponse`,
  etc. All inherit from a `VeniceBaseModel` with
  `ConfigDict(extra="allow")`, so unknown fields Venice adds later don't
  raise — they land on `.model_extra`. Attribute access everywhere:
  `response.choices[0]` instead of `response["choices"][0]`. Closes #4.
- `src/veniceresch/types.py` re-exports the generated and hand-authored
  response classes as the public types surface.
- `src/veniceresch/_base_model.VeniceBaseModel` — shared base for every
  Pydantic model. Generated classes inherit it via
  `datamodel-codegen --base-class`. `scripts/regen_types.sh` also strips
  the per-class `extra="forbid"` overrides that datamodel-codegen emits
  for schemas with `additionalProperties: false` in the swagger.
- `client.chat.completions.create(...)` / `.stream(...)` — OpenAI-compatible
  namespace alias. `client.chat.create(...)` still works; both spellings
  delegate to the same underlying request. Closes #2.
- `client.responses.create(...)` — Venice's ``/responses`` endpoint
  (OpenAI-style Responses API) now has its own top-level namespace, matching
  the `openai` Python SDK's shape. Closes #5.
- `client.chat.create(stream=True)` now returns an async iterator of
  decoded SSE events. Replaces the old `ValueError`. Same shape as the
  OpenAI Python SDK. Closes #3.
- `VeniceConnectionError` and `VeniceTimeoutError` — transport-level failures
  (DNS, TLS, connection reset, timeouts) are now wrapped and raised as
  subclasses of `VeniceError`. The underlying `httpx` exception is preserved
  on `__cause__`. Wrapping covers every `httpx` call site: both `_send`
  paths, both `_request_stream` paths, and mid-iteration drops inside
  `chat.stream` (sync + async). Closes #1.

### Changed (breaking)

- Resource methods return Pydantic models, not dicts. Callers that did
  `response["id"]` must switch to `response.id`. Nested list/dict values
  (e.g. `choices`, `messages[0]["content"]`) are still plain dicts for
  drift tolerance — parse to a typed form explicitly when you need it
  (`ModelResponse.model_validate(result.data[0])`). Part of #4.
- `client.chat.stream(...)` is now an `async def` returning an async
  iterator. Callers must `await` it before `async for` — `stream =
  await client.chat.stream(...); async for e in stream: ...`. This unifies
  the contract with `create(stream=True)`. Sync `chat.stream(...)` is
  unaffected. Part of #3.
- `chat.create(stream=True)` no longer raises `ValueError`. Callers that
  caught that error to fall back to `.stream(...)` can delete the
  fallback.
- `client.chat.create_response(...)` is gone. Call
  `client.responses.create(...)` instead — same kwargs, same response
  type (`ResponsesResponse`). Part of #5.
- Code that previously caught `httpx.ConnectError`, `httpx.ReadTimeout`, or
  other `httpx.*` transport exceptions will stop catching them. Replace
  `except httpx.ConnectError` with `except VeniceConnectionError` (and
  `httpx.TimeoutException` with `VeniceTimeoutError`). No `httpx` imports
  are needed at call sites anymore.

## [0.1.0] — 2026-04-19

Initial release.

### Added

- `AsyncVeniceClient` and `VeniceClient` with API-key auth, base URL override,
  timeout config, and injectable `httpx.Client` / `httpx.AsyncClient`.
- Typed exception hierarchy: `VeniceAPIError`, `VeniceAuthError`,
  `VeniceInsufficientBalanceError`, `VeniceValidationError`,
  `VeniceNotFoundError`, `VeniceRateLimitError`, `VeniceServerError`,
  `VeniceContentViolationError` (detected by body shape, not status).
- Resources covering 26 endpoints across chat, image, video, audio, models,
  embeddings, and billing. Specifically:
  - **Chat**: `client.chat.create`, `client.chat.stream` (SSE),
    `client.chat.create_response` (`/responses`). `venice_parameters`
    pass-through.
  - **Image**: `generate` / `generate_binary`, `edit`, `multi_edit`,
    `upscale`, `background_remove`, `list_styles`.
  - **Video**: `queue`, `retrieve`, `retrieve_binary`, `quote`, `complete`,
    `transcribe`, plus `wait_for_completion` polling helper. Raises
    `VeniceVideoTimeoutError` on deadline.
  - **Audio**: `create_speech` (TTS), `transcribe` (multipart upload),
    queue/retrieve/complete flow mirroring video, `wait_for_completion`.
  - **Models**: `list`, `list_traits`, `compatibility_mapping`.
  - **Embeddings**: `create`.
  - **Billing**: `balance`, `usage`, `usage_analytics`.
- Auto-generated Pydantic v2 models from Venice's OpenAPI spec
  (`src/veniceresch/_generated.py`, 189 models). Regenerate with
  `bash scripts/regen_types.sh`.
- Integration smoke suite (`tests/integration/`) gated on `VENICE_API_KEY`.
- `mypy --strict` clean, `ruff` clean, 97 unit tests.

### Not yet covered

- `/images/generations` (OpenAI alias — redundant with `/image/generate`)
- `/augment/scrape`, `/augment/search`, `/augment/text-parser`
- `/characters/*`
- `/api_keys/*`, `/x402/*` — out of scope
