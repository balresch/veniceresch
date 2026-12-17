"""``/api_keys/*`` resource: list, create, update, delete, rate limits, web3.

Most methods here require an **admin**-scope API key (Venice's inference
keys don't grant access to key management). The two ``generate_web3_key``
methods are anonymous — they mint a key via wallet signature — and are
called with ``no_auth=True`` so the default ``Authorization`` header is
stripped.

Request-body and query-parameter keys are camelCase in Venice's swagger;
the Python API accepts snake_case and translates (``api_key_type →
apiKeyType``, ``consumption_limit → consumptionLimit``, ``expires_at →
expiresAt``, ``limit_period → limitPeriod``, ``model_privacy →
modelPrivacy``, ``ip_allowlist → ipAllowlist``) — same convention as
``model_id → modelId`` elsewhere.

Access controls on create / update / web3 create:

- ``limit_period`` — reset window for ``consumption_limit``: ``"EPOCH"``
  (every UTC day, the legacy default), ``"MONTH"`` or ``"LIFETIME"``.
- ``model_privacy`` — which models the key may call by privacy tier:
  ``"ALL"``, ``"PRIVATE_TEXT"`` or ``"PRIVATE_ONLY"``.
- ``ip_allowlist`` — IPv4/IPv6 addresses or CIDR subnets allowed to use the
  key. On ``update``, pass ``[]`` to clear it (allow any IP); omit / ``None``
  to leave it unchanged. Requests from other IPs fail with
  :class:`~veniceresch._errors.VenicePermissionError` (403).
- ``safe_mode`` (create / web3 create only; ``safeMode`` on the wire) —
  whether image requests made with the key blur adult content by default. A
  request's own ``safe_mode`` overrides it. Venice defaults new keys to
  ``False`` (keys from before the setting existed are ``True``), and it can't
  be changed after creation.

Wallet keys: call ``generate_web3_key_challenge(address=..., api_key_type=...)``,
sign ``data["message"]`` with ``personal_sign``, then pass ``data["token"]``
and the signature to ``generate_web3_key``. The legacy challenge (no
``address``; the token itself is signed) stops being accepted on 2026-12-26.
"""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from veniceresch.types import (
    ApiKeyCreateResponse,
    ApiKeyDeleteResponse,
    ApiKeyDetailResponse,
    ApiKeyListResponse,
    ApiKeyRateLimitLogsResponse,
    ApiKeyRateLimitsResponse,
    ApiKeyUpdateResponse,
    Web3KeyChallengeResponse,
    Web3KeyCreateResponse,
)

if TYPE_CHECKING:
    from veniceresch._client import AsyncVeniceClient, VeniceClient


def _add_access_controls(
    body: dict[str, Any],
    *,
    limit_period: str | None,
    model_privacy: str | None,
    ip_allowlist: Sequence[str] | None,
) -> None:
    if limit_period is not None:
        body["limitPeriod"] = limit_period
    if model_privacy is not None:
        body["modelPrivacy"] = model_privacy
    # An explicit empty list is meaningful (it clears the allowlist, allowing
    # any IP), so only ``None`` is dropped.
    if ip_allowlist is not None:
        body["ipAllowlist"] = list(ip_allowlist)


def _create_body(
    *,
    api_key_type: str,
    description: str,
    consumption_limit: dict[str, Any] | None,
    expires_at: str | None,
    limit_period: str | None,
    model_privacy: str | None,
    ip_allowlist: Sequence[str] | None,
    safe_mode: bool | None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "apiKeyType": api_key_type,
        "description": description,
    }
    if safe_mode is not None:
        body["safeMode"] = safe_mode
    if consumption_limit is not None:
        body["consumptionLimit"] = consumption_limit
    if expires_at is not None:
        body["expiresAt"] = expires_at
    _add_access_controls(
        body,
        limit_period=limit_period,
        model_privacy=model_privacy,
        ip_allowlist=ip_allowlist,
    )
    return body


def _update_body(
    *,
    id: str,
    description: str | None,
    consumption_limit: dict[str, Any] | None,
    expires_at: str | None,
    limit_period: str | None,
    model_privacy: str | None,
    ip_allowlist: Sequence[str] | None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"id": id}
    if description is not None:
        body["description"] = description
    if consumption_limit is not None:
        body["consumptionLimit"] = consumption_limit
    if expires_at is not None:
        body["expiresAt"] = expires_at
    _add_access_controls(
        body,
        limit_period=limit_period,
        model_privacy=model_privacy,
        ip_allowlist=ip_allowlist,
    )
    return body


def _web3_create_body(
    *,
    api_key_type: str,
    address: str,
    signature: str,
    token: str,
    description: str | None,
    consumption_limit: dict[str, Any] | None,
    expires_at: str | None,
    limit_period: str | None,
    model_privacy: str | None,
    ip_allowlist: Sequence[str] | None,
    safe_mode: bool | None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "apiKeyType": api_key_type,
        "address": address,
        "signature": signature,
        "token": token,
    }
    if safe_mode is not None:
        body["safeMode"] = safe_mode
    if description is not None:
        body["description"] = description
    if consumption_limit is not None:
        body["consumptionLimit"] = consumption_limit
    if expires_at is not None:
        body["expiresAt"] = expires_at
    _add_access_controls(
        body,
        limit_period=limit_period,
        model_privacy=model_privacy,
        ip_allowlist=ip_allowlist,
    )
    return body


_LEGACY_CHALLENGE_WARNING = (
    "generate_web3_key_challenge() without address= requests a legacy token, "
    "which Venice stops accepting on 2026-12-26. Pass address= (and "
    "api_key_type=) and sign the returned data['message'] instead."
)


def _challenge_params(address: str | None, api_key_type: str | None) -> dict[str, Any] | None:
    if address is None:
        if api_key_type is not None:
            raise ValueError(
                "api_key_type= needs address=: the key type is named in the "
                "message bound to that wallet"
            )
        warnings.warn(_LEGACY_CHALLENGE_WARNING, DeprecationWarning, stacklevel=3)
        return None
    params: dict[str, Any] = {"address": address}
    if api_key_type is not None:
        params["apiKeyType"] = api_key_type
    return params


class AsyncApiKeysResource:
    """Async api_keys resource. Accessed via ``client.api_keys``."""

    def __init__(self, client: AsyncVeniceClient) -> None:
        self._client = client

    async def list(self) -> ApiKeyListResponse:
        raw = await self._client._request_json("GET", "/api_keys")
        return ApiKeyListResponse.model_validate(raw)

    async def get(self, id: str) -> ApiKeyDetailResponse:
        raw = await self._client._request_json("GET", f"/api_keys/{id}")
        return ApiKeyDetailResponse.model_validate(raw)

    async def create(
        self,
        *,
        api_key_type: str,
        description: str,
        consumption_limit: dict[str, Any] | None = None,
        expires_at: str | None = None,
        limit_period: str | None = None,
        model_privacy: str | None = None,
        ip_allowlist: Sequence[str] | None = None,
        safe_mode: bool | None = None,
    ) -> ApiKeyCreateResponse:
        body = _create_body(
            api_key_type=api_key_type,
            description=description,
            consumption_limit=consumption_limit,
            expires_at=expires_at,
            limit_period=limit_period,
            model_privacy=model_privacy,
            ip_allowlist=ip_allowlist,
            safe_mode=safe_mode,
        )
        raw = await self._client._request_json("POST", "/api_keys", json_body=body)
        return ApiKeyCreateResponse.model_validate(raw)

    async def update(
        self,
        *,
        id: str,
        description: str | None = None,
        consumption_limit: dict[str, Any] | None = None,
        expires_at: str | None = None,
        limit_period: str | None = None,
        model_privacy: str | None = None,
        ip_allowlist: Sequence[str] | None = None,
    ) -> ApiKeyUpdateResponse:
        body = _update_body(
            id=id,
            description=description,
            consumption_limit=consumption_limit,
            expires_at=expires_at,
            limit_period=limit_period,
            model_privacy=model_privacy,
            ip_allowlist=ip_allowlist,
        )
        raw = await self._client._request_json("PATCH", "/api_keys", json_body=body)
        return ApiKeyUpdateResponse.model_validate(raw)

    async def delete(self, id: str) -> ApiKeyDeleteResponse:
        raw = await self._client._request_json("DELETE", "/api_keys", params={"id": id})
        return ApiKeyDeleteResponse.model_validate(raw)

    async def rate_limits(self) -> ApiKeyRateLimitsResponse:
        raw = await self._client._request_json("GET", "/api_keys/rate_limits")
        return ApiKeyRateLimitsResponse.model_validate(raw)

    async def rate_limits_log(self) -> ApiKeyRateLimitLogsResponse:
        raw = await self._client._request_json("GET", "/api_keys/rate_limits/log")
        return ApiKeyRateLimitLogsResponse.model_validate(raw)

    async def generate_web3_key_challenge(
        self,
        *,
        address: str | None = None,
        api_key_type: str | None = None,
    ) -> Web3KeyChallengeResponse:
        """Fetch a key-request challenge for a wallet.

        With ``address`` (a 0x-prefixed EVM address), ``data["message"]`` is a
        readable message bound to that wallet and to ``api_key_type``
        (``"INFERENCE"`` by default, or ``"ADMIN"``): sign it with
        ``personal_sign`` and pass ``data["token"]`` plus the signature to
        :meth:`generate_web3_key`, with the same ``api_key_type``. Each token
        mints one key.

        Without ``address`` you get a legacy token (sign the token itself;
        INFERENCE keys only). Venice stops accepting those on 2026-12-26, so
        that form emits a :class:`DeprecationWarning`. ``api_key_type``
        without ``address`` raises :class:`ValueError`.
        """
        params = _challenge_params(address, api_key_type)
        raw = await self._client._request_json(
            "GET",
            "/api_keys/generate_web3_key",
            params=params,
            no_auth=True,
        )
        return Web3KeyChallengeResponse.model_validate(raw)

    async def generate_web3_key(
        self,
        *,
        api_key_type: str,
        address: str,
        signature: str,
        token: str,
        description: str | None = None,
        consumption_limit: dict[str, Any] | None = None,
        expires_at: str | None = None,
        limit_period: str | None = None,
        model_privacy: str | None = None,
        ip_allowlist: Sequence[str] | None = None,
        safe_mode: bool | None = None,
    ) -> Web3KeyCreateResponse:
        """Mint an API key from a signed wallet challenge.

        Call :meth:`generate_web3_key_challenge` with ``address`` (and
        ``api_key_type``) first; ``signature`` is the ``personal_sign``
        signature of its ``data["message"]`` and ``token`` is its
        ``data["token"]``. ``api_key_type`` must match the type named in the
        signed message. veniceresch doesn't sign: use your own wallet tooling.
        """
        body = _web3_create_body(
            api_key_type=api_key_type,
            address=address,
            signature=signature,
            token=token,
            description=description,
            consumption_limit=consumption_limit,
            expires_at=expires_at,
            limit_period=limit_period,
            model_privacy=model_privacy,
            ip_allowlist=ip_allowlist,
            safe_mode=safe_mode,
        )
        raw = await self._client._request_json(
            "POST",
            "/api_keys/generate_web3_key",
            json_body=body,
            no_auth=True,
        )
        return Web3KeyCreateResponse.model_validate(raw)


class ApiKeysResource:
    """Sync api_keys resource. Accessed via ``client.api_keys``."""

    def __init__(self, client: VeniceClient) -> None:
        self._client = client

    def list(self) -> ApiKeyListResponse:
        raw = self._client._request_json("GET", "/api_keys")
        return ApiKeyListResponse.model_validate(raw)

    def get(self, id: str) -> ApiKeyDetailResponse:
        raw = self._client._request_json("GET", f"/api_keys/{id}")
        return ApiKeyDetailResponse.model_validate(raw)

    def create(
        self,
        *,
        api_key_type: str,
        description: str,
        consumption_limit: dict[str, Any] | None = None,
        expires_at: str | None = None,
        limit_period: str | None = None,
        model_privacy: str | None = None,
        ip_allowlist: Sequence[str] | None = None,
        safe_mode: bool | None = None,
    ) -> ApiKeyCreateResponse:
        body = _create_body(
            api_key_type=api_key_type,
            description=description,
            consumption_limit=consumption_limit,
            expires_at=expires_at,
            limit_period=limit_period,
            model_privacy=model_privacy,
            ip_allowlist=ip_allowlist,
            safe_mode=safe_mode,
        )
        raw = self._client._request_json("POST", "/api_keys", json_body=body)
        return ApiKeyCreateResponse.model_validate(raw)

    def update(
        self,
        *,
        id: str,
        description: str | None = None,
        consumption_limit: dict[str, Any] | None = None,
        expires_at: str | None = None,
        limit_period: str | None = None,
        model_privacy: str | None = None,
        ip_allowlist: Sequence[str] | None = None,
    ) -> ApiKeyUpdateResponse:
        body = _update_body(
            id=id,
            description=description,
            consumption_limit=consumption_limit,
            expires_at=expires_at,
            limit_period=limit_period,
            model_privacy=model_privacy,
            ip_allowlist=ip_allowlist,
        )
        raw = self._client._request_json("PATCH", "/api_keys", json_body=body)
        return ApiKeyUpdateResponse.model_validate(raw)

    def delete(self, id: str) -> ApiKeyDeleteResponse:
        raw = self._client._request_json("DELETE", "/api_keys", params={"id": id})
        return ApiKeyDeleteResponse.model_validate(raw)

    def rate_limits(self) -> ApiKeyRateLimitsResponse:
        raw = self._client._request_json("GET", "/api_keys/rate_limits")
        return ApiKeyRateLimitsResponse.model_validate(raw)

    def rate_limits_log(self) -> ApiKeyRateLimitLogsResponse:
        raw = self._client._request_json("GET", "/api_keys/rate_limits/log")
        return ApiKeyRateLimitLogsResponse.model_validate(raw)

    def generate_web3_key_challenge(
        self,
        *,
        address: str | None = None,
        api_key_type: str | None = None,
    ) -> Web3KeyChallengeResponse:
        """Fetch a key-request challenge for a wallet.

        With ``address`` (a 0x-prefixed EVM address), ``data["message"]`` is a
        readable message bound to that wallet and to ``api_key_type``
        (``"INFERENCE"`` by default, or ``"ADMIN"``): sign it with
        ``personal_sign`` and pass ``data["token"]`` plus the signature to
        :meth:`generate_web3_key`, with the same ``api_key_type``. Each token
        mints one key.

        Without ``address`` you get a legacy token (sign the token itself;
        INFERENCE keys only). Venice stops accepting those on 2026-12-26, so
        that form emits a :class:`DeprecationWarning`. ``api_key_type``
        without ``address`` raises :class:`ValueError`.
        """
        params = _challenge_params(address, api_key_type)
        raw = self._client._request_json(
            "GET",
            "/api_keys/generate_web3_key",
            params=params,
            no_auth=True,
        )
        return Web3KeyChallengeResponse.model_validate(raw)

    def generate_web3_key(
        self,
        *,
        api_key_type: str,
        address: str,
        signature: str,
        token: str,
        description: str | None = None,
        consumption_limit: dict[str, Any] | None = None,
        expires_at: str | None = None,
        limit_period: str | None = None,
        model_privacy: str | None = None,
        ip_allowlist: Sequence[str] | None = None,
        safe_mode: bool | None = None,
    ) -> Web3KeyCreateResponse:
        body = _web3_create_body(
            api_key_type=api_key_type,
            address=address,
            signature=signature,
            token=token,
            description=description,
            consumption_limit=consumption_limit,
            expires_at=expires_at,
            limit_period=limit_period,
            model_privacy=model_privacy,
            ip_allowlist=ip_allowlist,
            safe_mode=safe_mode,
        )
        raw = self._client._request_json(
            "POST",
            "/api_keys/generate_web3_key",
            json_body=body,
            no_auth=True,
        )
        return Web3KeyCreateResponse.model_validate(raw)


__all__ = ["ApiKeysResource", "AsyncApiKeysResource"]
