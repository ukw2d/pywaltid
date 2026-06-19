"""
OID4VP Verifiable Presentation flow — high-level facade.

Composes VerifierProtocol (session management) and WalletProtocol (VP signing)
for both sides of the OID4VP handshake.

Verifier side (challenge + verify):
  create_challenge()  → OID4VPChallenge
  verify()            → VPVerificationResult

Prover side (VP generation):
  generate_vp()       → VerifiablePresentation

In OID4VP direct_post mode the wallet POSTs the VP directly to the verifier's
response_uri. The relying party never handles the VP token — it polls its own
session store by state. wallet= is therefore only required for generate_vp().
"""

import logging

from ._protocols import SessionStore, VerifierProtocol, WalletProtocol
from .models import (
    EnterpriseAgentCredential,
    OID4VPChallenge,
    VerifiablePresentation,
    VPVerificationResult,
)
from .verifier import ENTERPRISE_AGENT_DCQL_QUERY

logger = logging.getLogger(__name__)


class InMemorySessionStore:
    """
    Default SessionStore: maps custom keys to verifier session states in memory.

    Satisfies SessionStore protocol. For persistent or distributed storage,
    swap in any backend that exposes async get/set/delete — e.g.:

        class RedisStore:
            async def get(self, key): return await redis.get(key)
            async def set(self, key, state): await redis.set(key, state)
            async def delete(self, key): await redis.delete(key)
    """

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    async def get(self, key: str) -> str | None:
        return self._data.get(key)

    async def set(self, key: str, state: str) -> None:
        self._data[key] = state

    async def delete(self, key: str) -> None:
        self._data.pop(key, None)


class PresentationVerifier:
    """OID4VP challenge creation, VP generation, and VP verification."""

    def __init__(
        self,
        verifier: VerifierProtocol,
        wallet: WalletProtocol | None = None,
        store: SessionStore | None = None,
    ) -> None:
        self._verifier = verifier
        self._wallet = wallet
        self._store = store

    # -- Verifier side --------------------------------------------------------

    async def create_challenge(
        self,
        key: str | None = None,
        dcql_query: dict | None = None,
    ) -> OID4VPChallenge:
        """
        Create a new OID4VP presentation request via the Verifier API.

        If key is provided the challenge state is stored under that key so
        get_session_status(key) can poll the verifier without the caller
        tracking the session state themselves.
        """
        challenge = await self._verifier.create_session(dcql_query or ENTERPRISE_AGENT_DCQL_QUERY)
        if key is not None:
            if self._store is None:
                raise RuntimeError("store= is required to bind a key — pass store= to PresentationVerifier")
            await self._store.set(key, challenge.state)
            logger.info("created challenge: key=%r nonce=%s state=%s", key, challenge.nonce, challenge.state)
        else:
            logger.info("created challenge: nonce=%s state=%s", challenge.nonce, challenge.state)
        return challenge

    async def get_session_status(self, key: str) -> VPVerificationResult | None:
        """
        Return the current OID4VP verification status for a custom key.

        Returns None if no session has been created for this key.
        Polls the verifier on every call — the caller may cache the result
        once verified=True if repeated network calls are undesirable.
        """
        if self._store is None:
            raise RuntimeError("store= is required to use get_session_status — pass store= to PresentationVerifier")
        state = await self._store.get(key)
        if state is None:
            return None
        return await self.verify(state=state)

    async def verify(self, state: str) -> VPVerificationResult:
        """
        Retrieve the VP verification result for a completed OID4VP session.

        In direct_post mode the wallet has already posted the VP to the verifier's
        response_uri. This polls the verifier's session store by state — the VP
        token itself never travels through this method or the calling application.
        """
        info = await self._verifier.get_session_info(state)

        status = info.get("status", "")
        verified = status == "SUCCESSFUL" and info.get("policy_results", {}).get("overallSuccess", False)

        holder_did: str | None = None
        credential: EnterpriseAgentCredential | None = None

        if verified:
            vc_policies = info.get("policy_results", {}).get("vc_policies", [])
            for policy in vc_policies:
                vd = policy.get("result", {}).get("verified_data", {})
                holder_did = holder_did or vd.get("sub")
                subject = vd.get("vc", {}).get("credentialSubject", {})
                if subject and not credential:
                    try:
                        credential = EnterpriseAgentCredential(
                            org_id=subject.get("org_id", ""),
                            org_name=subject.get("org_name", ""),
                            org_did=subject.get("org_did", ""),
                            agent_id=subject.get("agent_id", ""),
                            agent_did=subject.get("agent_did", subject.get("id", "")),
                            spending_limit=int(subject.get("spending_limit", 0)),
                        )
                    except Exception as exc:
                        logger.warning("could not parse credential claims: %s", exc)

        result = VPVerificationResult(
            verified=verified,
            holder_did=holder_did,
            credential=credential,
            error=info.get("error") if not verified else None,
        )
        logger.info("VP verification: verified=%s holder=%s", result.verified, result.holder_did)
        return result

    # -- Prover side ----------------------------------------------------------

    async def generate_vp(
        self,
        challenge: OID4VPChallenge,
        holder_did: str,
        credential_id: str,
    ) -> VerifiablePresentation:
        """
        Sign the challenge into a JWT VP using the holder's wallet.
        The wallet posts the VP directly to the verifier (direct_post mode).
        """
        if self._wallet is None:
            raise RuntimeError(
                "wallet is required to generate a VP — pass wallet= to PresentationVerifier"
            )
        vp_token = await self._wallet.prove_presentation(
            holder_did=holder_did,
            credential_ids=[credential_id],
            request_uri=challenge.presentation_request_uri,
        )
        transmitted = vp_token == "direct_post:transmitted" or self._wallet.is_mock
        logger.info(
            "presentation %s for state=%s",
            "transmitted" if transmitted else f"generated ({len(vp_token)} chars)",
            challenge.state,
        )
        return VerifiablePresentation(
            transmitted=transmitted,
            state=challenge.state,
            response_mode=challenge.response_mode,
            vp_token="" if transmitted else vp_token,
        )
