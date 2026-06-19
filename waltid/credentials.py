"""
OID4VCI credential issuance — high-level facade.

Composes IssuerProtocol (offer creation) and WalletProtocol (wallet-owned
credential receive with holder proof) to issue an EnterpriseAgentCredential
SD-JWT VC in a single call.
"""

import logging
from uuid import uuid4

from ._protocols import IssuerProtocol, WalletProtocol
from .models import CredentialSubject, EnterpriseAgentCredential, VerifiableCredentialData

logger = logging.getLogger(__name__)

_CREDENTIAL_TYPE = "EnterpriseAgentCredential"


class CredentialIssuer:
    """Issue EnterpriseAgentCredential VCs via OID4VCI."""

    def __init__(self, issuer: IssuerProtocol, wallet: WalletProtocol) -> None:
        self._issuer = issuer
        self._wallet = wallet

    async def issue(self, holder_did: str, claims: EnterpriseAgentCredential) -> str:
        """
        Issue an EnterpriseAgentCredential SD-JWT VC to holder_did.
        Returns the credential ID as stored in the wallet.
        """
        credential_data = VerifiableCredentialData(
            context=["https://www.w3.org/2018/credentials/v1"],
            type=["VerifiableCredential", _CREDENTIAL_TYPE],
            id=f"urn:uuid:{uuid4()}",
            credentialSubject=CredentialSubject(id=holder_did, **claims.model_dump()),
        ).model_dump(by_alias=True)

        offer_url = await self._issuer.create_offer(
            credential_data=credential_data,
            holder_did=holder_did,
        )
        credential_id = await self._wallet.receive_credential_offer(
            offer_url=offer_url,
            holder_did=holder_did,
        )
        logger.info("credential stored: %s", credential_id)
        return credential_id
