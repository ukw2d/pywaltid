"""
Walt.id Issuer API adapter (port 7002) — OID4VCI credential issuance (API2).

Stateless — no authentication required. Satisfies IssuerProtocol.

Endpoint: POST /issuer2/credential-offers

Issuance flow:
  1. create_offer()   → offer URL
  2. WalletAPI.receive_credential_offer()
       → token request + holder proof + credential fetch + wallet import
"""

import logging

from ._base import BaseAPI, WaltidError
from .config import WaltidSettings, settings as default_settings
from ._payloads import CredentialOfferRequest, IssuerRuntimeOverrides

logger = logging.getLogger(__name__)

_MOCK_OFFER_URL = "openid-credential-offer://mock?credential_offer=mock"
_PROFILE_ID = "enterpriseAgentCredential"


class IssuerAPI(BaseAPI):
    """Low-level adapter for walt.id Issuer API (supports v1 legacy and v2 API2)."""

    def __init__(self, cfg: WaltidSettings | None = None) -> None:
        cfg = cfg or default_settings
        super().__init__(
            base_url=cfg.issuer_url,
            timeout=cfg.timeout,
            max_retries=cfg.max_retries,
            mock=cfg.mock,
        )
        self._cfg = cfg

    # -- Offer creation -------------------------------------------------------

    async def create_offer(
        self,
        credential_data: dict,
        holder_did: str,
        profile_id: str = _PROFILE_ID,
        auth_method: str = "PRE_AUTHORIZED",
    ) -> str:
        """
        Create a credential offer. Returns the offer URL (openid-credential-offer://...).
        """
        if self._mock:
            logger.info("[MOCK] create_offer -> %s", _MOCK_OFFER_URL)
            return _MOCK_OFFER_URL

        result = await self._post(
            "/issuer2/credential-offers",
            CredentialOfferRequest(
                profileId=profile_id,
                authMethod=auth_method,
                valueMode="BY_VALUE",
                runtimeOverrides=IssuerRuntimeOverrides(credentialData=credential_data),
            ).model_dump(),
        )

        offer_url = (
            result
            if isinstance(result, str)
            else result.get(
                "offerUrl",
                result.get("credentialOfferUrl", result.get("credentialOffer", "")),
            )
        )
        if not offer_url:
            raise WaltidError("issuer/credential-offers", 200, f"no offerUrl in response: {result}")
        logger.info("credential offer: %s…", str(offer_url)[:80])
        return offer_url

