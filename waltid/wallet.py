"""
Walt.id Wallet API adapter (port 7001, API2).

Manages authentication, DID operations, credential storage, and VP signing.
This is the single replaceable seam for key management — swap WalletAPI for a
native KMS or HSM adapter without touching CredentialIssuer or PresentationVerifier.
Satisfies WalletProtocol (structural, no inheritance required).
"""

import json
import logging
from typing import Any
import urllib.parse
from uuid import uuid4

from ._base import BaseAPI, WaltidError
from .config import WaltidSettings, settings as default_settings
from ._payloads import (
    CredentialImportRequest,
    DidCreateRequest,
    FetchCredentialRequest,
    KeyGenerateRequest,
    PresentCredentialRequest,
    RequestTokenRequest,
    SignProofRequest,
    WalletCreateRequest,
)

logger = logging.getLogger(__name__)

_MOCK_WALLET_ID = "mock-wallet-id"
_MOCK_VP_TOKEN = "eyJhbGciOiJFZERTQSJ9.mock-vp-payload.mock-signature"
_PRE_AUTH_GRANT = "urn:ietf:params:oauth:grant-type:pre-authorized_code"


class WalletAPI(BaseAPI):
    """Async context-manager adapter for walt.id wallet-api2."""

    def __init__(self, cfg: WaltidSettings | None = None) -> None:
        cfg = cfg or default_settings
        super().__init__(
            base_url=cfg.wallet_url,
            timeout=cfg.timeout,
            max_retries=cfg.max_retries,
            mock=cfg.mock,
        )
        self._cfg = cfg
        self._wallet_id: str | None = None
        self._did_key_ids: dict[str, str] = {}

    async def __aenter__(self) -> "WalletAPI":
        await super().__aenter__()
        await self._login()
        return self

    async def _login(self) -> None:
        if self._mock:
            self._wallet_id = _MOCK_WALLET_ID
            return
        result = await self._call("POST", "/wallet", json=WalletCreateRequest().model_dump())
        wallet_id = result.get("walletId") if isinstance(result, dict) else None
        if not wallet_id:
            raise WaltidError("wallet", 200, f"no walletId in response: {result}")
        self._wallet_id = wallet_id
        logger.debug("created wallet_id=%s", self._wallet_id)

    def _path(self, suffix: str) -> str:
        if not self._wallet_id:
            raise RuntimeError("use WalletAPI as an async context manager")
        return f"/wallet/{self._wallet_id}{suffix}"

    # -- DID operations -------------------------------------------------------

    async def create_did(self, key_type: str = "Ed25519") -> str:
        if self._mock:
            did = f"did:key:mock-{uuid4()}"
            self._did_key_ids[did] = f"mock-key-{uuid4()}"
            logger.info("[MOCK] create_did -> %s", did)
            return did

        key_result = await self._post(
            self._path("/keys/generate"),
            KeyGenerateRequest(keyType=key_type).model_dump(),
        )
        key_id = key_result if isinstance(key_result, str) else key_result.get("keyId", key_result.get("id", ""))
        if not key_id:
            raise WaltidError("wallet/keys/generate", 200, f"no keyId in response: {key_result}")

        did_result = await self._post(
            self._path("/dids/create"),
            DidCreateRequest(keyId=key_id).model_dump(),
        )
        did = did_result if isinstance(did_result, str) else did_result.get("did", did_result.get("id", ""))
        if not did:
            raise WaltidError("wallet/dids/create", 200, f"no DID in response: {did_result}")
        self._did_key_ids[did] = key_id
        logger.info("created DID: %s", did)
        return did

    # -- Credential operations ------------------------------------------------

    async def import_credential(self, raw: str) -> str:
        """Import a raw SD-JWT string into the wallet. Returns credential ID."""
        if self._mock:
            return "mock-credential-id"

        result = await self._post(
            self._path("/credentials/import"),
            CredentialImportRequest(rawCredential=raw).model_dump(),
        )
        if isinstance(result, str):
            return result
        if isinstance(result, list):
            return result[0].get("id", "")
        return result.get("id", raw[:40])

    async def receive_credential_offer(self, offer_url: str, holder_did: str) -> str:
        """
        Receive an OID4VCI credential offer through the wallet.

        API2 high-level receive currently fails against issuer-api2 metadata layout in
        this stack, so the wallet adapter performs the same standard sub-steps
        explicitly: token request, issuer nonce, wallet proof signing, credential
        fetch, and import. The issuer never redeems its own offer.
        """
        if self._mock:
            credential_id = f"mock-credential-{uuid4()}"
            logger.info("[MOCK] receive_credential_offer -> %s", credential_id)
            return credential_id

        offer = self._parse_by_value_offer(offer_url)
        grant = offer.get("grants", {}).get(_PRE_AUTH_GRANT, {})
        pre_authorized_code = grant.get("pre-authorized_code", "")
        if not pre_authorized_code:
            raise ValueError(f"no pre-authorized_code in offer grants: {offer}")

        credential_ids = offer.get("credential_configuration_ids", [])
        credential_configuration_id = credential_ids[0] if credential_ids else "EnterpriseAgentCredential_jwt_vc_json"
        issuer_base = (offer.get("credential_issuer") or self._cfg.issuer_credential_issuer_url).rstrip("/")
        key_id = self._did_key_ids.get(holder_did)
        if not key_id:
            raise ValueError(
                f"no wallet key id known for holder DID {holder_did}; create the DID through this WalletAPI "
                "session before receiving a cryptographically bound credential"
            )

        token = await self._post(
            self._path("/credentials/receive/request-token"),
            RequestTokenRequest(
                tokenEndpoint=f"{issuer_base}/token",
                preAuthorizedCode=pre_authorized_code,
                clientId="salvus-poc",
                redirectUri="http://localhost/callback",
            ).model_dump(),
        )
        access_token = token.get("accessToken") if isinstance(token, dict) else None
        if not access_token:
            raise WaltidError("wallet/credentials/receive/request-token", 200, f"no accessToken in response: {token}")

        nonce = await self._call(
            "POST",
            f"{self._cfg.issuer_url.rstrip('/')}/openid4vci/nonce",
            json={},
        )
        c_nonce = nonce.get("c_nonce") if isinstance(nonce, dict) else None
        if not c_nonce:
            raise WaltidError("issuer/nonce", 200, f"no c_nonce in response: {nonce}")

        proof = await self._post(
            self._path("/credentials/receive/sign-proof"),
            SignProofRequest(
                issuerUrl=issuer_base,
                nonce=c_nonce,
                did=holder_did,
                keyId=key_id,
            ).model_dump(),
        )
        proof_jwt = proof.get("proofJwt") if isinstance(proof, dict) else None
        if not proof_jwt:
            raise WaltidError("wallet/credentials/receive/sign-proof", 200, f"no proofJwt in response: {proof}")

        fetched = await self._post(
            self._path("/credentials/receive/fetch-credential"),
            FetchCredentialRequest(
                credentialEndpoint=f"{issuer_base}/credential",
                accessToken=access_token,
                credentialConfigurationId=credential_configuration_id,
                proofJwt=proof_jwt,
                clientId="salvus-poc",
            ).model_dump(),
        )
        raw_credentials = fetched.get("rawCredentials") if isinstance(fetched, dict) else None
        if not raw_credentials:
            raise WaltidError(
                "wallet/credentials/receive/fetch-credential",
                200,
                f"no rawCredentials in response: {fetched}",
            )
        return await self.import_credential(raw_credentials[0])

    def _parse_by_value_offer(self, offer_url: str) -> dict[str, Any]:
        parsed = urllib.parse.urlparse(offer_url)
        params = urllib.parse.parse_qs(parsed.query)
        if "credential_offer" not in params:
            raise ValueError("expected BY_VALUE OID4VCI offer containing credential_offer")
        return json.loads(urllib.parse.unquote(params["credential_offer"][0]))

    # -- VP operations --------------------------------------------------------

    async def prove_presentation(
        self,
        holder_did: str,
        credential_ids: list[str],
        request_uri: str,
    ) -> str:
        """
        Ask the wallet to satisfy an OID4VP presentation request (direct_post).

        The wallet selects the credential by matching the verifier's DCQL query, so
        credential_ids is part of the protocol contract but not sent in API2.
        """
        if self._mock:
            return f"{_MOCK_VP_TOKEN}.uri={request_uri[:20]}"

        key_id = self._did_key_ids.get(holder_did)
        if not key_id:
            raise ValueError(
                f"no wallet key id known for holder DID {holder_did}; create the DID through this WalletAPI "
                "session before presenting a credential"
            )
        result = await self._post(
            self._path("/credentials/present"),
            PresentCredentialRequest(
                requestUrl=request_uri,
                did=holder_did,
                keyId=key_id,
            ).model_dump(),
        )
        if isinstance(result, dict) and not result.get("transmission_success", False):
            raise WaltidError("wallet/credentials/present", 200, f"presentation not transmitted: {result}")
        return "direct_post:transmitted"
