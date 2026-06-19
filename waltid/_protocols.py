"""
Structural protocols for Walt.id API adapters (PEP 544 / typing.Protocol).

Use these protocols as type hints in high-level classes and application code
so the concrete adapters (WalletAPI, IssuerAPI, VerifierAPI) remain swappable
without forced inheritance. Any class that exposes the correct interface
satisfies the protocol — no subclassing required.

All three adapters are async context managers, so dunder methods are included.
"""

from typing import Any, Protocol, runtime_checkable

from .models import OID4VPChallenge


@runtime_checkable
class SessionStore(Protocol):
    """
    Maps arbitrary application keys (e.g. A2A context_id, user ID) to
    OID4VP verifier session states.

    Named async methods rather than dunders because Python has no async
    __setitem__ / __delitem__ syntax — this is the same interface used by
    aioredis, cashews, and aiocache for the same reason.

    Default implementation: InMemorySessionStore (waltid.presentations).
    """

    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, state: str) -> None: ...
    async def delete(self, key: str) -> None: ...


@runtime_checkable
class WalletProtocol(Protocol):
    """Contract for a Walt.id wallet adapter (key management, DID, VP signing)."""

    @property
    def is_mock(self) -> bool: ...

    async def __aenter__(self) -> "WalletProtocol": ...
    async def __aexit__(self, *_: Any) -> None: ...

    async def create_did(self, key_type: str = "Ed25519") -> str: ...
    async def import_credential(self, raw: str) -> str: ...
    async def receive_credential_offer(self, offer_url: str, holder_did: str) -> str: ...
    async def prove_presentation(
        self,
        holder_did: str,
        credential_ids: list[str],
        request_uri: str,
    ) -> str: ...


@runtime_checkable
class IssuerProtocol(Protocol):
    """Contract for a Walt.id credential issuer adapter (OID4VCI)."""

    @property
    def is_mock(self) -> bool: ...

    async def __aenter__(self) -> "IssuerProtocol": ...
    async def __aexit__(self, *_: Any) -> None: ...

    async def create_offer(
        self,
        credential_data: dict,
        holder_did: str,
        profile_id: str = "enterpriseAgentCredential",
        auth_method: str = "PRE_AUTHORIZED",
    ) -> str: ...


@runtime_checkable
class VerifierProtocol(Protocol):
    """Contract for a Walt.id verifier adapter (OID4VP)."""

    @property
    def is_mock(self) -> bool: ...

    async def __aenter__(self) -> "VerifierProtocol": ...
    async def __aexit__(self, *_: Any) -> None: ...

    async def create_session(self, dcql_query: dict) -> OID4VPChallenge: ...
    async def get_session_info(self, session_id: str) -> dict: ...
