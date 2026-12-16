"""Public response types.

Two kinds of types live here:

1. **Hand-authored response shapes** for endpoints where the Venice OpenAPI
   spec defines the response inline (i.e. no named schema), so the
   generator can't emit a top-level class. Those are written out here as
   subclasses of :class:`VeniceBaseModel` so they inherit ``extra=allow``.

2. **Re-exports** of generated classes from :mod:`veniceresch._generated`
   that resource methods return — so callers can
   ``from veniceresch.types import BillingBalanceResponse`` without
   reaching into the generated module.

All models tolerate unknown fields via the shared base class — Venice adds
fields to responses frequently; new fields won't raise
``ValidationError``, they'll just be stored on ``__pydantic_extra__``.
"""

from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, PrivateAttr, ValidationError
from typing_extensions import Self

from veniceresch._base_model import VeniceBaseModel
from veniceresch._generated import (
    BillingBalanceResponse,
    BillingUsageAnalyticsResponse,
    BillingUsageHistoryResponse,
    Capabilities,
    Capabilities1,
    Constraints,
    Constraints1,
    Constraints2,
    Constraints3,
    ModelCompatibilitySchema,
    ModelResponse,
    ModelSpec,
    ModelTraitSchema,
    Pricing,
    Pricing1,
    Pricing2,
    Pricing3,
    Pricing4,
    Pricing5,
    Pricing6,
    Pricing7,
    Pricing8,
    ResponsesResponse,
    Settings,
    SimpleGenerateImageRequest,
    WebScrapeRequest,
    WebScrapeResponse,
    WebSearchRequest,
    WebSearchResponse,
)
from veniceresch._generated import ModelType as _VideoModelType
from veniceresch._generated import Type102 as _ModelKind

# Rationale for the hand-written wrappers below:
#
# The list-wrapper endpoints (/models, /models/traits, /image/styles, etc.)
# aren't described by a named response schema in Venice's swagger, so
# datamodel-codegen can't emit a class for them. We define them here.
#
# Inside the wrappers, the ``data`` fields are deliberately typed as ``list``
# or ``dict`` of ``Any`` — NOT as the strict generated schemas (``ModelResponse``,
# ``ModelTraitSchema``, etc.). Pydantic validates recursively, so nesting a
# strict schema inside a tolerant wrapper reintroduces the fragility we're
# trying to avoid — a single unexpected field on a nested model would raise
# ``ValidationError`` and break the whole response. Callers who need the
# nested strict shape can still parse any element: ``ModelResponse.model_validate(item)``.

# ---- chat ----------------------------------------------------------------


class ChatCompletionResponse(VeniceBaseModel):
    """Non-streaming response from ``POST /chat/completions``.

    Swagger describes this inline; fields here are the stable OpenAI-shaped
    ones. Venice-specific extras (e.g. ``venice_parameters`` echoes,
    reasoning blocks) pass through via ``extra="allow"``.
    """

    id: str | None = None
    object: str | None = None
    created: int | None = None
    model: str | None = None
    choices: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, Any] | None = None


class ChatCompletionChunk(VeniceBaseModel):
    """Single SSE event from ``POST /chat/completions`` with ``stream=true``.

    Each ``choice`` has a ``delta`` (OpenAI shape). Tool-call deltas and
    Venice-specific fields pass through unchanged.
    """

    id: str | None = None
    object: str | None = None
    created: int | None = None
    model: str | None = None
    choices: list[dict[str, Any]] = Field(default_factory=list)


# ---- responses -----------------------------------------------------------


class ResponsesChunk(VeniceBaseModel):
    """Single SSE event from ``POST /responses`` with ``stream=true``.

    Venice's swagger documents SSE support on this endpoint but does not
    define a per-chunk schema. The fields below are the stable identifier
    fields from the non-streaming :class:`ResponsesResponse`; everything
    else (deltas, per-block events, ``output_index``, ``sequence_number``,
    …) lands on ``.model_extra`` via ``extra="allow"``. Access unknown
    fields with ``chunk.model_extra`` or ``chunk.model_dump()``.
    """

    id: str | None = None
    object: str | None = None
    created_at: int | None = None
    model: str | None = None


# ---- models --------------------------------------------------------------


# Public names for the typed model metadata ``ModelList.parsed_data()`` returns.
#
# datamodel-code-generator names the anonymous ``anyOf`` members of
# ``model_spec.constraints`` / ``model_spec.pricing`` (and some inline enums)
# *positionally*: ``Constraints1``, ``Pricing4``, ``Type99``. Those numbers can
# shift when Venice adds or reorders a variant, so they are not public API.
# These aliases name each variant by what it is (from the swagger ``title`` /
# field descriptions). tests/test_model_types.py pins every alias to its
# fields, so a regen that reshuffles the numbering fails CI instead of silently
# re-pointing an alias at a different schema. Narrow with ``isinstance``:
#
#     spec = models.parsed_data()[0].model_spec
#     if isinstance(spec.pricing, TextModelPricing):
#         spec.pricing.input.usd

ModelCapabilities = Capabilities1
"""``model_spec.capabilities`` (text-model capabilities: ``supportsReasoning``, …)."""

VideoModelCapabilities = Capabilities
"""Top-level ``ModelResponse.capabilities``: ``supportsHdr`` (video models with HDR only).

The object is omitted for models without HDR, so ``model.capabilities is not None``
is the check. ``supportsHdr`` itself is a one-member enum (the spec says
``enum: [true]``): truthy, with ``.value is True``; don't compare it ``is True``.
"""
VideoModelSettings = Settings
"""Top-level ``ModelResponse.settings``: ``hdrResolutions`` (video models with HDR only)."""

ModelType = _ModelKind
"""The model kind on ``ModelResponse.type``: ``text``, ``image``, ``tts``, ``video``, …"""

VideoModelType = _VideoModelType
"""``VideoModelConstraints.model_type``: ``text-to-video`` / ``image-to-video`` / ``video``."""

ImageModelConstraints = Constraints
"""Constraints for image models (``steps``, ``widthHeightDivisor``, ``aspectRatios``, …)."""
TextModelConstraints = Constraints1
"""Constraints for text models (``temperature``, ``top_p``, penalties)."""
VideoModelConstraints = Constraints2
"""Constraints for video models (``durations``, ``resolutions``, ``model_type``, …)."""
InpaintModelConstraints = Constraints3
"""Constraints for inpaint/edit models (``maxInputImages``, ``combineImages``, …)."""

ModelConstraints = (
    ImageModelConstraints | TextModelConstraints | VideoModelConstraints | InpaintModelConstraints
)
"""Any variant of ``model_spec.constraints``."""

TextModelPricing = Pricing
"""Token-based pricing for chat (LLM) models: ``input`` / ``output`` per million tokens."""
ImageModelPricing = Pricing1
"""Image generation and upscale pricing."""
TtsModelPricing = Pricing2
"""TTS pricing per million input characters."""
AsrModelPricing = Pricing3
"""Speech-to-text pricing per audio second."""
InpaintModelPricing = Pricing4
"""Image editing / inpainting pricing."""
MusicGenerationPricing = Pricing5
"""Flat price per music generation."""
DurationTierPricing = Pricing6
"""Pricing by output-duration tier (``durations``)."""
MusicPerSecondPricing = Pricing7
"""Price per second of generated music."""
PerThousandCharactersPricing = Pricing8
"""Price per thousand input characters."""

ModelPricing = (
    TextModelPricing
    | ImageModelPricing
    | TtsModelPricing
    | AsrModelPricing
    | InpaintModelPricing
    | MusicGenerationPricing
    | DurationTierPricing
    | MusicPerSecondPricing
    | PerThousandCharactersPricing
)
"""Any variant of ``model_spec.pricing``."""


class ModelList(VeniceBaseModel):
    """Response from ``GET /models``.

    Each entry in ``data`` is a model dict with the shape of
    :class:`ModelResponse` — left as ``dict[str, Any]`` here for drift
    tolerance. Call :meth:`parsed_data` for the typed form, or parse a
    single entry via ``ModelResponse.model_validate(result.data[0])``.
    """

    data: list[dict[str, Any]] = Field(default_factory=list)
    object: str | None = None
    type: str | None = None

    def parsed_data(self) -> list[ModelResponse]:
        """Return ``.data`` elements as typed :class:`ModelResponse` objects.

        Full model-list records are validated so nested metadata like
        ``model_spec.constraints`` and ``model_spec.pricing`` gets typed too.
        Incomplete records still fall back to ``model_construct`` so mocks or
        partially returned records remain accessible.
        """
        parsed: list[ModelResponse] = []
        for item in self.data:
            try:
                parsed.append(ModelResponse.model_validate(item))
            except ValidationError:
                parsed.append(ModelResponse.model_construct(**item))
        return parsed


class ModelTraitsResponse(VeniceBaseModel):
    """Response from ``GET /models/traits``.

    ``data`` is a ``{trait_name: model_id}`` mapping in the wild. See
    :class:`ModelTraitSchema` for the typed form.
    """

    data: dict[str, Any] | None = None
    object: str | None = None
    type: str | None = None


class ModelCompatibilityResponse(VeniceBaseModel):
    """Response from ``GET /models/compatibility_mapping``.

    ``data`` is a mapping from OpenAI model id to Venice model id. See
    :class:`ModelCompatibilitySchema` for the typed form.
    """

    data: dict[str, Any] | None = None
    object: str | None = None
    type: str | None = None


# ---- image ---------------------------------------------------------------


class ImageStylesResponse(VeniceBaseModel):
    """Response from ``GET /image/styles``."""

    data: list[str] = Field(default_factory=list)
    object: str | None = None


class ImageResponseMetadata(VeniceBaseModel):
    """What Venice reports about an image in its response *headers*.

    Read from the ``x-venice-*`` / ``X-Balance-Remaining`` headers of the
    ``/image/*`` endpoints and attached as ``.metadata`` to both
    :class:`ImageBytes` (binary methods) and :class:`GenerateImageResponse`
    (``image.generate``). Every field is ``None`` when Venice didn't send the
    header; which headers appear depends on the endpoint (upscale and
    background-remove send little beyond the balance). ``headers`` keeps every
    ``x-venice-*`` header verbatim (lower-cased names) for anything not
    surfaced as a field.
    """

    is_blurred: bool | None = None
    """``x-venice-is-blurred``: the image was blurred (``safe_mode`` on, NSFW output)."""
    is_content_violation: bool | None = None
    """``x-venice-is-content-violation``."""
    content_violation_count: int | None = None
    """``x-venice-content-violation-count`` (``image.generate`` with ``variants``)."""
    enhanced_prompt: str | None = None
    """``x-venice-enhanced-prompt``, URL-decoded: the prompt actually sent to the
    model when ``enhance_prompt=True`` rewrote it."""
    model_id: str | None = None
    """``x-venice-model-id``."""
    model_name: str | None = None
    """``x-venice-model-name``."""
    balance_remaining: float | None = None
    """``X-Balance-Remaining``."""
    model_deprecation_warning: str | None = None
    """``x-venice-model-deprecation-warning``."""
    model_deprecation_date: str | None = None
    """``x-venice-model-deprecation-date``."""
    deprecated: bool | None = None
    """``x-venice-deprecated``: the requested model is deprecated."""
    deprecated_replacement: str | None = None
    """``x-venice-deprecated-replacement``: the suggested replacement model."""
    content_type: str | None = None
    """The response ``Content-Type`` (e.g. ``image/png``)."""
    headers: dict[str, str] = Field(default_factory=dict)
    """Every ``x-venice-*`` header (plus ``x-balance-remaining``), raw, lower-cased names."""


def _image_extension(data: bytes, fallback: str | None = None) -> str:
    """File extension (no dot) for image bytes, from their magic number.

    Falls back to ``fallback`` (a requested format such as ``"jpeg"``), then to
    ``"bin"`` so an unrecognized payload is never saved under a wrong name.
    ``fallback`` is used only if it is plain ASCII letters/digits: it is echoed
    back by the server and ends up in a file name, so anything with a path
    separator or dot is ignored.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if fallback and fallback.isascii() and fallback.isalnum():
        ext = fallback.lower()
        return "jpg" if ext == "jpeg" else ext
    return "bin"


def _decode_image_b64(value: str) -> bytes:
    # Tolerate a ``data:image/...;base64,`` prefix in case Venice ever sends one.
    if value.startswith("data:"):
        value = value.split(",", 1)[1]
    return base64.b64decode(value)


class ImageBytes(bytes):
    """Image bytes from a binary ``/image/*`` method, plus header metadata.

    A real :class:`bytes` subclass, so existing code that treats the result as
    bytes (writing it to disk, ``== b"..."``, ``base64.b64encode``) keeps
    working. The extra is :attr:`metadata`, an :class:`ImageResponseMetadata`
    read from Venice's response headers::

        img = await client.image.edit(image=path, prompt="...")
        Path("out.png").write_bytes(img)
        if img.metadata.is_blurred:
            ...

    Operations that build new bytes (slicing, ``+``, ``bytes(img)``) return a
    plain :class:`bytes` without the metadata.
    """

    metadata: ImageResponseMetadata

    def __new__(cls, data: bytes = b"", metadata: ImageResponseMetadata | None = None) -> Self:
        obj = super().__new__(cls, data)
        obj.metadata = metadata if metadata is not None else ImageResponseMetadata()
        return obj

    def save(self, path: str | os.PathLike[str]) -> Path:
        """Write the image to ``path`` (as given, overwriting) and return it as a :class:`Path`.

        Blocking file I/O: async callers can use
        ``await asyncio.to_thread(img.save, path)``.
        """
        out = Path(path)
        out.write_bytes(self)
        return out


class GenerateImageResponse(VeniceBaseModel):
    """JSON response from ``POST /image/generate`` (when ``return_binary`` is false).

    For raw bytes, use :meth:`veniceresch.resources.image.AsyncImageResource.generate_binary`.
    Response-header data (``is_blurred``, ``enhanced_prompt``, …) is on
    :attr:`metadata`.
    """

    id: str | None = None
    images: Annotated[
        list[str],
        Field(description="Base64-encoded image data, one entry per image."),
    ] = Field(default_factory=list)
    request: dict[str, Any] | None = None
    timing: dict[str, Any] | None = None

    # Header-derived, not part of the JSON body: a private attribute so it stays
    # out of model_dump() and can't collide with a future body field.
    _metadata: ImageResponseMetadata = PrivateAttr(default_factory=ImageResponseMetadata)

    @property
    def metadata(self) -> ImageResponseMetadata:
        """Venice's response-header data for this call (see :class:`ImageResponseMetadata`)."""
        return self._metadata

    def save_all(self, directory: str | os.PathLike[str], prefix: str = "image") -> list[Path]:
        """Decode every base64 entry in :attr:`images` and write it to ``directory``.

        Files are named ``{prefix}-{i}.{ext}`` (``i`` from 0, existing files
        overwritten). ``ext`` comes from the image's magic bytes (png / jpg /
        webp), else the request's ``format``, else ``bin``. ``directory`` is
        created if missing. Returns the written paths in :attr:`images` order.

        Blocking file I/O: async callers can use
        ``await asyncio.to_thread(result.save_all, directory)``.
        """
        out_dir = Path(directory)
        out_dir.mkdir(parents=True, exist_ok=True)
        requested = (self.request or {}).get("format")
        fallback = requested if isinstance(requested, str) else None
        paths: list[Path] = []
        for i, encoded in enumerate(self.images):
            data = _decode_image_b64(encoded)
            path = out_dir / f"{prefix}-{i}.{_image_extension(data, fallback)}"
            path.write_bytes(data)
            paths.append(path)
        return paths


class OpenAIImageResponse(VeniceBaseModel):
    """Response from ``POST /images/generations`` (OpenAI-compatible alias).

    Each entry in ``data`` is either ``{"b64_json": "..."}`` or
    ``{"url": "..."}`` depending on the request's ``response_format``.
    Kept as ``list[dict[str, Any]]`` for drift tolerance; parse
    individual entries explicitly if you need a stricter shape.
    """

    created: int | None = None
    data: list[dict[str, Any]] = Field(default_factory=list)


# ---- embeddings ----------------------------------------------------------


class EmbeddingsResponse(VeniceBaseModel):
    """Response from ``POST /embeddings``."""

    data: list[dict[str, Any]] = Field(default_factory=list)
    model: str | None = None
    object: str | None = None
    usage: dict[str, Any] | None = None


# ---- video ---------------------------------------------------------------


class VideoQueueResponse(VeniceBaseModel):
    """Response from ``POST /video/queue``.

    ``download_url`` is present only for VPS-backed models that stream the
    output directly; queue-only models require a follow-up
    :meth:`~veniceresch.resources.video.AsyncVideoResource.retrieve` /
    :meth:`~veniceresch.resources.video.AsyncVideoResource.retrieve_binary`.
    """

    model: str | None = None
    queue_id: str | None = None
    download_url: str | None = None
    # Draft mode (``queue(draft=True)``, Seedance 2.5): upgrade the 480p draft
    # by queueing again with ``draft_task_id`` before ``draft_expires_at``.
    draft_task_id: str | None = None
    draft_expires_at: str | None = None
    can_upgrade_to_hd: bool | None = None


class VideoRetrieveResponse(VeniceBaseModel):
    """Result of polling ``POST /video/retrieve``.

    Two shapes, folded into this one model so ``retrieve()`` and
    :meth:`~veniceresch.resources.video.AsyncVideoResource.wait_for_completion`
    work for every model family:

    - JSON status (all models while running; VPS-backed models also when done):
      ``status`` is ``"PROCESSING"`` until the job finishes, and ``video`` is
      ``None``.
    - Finished media (direct-bytes models, once complete): Venice sends the MP4
      itself instead of a status. ``status`` is ``"COMPLETED"`` (synthesized by
      the SDK), ``video`` holds the bytes and ``content_type`` the response
      ``Content-Type``. The whole file is held in memory, as with ``download()``.

    ``download_url`` is **not** populated here for VPS-backed models — their
    completed retrieve body carries only status fields. For those models the
    media URL is on the ``video.queue()`` submit response
    (:attr:`VideoQueueResponse.download_url`), and
    :meth:`~veniceresch.resources.video.AsyncVideoResource.download` fetches it.
    Any other completion fields land on ``.model_extra``.
    """

    status: str | None = None
    average_execution_time: float | None = None
    execution_duration: float | None = None
    download_url: str | None = None
    draft_task_id: str | None = None
    draft_expires_at: str | None = None
    can_upgrade_to_hd: bool | None = None
    video: bytes | None = Field(default=None, repr=False)
    content_type: str | None = None


class VideoQuoteResponse(VeniceBaseModel):
    """Response from ``POST /video/quote`` — cost estimate in USD."""

    quote: float | None = None


class VideoCompleteResponse(VeniceBaseModel):
    """Response from ``POST /video/complete``."""

    success: bool | None = None


class VideoTranscriptionResponse(VeniceBaseModel):
    """Response from ``POST /video/transcriptions`` (JSON form).

    .. deprecated:: 0.7.0
        Venice retired ``/video/transcriptions`` (it now answers every request
        with HTTP 410). Kept only so existing imports keep working; nothing in
        the SDK returns it any more. Removed in 1.0.
    """

    transcript: str | None = None
    lang: str | None = None


# ---- audio ---------------------------------------------------------------


class AudioQueueResponse(VeniceBaseModel):
    """Response from ``POST /audio/queue``."""

    model: str | None = None
    queue_id: str | None = None
    status: str | None = None


class AudioRetrieveResponse(VeniceBaseModel):
    """Result of polling ``POST /audio/retrieve``.

    A JSON status while the job runs (``audio`` is ``None``). Some queued
    models (e.g. ``elevenlabs-tts-*``) answer with the finished audio itself
    once done: then ``status`` is ``"COMPLETED"`` (synthesized by the SDK),
    ``audio`` holds the bytes and ``content_type`` the response
    ``Content-Type``. To fetch the audio of a JSON-status model, use
    :meth:`~veniceresch.resources.audio.AsyncAudioResource.retrieve_binary`.
    """

    status: str | None = None
    average_execution_time: float | None = None
    execution_duration: float | None = None
    audio: bytes | None = Field(default=None, repr=False)
    content_type: str | None = None


class AudioQuoteResponse(VeniceBaseModel):
    """Response from ``POST /audio/quote`` — cost estimate in USD."""

    quote: float | None = None


class AudioCompleteResponse(VeniceBaseModel):
    """Response from ``POST /audio/complete``."""

    success: bool | None = None


class AudioTranscriptionResponse(VeniceBaseModel):
    """Response from ``POST /audio/transcriptions`` (JSON form).

    ``timestamps`` is a nested dict of per-word / per-segment / per-char
    timing arrays. Kept as ``dict[str, Any]`` for drift tolerance.
    """

    text: str | None = None
    duration: float | None = None
    timestamps: dict[str, Any] | None = None


class ClonedVoiceResponse(VeniceBaseModel):
    """Response from ``POST /audio/voices`` (voice cloning).

    ``id`` is the ``vv_<id>`` voice handle — pass it back as the ``voice``
    argument to ``audio.create_speech`` alongside the same ``model`` used to
    create it. Handles expire after the per-model retention window (currently
    7 days).
    """

    id: str | None = None
    model: str | None = None


class VoiceChangerQueueResponse(VeniceBaseModel):
    """Response from ``POST /audio/voice-changer/queue``.

    ``duration_seconds`` is the source length Venice measured server-side —
    the exact quantity billed — so it can be reconciled against the estimate
    from :meth:`~veniceresch.resources.audio.AsyncVoiceChangerResource.quote`.
    """

    model: str | None = None
    queue_id: str | None = None
    status: str | None = None
    duration_seconds: float | None = None


class VoiceChangerQuoteResponse(VeniceBaseModel):
    """Response from ``POST /audio/voice-changer/quote`` — estimate in USD."""

    quote: float | None = None
    duration_seconds: float | None = None


class VoiceChangerRetrieveResponse(AudioRetrieveResponse):
    """Result of polling ``POST /audio/voice-changer/retrieve``.

    That endpoint answers with a JSON ``{"status": "PROCESSING", ...}`` body
    while the conversion runs and with the converted audio *bytes* once it is
    done. The SDK folds both into this one model so a single call (and
    :meth:`~veniceresch.resources.audio.AsyncVoiceChangerResource.wait_for_completion`)
    covers the whole flow:

    - still running: ``status`` is ``"PROCESSING"`` and ``audio`` is ``None``;
    - finished: ``status`` is ``"COMPLETED"`` (synthesized by the SDK — Venice
      sends no status with the bytes), ``audio`` holds the bytes, and the
      ``x-venice-*`` response headers are surfaced as ``audio_format``,
      ``audio_duration``, ``inference_time``, ``model_id`` and ``model_name``.
    """

    # audio / content_type are inherited from AudioRetrieveResponse.
    audio_format: str | None = None
    audio_duration: float | None = None
    inference_time: float | None = None
    model_id: str | None = None
    model_name: str | None = None


# ---- billing ------------------------------------------------------------


class BillingUsageResponse(VeniceBaseModel):
    """Response shape of the retired ``GET /billing/usage`` endpoint.

    .. deprecated:: 0.7.0
        Venice sunset ``/billing/usage`` on 2026-09-16 (it now answers every
        request with HTTP 410). Use ``billing.usage_history()`` /
        ``billing.iter_usage_history()``, which return
        :class:`BillingUsageHistoryResponse`. Kept only so existing imports keep
        working; removed in 1.0.
    """

    data: list[dict[str, Any]] = Field(default_factory=list)
    pagination: dict[str, Any] | None = None


class BillingUsageHistoryCsvPage(VeniceBaseModel):
    """One CSV page from ``GET /billing/usage-history`` (``Accept: text/csv``).

    ``content`` is the raw CSV export. ``next_cursor`` comes from the
    ``x-next-cursor`` response header (CSV responses carry the continuation
    token there rather than in a body field); ``None`` means this was the last
    page. ``filename`` is parsed from ``Content-Disposition`` when present.
    """

    content: bytes
    next_cursor: str | None = None
    filename: str | None = None


# ---- decisions ----------------------------------------------------------


class DecisionResponse(VeniceBaseModel):
    """Response from ``POST /decisions`` (beta).

    ``answers`` maps each question key from the request to its typed answer:

    - ``{"type": "noul", "noul": 0.93}`` — yes/no probability in ``[0, 1]``;
    - ``{"type": "choice", "choice": "...", "probabilities": {...}, "confidence": ...}``;
    - ``{"type": "score", "score": ..., ...}`` — position on the ordered rubric.

    Answers are left as ``dict[str, Any]`` because the endpoint is in beta and
    its shape may change. ``usage`` carries ``input_tokens`` / ``output_tokens``.
    """

    model: str | None = None
    answers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    usage: dict[str, Any] | None = None


# ---- augment ------------------------------------------------------------


class TextParserResponse(VeniceBaseModel):
    """JSON response from ``POST /augment/text-parser`` (response_format=json).

    For the plain-text format use
    :meth:`veniceresch.resources.augment.AsyncAugmentResource.parse_text`,
    which returns a ``str`` instead.
    """

    text: str | None = None
    tokens: int | None = None


# ---- characters ---------------------------------------------------------


class CharacterListResponse(VeniceBaseModel):
    """Response from ``GET /characters``.

    Each entry in ``data`` is a character dict. Left as ``dict[str, Any]``
    for drift tolerance — parse individual entries explicitly if you want
    a stricter shape.
    """

    data: list[dict[str, Any]] = Field(default_factory=list)
    object: str | None = None


class CharacterDetailResponse(VeniceBaseModel):
    """Response from ``GET /characters/{slug}``."""

    data: dict[str, Any] | None = None
    object: str | None = None


class CharacterReviewsResponse(VeniceBaseModel):
    """Response from ``GET /characters/{slug}/reviews``.

    ``pagination`` carries ``page``, ``pageSize``, ``total``, ``totalPages``.
    ``summary`` carries ``averageRating`` and ``totalReviews``.
    """

    data: list[dict[str, Any]] = Field(default_factory=list)
    object: str | None = None
    pagination: dict[str, Any] | None = None
    summary: dict[str, Any] | None = None


# ---- api_keys -----------------------------------------------------------


class ApiKeyListResponse(VeniceBaseModel):
    """Response from ``GET /api_keys``.

    Each entry in ``data`` is an API-key summary (id, description,
    ``apiKeyType``, ``last6Chars``, ``createdAt``, ``expiresAt``,
    ``lastUsedAt``, ``consumptionLimits``, optional ``usage`` block).
    """

    data: list[dict[str, Any]] = Field(default_factory=list)
    object: str | None = None


class ApiKeyDetailResponse(VeniceBaseModel):
    """Response from ``GET /api_keys/{id}`` — single key plus usage."""

    data: dict[str, Any] | None = None


class ApiKeyCreateResponse(VeniceBaseModel):
    """Response from ``POST /api_keys``.

    ``data.apiKey`` carries the raw key and is only returned once — save it
    immediately.
    """

    data: dict[str, Any] | None = None
    success: bool | None = None


class ApiKeyUpdateResponse(VeniceBaseModel):
    """Response from ``PATCH /api_keys``."""

    data: dict[str, Any] | None = None
    success: bool | None = None


class ApiKeyDeleteResponse(VeniceBaseModel):
    """Response from ``DELETE /api_keys``."""

    success: bool | None = None


class ApiKeyRateLimitsResponse(VeniceBaseModel):
    """Response from ``GET /api_keys/rate_limits``.

    ``data`` carries ``accessPermitted``, ``apiTier``, ``balances`` (USD
    and DIEM), ``keyExpiration``, ``nextEpochBegins``, and ``rateLimits``
    (a list of ``{apiModelId, rateLimits: [{amount, type}]}`` entries).
    """

    data: dict[str, Any] | None = None


class ApiKeyRateLimitLogsResponse(VeniceBaseModel):
    """Response from ``GET /api_keys/rate_limits/log`` — last 50 exceedances."""

    data: list[dict[str, Any]] = Field(default_factory=list)
    object: str | None = None


class Web3KeyChallengeResponse(VeniceBaseModel):
    """Response from ``GET /api_keys/generate_web3_key``.

    ``data["message"]`` (present when the challenge was requested with an
    ``address``) is what the wallet signs with ``personal_sign``;
    ``data["token"]`` goes back unchanged to
    :meth:`~veniceresch.resources.api_keys.AsyncApiKeysResource.generate_web3_key`.
    A legacy challenge (no ``address``) has only ``token``, which is signed
    itself; Venice stops accepting those on 2026-12-26.
    """

    data: dict[str, Any] | None = None
    success: bool | None = None


class Web3KeyCreateResponse(VeniceBaseModel):
    """Response from ``POST /api_keys/generate_web3_key``.

    Same shape as :class:`ApiKeyCreateResponse` — ``data.apiKey`` is the
    raw key and is only returned once.
    """

    data: dict[str, Any] | None = None
    success: bool | None = None


# ---- crypto -------------------------------------------------------------


class CryptoRpcNetworksResponse(VeniceBaseModel):
    """Response from ``GET /crypto/rpc/networks``.

    ``networks`` is the alphabetically sorted list of network slugs accepted
    as the ``network`` path segment by ``POST /crypto/rpc/{network}``.
    """

    networks: list[str] = Field(default_factory=list)


# ---- x402 ---------------------------------------------------------------


class X402BalanceResponse(VeniceBaseModel):
    """Response from ``GET /x402/balance/{walletAddress}``.

    ``data`` carries ``walletAddress``, ``balanceUsd``, ``canConsume``,
    ``minimumTopUpUsd``, ``suggestedTopUpUsd``, and an optional
    ``diemBalanceUsd`` when the wallet is linked to a Venice user.
    """

    success: bool | None = None
    data: dict[str, Any] | None = None


class X402TopUpResponse(VeniceBaseModel):
    """Response from ``POST /x402/top-up`` (success — with valid payment header).

    ``data`` carries ``walletAddress``, ``amountCredited``, ``newBalance``,
    and ``paymentId``. Calling without the ``X-402-Payment`` header raises
    :class:`~veniceresch.VeniceX402PaymentRequiredError` with the discovery
    payload on ``.accepts``.
    """

    success: bool | None = None
    data: dict[str, Any] | None = None


class X402TransactionsResponse(VeniceBaseModel):
    """Response from ``GET /x402/transactions/{walletAddress}``.

    ``data`` carries ``walletAddress``, ``currentBalance``, a
    ``transactions`` list (each with ``id``, ``amount``, ``balanceAfter``,
    ``type``, ``createdAt``, ``requestId``, ``modelId``), and
    ``pagination`` (``limit``, ``offset``, ``hasMore``).
    """

    success: bool | None = None
    data: dict[str, Any] | None = None


__all__ = [
    "ApiKeyCreateResponse",
    "ApiKeyDeleteResponse",
    "ApiKeyDetailResponse",
    "ApiKeyListResponse",
    "ApiKeyRateLimitLogsResponse",
    "ApiKeyRateLimitsResponse",
    "ApiKeyUpdateResponse",
    "AsrModelPricing",
    "AudioCompleteResponse",
    "AudioQueueResponse",
    "AudioQuoteResponse",
    "AudioRetrieveResponse",
    "AudioTranscriptionResponse",
    "BillingBalanceResponse",
    "BillingUsageAnalyticsResponse",
    "BillingUsageHistoryCsvPage",
    "BillingUsageHistoryResponse",
    "BillingUsageResponse",
    "CharacterDetailResponse",
    "CharacterListResponse",
    "CharacterReviewsResponse",
    "ChatCompletionChunk",
    "ChatCompletionResponse",
    "ClonedVoiceResponse",
    "CryptoRpcNetworksResponse",
    "DecisionResponse",
    "DurationTierPricing",
    "EmbeddingsResponse",
    "GenerateImageResponse",
    "ImageBytes",
    "ImageModelConstraints",
    "ImageModelPricing",
    "ImageResponseMetadata",
    "ImageStylesResponse",
    "InpaintModelConstraints",
    "InpaintModelPricing",
    "ModelCapabilities",
    "ModelCompatibilityResponse",
    "ModelCompatibilitySchema",
    "ModelConstraints",
    "ModelList",
    "ModelPricing",
    "ModelResponse",
    "ModelSpec",
    "ModelTraitSchema",
    "ModelTraitsResponse",
    "ModelType",
    "MusicGenerationPricing",
    "MusicPerSecondPricing",
    "OpenAIImageResponse",
    "PerThousandCharactersPricing",
    "ResponsesChunk",
    "ResponsesResponse",
    "SimpleGenerateImageRequest",
    "TextModelConstraints",
    "TextModelPricing",
    "TextParserResponse",
    "TtsModelPricing",
    "VeniceBaseModel",
    "VideoCompleteResponse",
    "VideoModelCapabilities",
    "VideoModelConstraints",
    "VideoModelSettings",
    "VideoModelType",
    "VideoQueueResponse",
    "VideoQuoteResponse",
    "VideoRetrieveResponse",
    "VideoTranscriptionResponse",
    "VoiceChangerQueueResponse",
    "VoiceChangerQuoteResponse",
    "VoiceChangerRetrieveResponse",
    "Web3KeyChallengeResponse",
    "Web3KeyCreateResponse",
    "WebScrapeRequest",
    "WebScrapeResponse",
    "WebSearchRequest",
    "WebSearchResponse",
    "X402BalanceResponse",
    "X402TopUpResponse",
    "X402TransactionsResponse",
]
