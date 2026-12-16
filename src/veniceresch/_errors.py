"""Exception hierarchy for Venice API calls.

The public types are:

* ``VeniceError`` — base class for anything raised by this SDK.
* ``VeniceAPIError`` — a non-2xx response came back from Venice.
* Subclasses per HTTP status family (auth, validation, rate-limit, ...).
* ``VeniceContentViolationError`` — Venice returned a ContentViolationError body,
  typically with a ``suggested_prompt``; detected by body shape, not status.

Mapping lives in :func:`raise_for_response`, which resource code uses to turn
a non-2xx :class:`httpx.Response` into the appropriate subclass.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx


class VeniceError(Exception):
    """Base class for every exception raised by veniceresch."""


class VeniceConnectionError(VeniceError):
    """Network-level failure reaching Venice.

    Covers DNS resolution, TLS, connection reset, proxy errors, and other
    httpx transport-level failures that don't produce an HTTP response. The
    original ``httpx`` exception is preserved on ``__cause__``.
    """


class VeniceTimeoutError(VeniceError):
    """Request or response timed out before completion.

    Wraps ``httpx.TimeoutException`` (and its subclasses:
    ``ReadTimeout``, ``WriteTimeout``, ``ConnectTimeout``, ``PoolTimeout``).
    The original ``httpx`` exception is preserved on ``__cause__``.
    """


def _parse_retry_after(value: str | None, *, now: datetime | None = None) -> float | None:
    """Seconds to wait from a ``Retry-After`` header, or ``None``.

    Accepts both RFC 9110 forms: delta-seconds (``"120"``) and an HTTP date
    (``"Wed, 21 Oct 2026 07:28:00 GMT"``, converted to seconds from ``now``,
    floored at 0). Anything unparseable or negative gives ``None``.
    """
    if value is None or not value.strip():
        return None
    text = value.strip()
    try:
        seconds = float(text)
    except ValueError:
        pass
    else:
        return seconds if math.isfinite(seconds) and seconds >= 0 else None
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    reference = now if now is not None else datetime.now(timezone.utc)
    return max(0.0, (when - reference).total_seconds())


_RATE_LIMIT_PREFIXES = ("x-ratelimit-", "ratelimit-")


def _header_or_body(
    headers: httpx.Headers | None, header: str, body: dict[str, Any], key: str
) -> str | None:
    value = headers.get(header) if headers else None
    if value:
        return str(value)
    from_body = body.get(key)
    return from_body if isinstance(from_body, str) and from_body else None


class VeniceAPIError(VeniceError):
    """A non-2xx response came back from Venice.

    Attributes:
        status_code: The HTTP status code from the response.
        error_body: Parsed JSON body if the server returned JSON, otherwise the
            raw response text.
        request: The :class:`httpx.Request` that was sent (useful for logging).
        response: The raw :class:`httpx.Response` (also useful for logging).
        retry_after: Seconds the server asked to wait before retrying, from the
            ``Retry-After`` header (delta-seconds or HTTP date), else ``None``.
            Typically set on 429 and 503. The SDK never retries by itself; see
            :func:`is_retryable`.
        rate_limit_headers: Any ``x-ratelimit-*`` / ``ratelimit-*`` response
            headers, raw, with lower-cased names (empty if none were sent).
        request_id: Venice's ID for this request (a UUIDv7), from the
            ``X-Request-Id`` header, else the body's ``venice_request_id``.
            Quote it in support correspondence. ``None`` when neither is there.
        inference_request_id: Venice's inference request ID, from the
            ``X-Inference-Request-Id`` header, else the body's
            ``inference_request_id``. Only set when the request reached
            inference.
        credits_refunded: The body's ``credits_refunded`` flag when present
            (content-policy rejections, and failed video jobs replayed by
            ``/video/retrieve``), else ``None``. When set, the work already
            ended, so :func:`is_retryable` returns ``False``.
    """

    status_code: int
    error_body: dict[str, Any] | str
    retry_after: float | None
    rate_limit_headers: dict[str, str]
    request_id: str | None
    inference_request_id: str | None
    credits_refunded: bool | None

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_body: dict[str, Any] | str,
        request: httpx.Request | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_body = error_body
        self.request = request
        self.response = response
        headers = response.headers if response is not None else None
        self.retry_after = _parse_retry_after(headers.get("retry-after")) if headers else None
        self.rate_limit_headers = (
            {
                name.lower(): value
                for name, value in headers.items()
                if name.lower().startswith(_RATE_LIMIT_PREFIXES)
            }
            if headers
            else {}
        )
        body = error_body if isinstance(error_body, dict) else {}
        self.request_id = _header_or_body(headers, "x-request-id", body, "venice_request_id")
        self.inference_request_id = _header_or_body(
            headers, "x-inference-request-id", body, "inference_request_id"
        )
        refunded = body.get("credits_refunded")
        self.credits_refunded = refunded if isinstance(refunded, bool) else None


class VeniceAuthError(VeniceAPIError):
    """401 — API key is missing, malformed, or rejected."""


class VeniceInsufficientBalanceError(VeniceAPIError):
    """402 — Account balance (DIEM / VCU) is exhausted."""


class VeniceX402PaymentRequiredError(VeniceAPIError):
    """402 from an x402-protocol endpoint: payment required, not an error.

    The response body carries x402 discovery info — ``x402Version`` and an
    ``accepts`` array of payment options (network, asset, amount, payTo, …).
    Callers sign a payment using one of those options and retry with the
    resulting ``X-402-Payment`` header. Detected by body shape (``x402Version``
    + ``accepts``) so non-x402 402s still raise
    :class:`VeniceInsufficientBalanceError`.
    """

    x402_version: int | None
    accepts: list[dict[str, Any]]

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_body: dict[str, Any] | str,
        x402_version: int | None = None,
        accepts: list[dict[str, Any]] | None = None,
        request: httpx.Request | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_body=error_body,
            request=request,
            response=response,
        )
        self.x402_version = x402_version
        self.accepts = accepts or []


class VeniceValidationError(VeniceAPIError):
    """400 or 422 — the request was malformed or failed schema validation."""


class VenicePayloadTooLargeError(VeniceAPIError):
    """413 — the request payload exceeds Venice's size limit.

    Body carries a ``PAYLOAD_TOO_LARGE`` code and a human-readable ``error``
    describing the limit (e.g. an oversized voice-cloning sample or image).
    """


class VeniceProviderContentPolicyError(VeniceAPIError):
    """422 — the upstream model provider rejected the request on content policy.

    Distinct from :class:`VeniceContentViolationError` (Venice's own safety
    layer, keyed on ``suggested_prompt``): here a third-party provider refused
    the generation. Detected by body shape — ``error.type ==
    "provider_content_policy"``. Credits are typically refunded; the response
    may recommend an alternative model.
    """

    recommended_model: str | None
    credits_refunded: bool | None

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_body: dict[str, Any] | str,
        recommended_model: str | None = None,
        credits_refunded: bool | None = None,
        request: httpx.Request | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_body=error_body,
            request=request,
            response=response,
        )
        self.recommended_model = recommended_model
        if credits_refunded is not None:
            self.credits_refunded = credits_refunded


class VenicePermissionError(VeniceAPIError):
    """403 — the request was authenticated but is not allowed.

    Most commonly an API key restricted by ``ipAllowlist`` used from a source
    IP outside that list (Venice now lists this 403 on every authenticated
    route). Note that an inference-scope key calling an admin-only endpoint
    (e.g. ``/billing/*``) gets **401** "Admin API key required" instead, which
    maps to :class:`VeniceAuthError`.
    """


class VeniceNotFoundError(VeniceAPIError):
    """404 — the resource does not exist (e.g., unknown model or queue id)."""


class VeniceConflictError(VeniceAPIError):
    """409 — the request conflicts with the resource's current state.

    e.g. ``/video/complete`` called before the media has finished: keep
    polling ``retrieve`` until it completes, then call ``complete``.
    """


class VeniceGoneError(VeniceAPIError):
    """410 — the endpoint has been retired and no longer serves data.

    Venice answers sunset endpoints (``/billing/usage``,
    ``/video/transcriptions``) with 410 and names the replacement in the
    message. The RFC 8594 / RFC 9745 headers are surfaced when present:
    :attr:`sunset` (``Sunset``), :attr:`deprecation` (``Deprecation``) and
    :attr:`link` (``Link`` — points at the replacement).

    The SDK's deprecated wrappers for those endpoints raise this locally,
    without a network round-trip, with ``status_code=410``.
    """

    sunset: str | None
    deprecation: str | None
    link: str | None

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_body: dict[str, Any] | str,
        sunset: str | None = None,
        deprecation: str | None = None,
        link: str | None = None,
        request: httpx.Request | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_body=error_body,
            request=request,
            response=response,
        )
        self.sunset = sunset
        self.deprecation = deprecation
        self.link = link


class VeniceRateLimitError(VeniceAPIError):
    """429 — rate-limited. Retry with backoff; the SDK does not retry for you.

    Wait :attr:`retry_after` seconds when the server sent ``Retry-After``;
    :func:`is_retryable` returns True for this error.
    """


class VeniceServerError(VeniceAPIError):
    """5xx — Venice had an internal error."""


class VeniceUnexpectedContentTypeError(VeniceAPIError):
    """A 2xx response body doesn't match what the request expected.

    Raised in both directions:

    * **JSON request, non-JSON body.** Any JSON-returning method (e.g.
      :meth:`~veniceresch.resources.video.AsyncVideoResource.retrieve`) raises
      this when the body can't be decoded as JSON — binary media, an HTML CDN
      page, or an empty body. Venice's direct-bytes video models do this on
      ``/video/retrieve`` once a job completes: they return the finished MP4
      instead of a JSON status, so ``video.wait_for_completion`` raises this at
      completion for them; use :meth:`~veniceresch.resources.video.AsyncVideoResource.download`.
      :attr:`error_body` is the (truncated) text for textual bodies or a short
      descriptor like ``"<1234567 bytes of video/mp4>"`` for binary ones; the
      raw bytes are always on ``exc.response.content``.

    * **Binary request, JSON/text body.** Raised by the binary helpers (e.g.
      :meth:`~veniceresch.resources.video.AsyncVideoResource.retrieve_binary`)
      when Venice answers an ``Accept: <media>`` request with JSON or text.
      Venice's VPS-backed video models do exactly this on ``/video/retrieve``:
      they return the JSON status object even though MP4 bytes were requested.
      Returning that verbatim as ``bytes`` would silently corrupt the caller's
      output (an 81-byte "video"), so the SDK raises this instead. A JSON body
      is parsed onto :attr:`error_body`; a textual one lands there as text.

    The offending media type is on :attr:`content_type` (``None`` if the
    response had none). For video,
    :meth:`~veniceresch.resources.video.AsyncVideoResource.download` handles
    both VPS-backed and direct-bytes models.
    """

    content_type: str | None

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_body: dict[str, Any] | str,
        content_type: str | None = None,
        request: httpx.Request | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_body=error_body,
            request=request,
            response=response,
        )
        self.content_type = content_type


class VeniceContentViolationError(VeniceAPIError):
    """Response matched Venice's ContentViolationError schema.

    Venice returns this for prompts/outputs that trip its safety checks. The
    body usually includes a ``suggested_prompt`` that nudges the request back
    into policy. We detect by body shape (presence of ``suggested_prompt``)
    rather than status code, since Venice has used both 400 and 422 for this.

    Image endpoints return the richer ``ImageContentViolationError`` body
    (422), which may also carry :attr:`recommended_model` (an alternative model
    ID) and :attr:`retryable` (``True`` when the provider's moderation is
    nondeterministic, so retrying the same request may succeed; ``False`` when
    it would be rejected again). Both are ``None`` when absent.
    """

    suggested_prompt: str | None
    recommended_model: str | None
    retryable: bool | None

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_body: dict[str, Any] | str,
        suggested_prompt: str | None = None,
        recommended_model: str | None = None,
        retryable: bool | None = None,
        request: httpx.Request | None = None,
        response: httpx.Response | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            error_body=error_body,
            request=request,
            response=response,
        )
        self.suggested_prompt = suggested_prompt
        self.recommended_model = recommended_model
        self.retryable = retryable


def _parse_body(response: httpx.Response) -> dict[str, Any] | str:
    """Best-effort parse of a response body to JSON, else return the raw text."""
    try:
        parsed = response.json()
    except (json.JSONDecodeError, ValueError):
        return response.text
    if isinstance(parsed, dict):
        return parsed
    # Arrays or primitives — stringify so the type stays simple.
    return json.dumps(parsed)


def _message_from_body(body: dict[str, Any] | str, default: str) -> str:
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, str) and err:
            return err
        msg = body.get("message")
        if isinstance(msg, str) and msg:
            return msg
    elif body:
        return body[:500]
    return default


def raise_for_response(response: httpx.Response) -> None:
    """Raise the appropriate :class:`VeniceAPIError` subclass for a non-2xx response.

    2xx responses are a no-op. This function reads ``response.content`` and so
    must be called *after* the body is fully loaded (``response.read()`` for
    sync, ``await response.aread()`` for async).
    """
    if response.is_success:
        return

    body = _parse_body(response)
    status = response.status_code
    default_msg = f"Venice API returned HTTP {status}"
    message = _message_from_body(body, default_msg)
    kwargs: dict[str, Any] = {
        "status_code": status,
        "error_body": body,
        "request": response.request,
        "response": response,
    }

    # Provider content-policy rejection (422): a nested error object whose
    # type is "provider_content_policy". Detected by shape, before the generic
    # 422 -> VeniceValidationError mapping below.
    if isinstance(body, dict):
        err_obj = body.get("error")
        if isinstance(err_obj, dict) and err_obj.get("type") == "provider_content_policy":
            err_message = err_obj.get("message")
            raise VeniceProviderContentPolicyError(
                err_message if isinstance(err_message, str) and err_message else message,
                recommended_model=err_obj.get("recommended_model")
                if isinstance(err_obj.get("recommended_model"), str)
                else None,
                credits_refunded=err_obj.get("credits_refunded")
                if isinstance(err_obj.get("credits_refunded"), bool)
                else None,
                **kwargs,
            )

    # Content violations can come back as 400 or 422; detect by shape.
    if isinstance(body, dict) and "suggested_prompt" in body:
        suggested = body.get("suggested_prompt")
        recommended = body.get("recommended_model")
        retryable = body.get("retryable")
        raise VeniceContentViolationError(
            message,
            suggested_prompt=suggested if isinstance(suggested, str) else None,
            recommended_model=recommended if isinstance(recommended, str) else None,
            retryable=retryable if isinstance(retryable, bool) else None,
            **kwargs,
        )

    if status == 410:
        headers = response.headers
        raise VeniceGoneError(
            message,
            sunset=headers.get("sunset"),
            deprecation=headers.get("deprecation"),
            link=headers.get("link"),
            **kwargs,
        )

    # x402 payment-required: a 402 whose body carries the x402 discovery
    # payload (x402Version + accepts). Non-x402 402s (Venice DIEM/USD balance
    # exhausted) still fall through to VeniceInsufficientBalanceError below.
    if (
        status == 402
        and isinstance(body, dict)
        and "x402Version" in body
        and isinstance(body.get("accepts"), list)
    ):
        version = body.get("x402Version")
        accepts = body.get("accepts")
        raise VeniceX402PaymentRequiredError(
            message,
            x402_version=version if isinstance(version, int) else None,
            accepts=[a for a in accepts if isinstance(a, dict)]
            if isinstance(accepts, list)
            else [],
            **kwargs,
        )

    exc_cls: type[VeniceAPIError]
    if status == 401:
        exc_cls = VeniceAuthError
    elif status == 402:
        exc_cls = VeniceInsufficientBalanceError
    elif status == 403:
        exc_cls = VenicePermissionError
    elif status == 404:
        exc_cls = VeniceNotFoundError
    elif status == 409:
        exc_cls = VeniceConflictError
    elif status in (400, 422):
        exc_cls = VeniceValidationError
    elif status == 413:
        exc_cls = VenicePayloadTooLargeError
    elif status == 429:
        exc_cls = VeniceRateLimitError
    elif 500 <= status < 600:
        exc_cls = VeniceServerError
    else:
        exc_cls = VeniceAPIError

    raise exc_cls(message, **kwargs)


def is_retryable(exc: BaseException) -> bool:
    """True if repeating the same request might succeed.

    For callers building their own retry policy; the SDK never retries.

    Retryable: transport failures (:class:`VeniceConnectionError`,
    :class:`VeniceTimeoutError`), HTTP 408, 429 (:class:`VeniceRateLimitError`)
    and 5xx (:class:`VeniceServerError`), and a
    :class:`VeniceContentViolationError` whose body says ``retryable: true``.
    Not retryable: everything else, including auth, balance, validation and
    not-found errors, any error whose body carries ``credits_refunded`` (the
    work already ended: e.g. ``/video/retrieve`` replaying a job that failed at
    submit time, even as a 5xx, gives the same answer on every poll), ``wait_for_completion`` deadlines
    (``VeniceVideoTimeoutError`` / ``VeniceAudioTimeoutError``; the job may
    still be running, so poll again rather than resubmit), failed jobs, and
    non-Venice exceptions.

    Honor :attr:`VeniceAPIError.retry_after` when it is set. Whether it is safe
    to repeat a request that isn't idempotent (``video.queue``, ``x402.top_up``,
    anything billed) is the caller's decision: a 5xx can arrive after the work
    was accepted.
    """
    if isinstance(exc, (VeniceConnectionError, VeniceTimeoutError)):
        return True
    if isinstance(exc, VeniceContentViolationError):
        return exc.retryable is True
    if isinstance(exc, VeniceAPIError):
        if exc.credits_refunded is not None:
            return False
        status = exc.status_code
        return status in (408, 429) or 500 <= status < 600
    return False


def translate_httpx_error(exc: httpx.HTTPError, context: str) -> VeniceError:
    """Map an ``httpx`` transport-level error to a typed Venice exception.

    Called by the transport layer at every ``httpx`` invocation site so
    callers can catch :class:`VeniceError` (or its transport subclasses)
    instead of importing ``httpx`` in their except clauses. Pair with
    ``raise ... from exc`` at the call site to preserve ``__cause__``.
    """
    if isinstance(exc, httpx.TimeoutException):
        return VeniceTimeoutError(f"{context} timed out: {exc}")
    if isinstance(exc, httpx.ConnectError):
        return VeniceConnectionError(f"{context} could not connect: {exc}")
    return VeniceConnectionError(f"{context} transport error: {exc}")


__all__ = [
    "VeniceAPIError",
    "VeniceAuthError",
    "VeniceConflictError",
    "VeniceConnectionError",
    "VeniceContentViolationError",
    "VeniceError",
    "VeniceGoneError",
    "VeniceInsufficientBalanceError",
    "VeniceNotFoundError",
    "VenicePayloadTooLargeError",
    "VenicePermissionError",
    "VeniceProviderContentPolicyError",
    "VeniceRateLimitError",
    "VeniceServerError",
    "VeniceTimeoutError",
    "VeniceUnexpectedContentTypeError",
    "VeniceValidationError",
    "VeniceX402PaymentRequiredError",
    "raise_for_response",
    "translate_httpx_error",
]
