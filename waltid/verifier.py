"""
Walt.id Verifier API adapter (port 7003) — OID4VP session management (API2).

Stateless — no authentication required. Satisfies VerifierProtocol.

Endpoints:
  POST /verification-session/create
  GET  /verification-session/{id}/request   (Authorization Request object — nonce)
  GET  /verification-session/{id}/info      (verification result)
"""

import base64
import json
import logging
import os
from uuid import uuid4

from ._base import BaseAPI, WaltidError
from .config import WaltidSettings, settings as default_settings
from ._payloads import (
    DcqlCredentialQuery,
    DcqlQuery,
    VerificationSessionCreateRequest,
    VerifierCoreFlow,
    VerifierUrlConfig,
)
from .models import OID4VPChallenge

logger = logging.getLogger(__name__)

_MOCK_SESSION_ID = "mock-session-id"


def _extract_nonce(request_object: str | dict) -> str:
    """
    Pull the `nonce` claim out of an OID4VP Authorization Request object.

    The request endpoint may return the object as a JWT (header.payload.signature,
    possibly unsigned) or as plain JSON. Signature is irrelevant here — walt.id
    binds and checks the nonce itself; we only mirror it for spec-faithful metadata.
    """
    if isinstance(request_object, dict):
        return str(request_object.get("nonce", ""))

    token = request_object.strip()
    # JWT form: decode the payload segment (base64url, no signature check).
    segments = token.split(".")
    if len(segments) >= 2:
        payload = segments[1]
        try:
            claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
            if isinstance(claims, dict) and claims.get("nonce"):
                return str(claims["nonce"])
        except Exception:
            pass
    # Plain JSON form.
    try:
        obj = json.loads(token)
        if isinstance(obj, dict) and obj.get("nonce"):
            return str(obj["nonce"])
    except Exception:
        pass
    return ""

def _mock_session_info() -> dict:
    org_did = os.getenv("AUTHORIZED_BUYER_ORG_DID", "did:key:mock-org-a")
    agent_did = os.getenv("AUTHORIZED_BUYER_AGENT_DID", "did:key:mock-agent-a")
    return {
        "status": "SUCCESSFUL",
        "policy_results": {
            "overallSuccess": True,
            "vc_policies": [
                {
                    "result": {
                        "verified_data": {
                            "sub": agent_did,
                            "vc": {
                                "credentialSubject": {
                                    "id": agent_did,
                                    "org_id": os.getenv("AUTHORIZED_BUYER_ORG_ID", "org-a"),
                                    "org_name": "Org A (Buyer)",
                                    "org_did": org_did,
                                    "agent_id": os.getenv("AUTHORIZED_BUYER_AGENT_ID", "procurement-agent"),
                                    "agent_did": agent_did,
                                    "spending_limit": 1_000_000,
                                }
                            },
                        }
                    }
                }
            ],
        },
    }

ENTERPRISE_AGENT_CREDENTIAL_TYPE = "EnterpriseAgentCredential"

ENTERPRISE_AGENT_DCQL_QUERY = DcqlQuery(
    credentials=[
        DcqlCredentialQuery(
            id="enterprise_agent_credential",
            format="jwt_vc_json",
            meta={"type_values": [[ENTERPRISE_AGENT_CREDENTIAL_TYPE]]},
        )
    ]
).model_dump()


class VerifierAPI(BaseAPI):
    """Low-level adapter for walt.id Verifier API2 (OID4VP)."""

    def __init__(self, cfg: WaltidSettings | None = None) -> None:
        cfg = cfg or default_settings
        super().__init__(
            base_url=cfg.verifier_url,
            timeout=cfg.timeout,
            max_retries=cfg.max_retries,
            mock=cfg.mock,
        )
        self._cfg = cfg

    async def create_session(self, dcql_query: dict) -> OID4VPChallenge:
        """
        Create a new OID4VP verification session via /verification-session/create.
        Returns a transport-neutral OID4VP challenge.
        """
        if self._mock:
            nonce = str(uuid4())
            authorization_request_uri = f"openid4vp://authorize?request_uri=mock&nonce={nonce}&state={_MOCK_SESSION_ID}"
            logger.info("[MOCK] create_session -> id=%s nonce=%s", _MOCK_SESSION_ID, nonce)
            return self._challenge_from_session(
                session_id=_MOCK_SESSION_ID,
                nonce=nonce,
                authorization_request_uri=authorization_request_uri,
                dcql_query=dcql_query,
            )

        result = await self._post(
            "/verification-session/create",
            VerificationSessionCreateRequest(
                flow_type="cross_device",
                core_flow=VerifierCoreFlow(dcql_query=DcqlQuery.model_validate(dcql_query)),
                url_config=VerifierUrlConfig(
                    url_host="openid4vp://authorize",
                    url_prefix=self._cfg.verifier_session_url.rstrip("/"),
                ),
            ).model_dump(),
        )
        if not isinstance(result, dict):
            raise WaltidError("verifier/create", 200, f"unexpected response: {result}")
        session_id = result.get("id") or result.get("sessionId")
        if not session_id:
            raise WaltidError("verifier/create", 200, f"unexpected response: {result}")
        logger.info("verification session created: id=%s", session_id)
        # The create response carries no nonce in API2 — it lives in the
        # by-reference request object. Fetch it so the surfaced challenge is
        # spec-faithful (non-fatal: walt.id still binds the nonce itself).
        nonce = result.get("nonce") or await self._fetch_request_nonce(session_id)
        return self._challenge_from_session(
            session_id=session_id,
            nonce=nonce,
            authorization_request_uri=(
                result.get("bootstrapAuthorizationRequestUrl")
                or result.get("fullAuthorizationRequestUrl")
                or ""
            ),
            dcql_query=dcql_query,
        )

    def _challenge_from_session(
        self,
        *,
        session_id: str,
        nonce: str,
        authorization_request_uri: str,
        dcql_query: dict,
    ) -> OID4VPChallenge:
        return OID4VPChallenge(
            nonce=nonce,
            state=session_id,
            presentation_request_uri=authorization_request_uri,
            response_mode="direct_post",
            credential_query=dcql_query,
        )

    async def _fetch_request_nonce(self, session_id: str) -> str:
        """
        Fetch the Authorization Request object for a session and return its nonce.

        Fetched against the host-accessible verifier_url using the session id —
        not the request_uri embedded in the bootstrap URL, which points at the
        docker-internal verifier host that only the wallet can resolve.
        Non-fatal: returns "" if the request cannot be fetched or parsed.
        """
        try:
            result = await self._get(f"/verification-session/{session_id}/request")
        except Exception as exc:
            logger.warning("could not fetch request object for nonce (%s) — proceeding", exc)
            return ""
        nonce = _extract_nonce(result)
        if not nonce:
            logger.warning("no nonce found in request object for session %s", session_id)
        return nonce

    async def get_session_info(self, session_id: str) -> dict:
        """
        Fetch the current verification result for a session from
        /verification-session/{id}/info. Returns a dict with status, policy_results.
        """
        if self._mock:
            return _mock_session_info()
        result = await self._get(f"/verification-session/{session_id}/info")
        return result if isinstance(result, dict) else {}
