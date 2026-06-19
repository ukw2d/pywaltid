"""
Walt.id Python SDK — async client for the Walt.id Community Stack.

Provides DID management, VC issuance (OID4VCI), and VP generation/verification
(OID4VP) against the walt.id Wallet, Issuer, and Verifier APIs.

Low-level adapters:
    WalletAPI    — wallet-api2 (port 7001): keys, DIDs, credential storage, VP signing
    IssuerAPI    — issuer-api2 (port 7002): OID4VCI credential offers + token exchange
    VerifierAPI  — verifier-api2 (port 7003): OID4VP session management + result polling

High-level facades (compose the adapters):
    CredentialIssuer    — issue EnterpriseAgentCredential SD-JWT VCs
    PresentationVerifier — challenge / prove / verify OID4VP flows

Structural protocols (for type-safe adapter replacement):
    WalletProtocol, IssuerProtocol, VerifierProtocol  (from ._protocols)

Quick start:
    from waltid import WalletAPI, IssuerAPI, VerifierAPI
    from waltid import CredentialIssuer, PresentationVerifier

    async with WalletAPI() as wallet, IssuerAPI() as issuer, VerifierAPI() as verifier:
        ci = CredentialIssuer(issuer=issuer, wallet=wallet)
        pv = PresentationVerifier(verifier=verifier, wallet=wallet)

Set WALTID_MOCK=true to bypass all HTTP calls and exercise the full flow
with hardcoded values (useful in CI and before the docker stack is running).
"""

from ._base import WaltidError
from ._protocols import IssuerProtocol, SessionStore, VerifierProtocol, WalletProtocol
from .config import WaltidSettings, settings
from .credentials import CredentialIssuer
from .issuer import IssuerAPI
from .models import (
    EnterpriseAgentCredential,
    OID4VPChallenge,
    VerifiablePresentation,
    VPVerificationResult,
)
from .presentations import InMemorySessionStore, PresentationVerifier
from .verifier import VerifierAPI
from .wallet import WalletAPI

__all__ = [
    # Settings
    "WaltidSettings",
    "settings",
    # Errors
    "WaltidError",
    # Low-level adapters
    "WalletAPI",
    "IssuerAPI",
    "VerifierAPI",
    # Structural protocols
    "WalletProtocol",
    "IssuerProtocol",
    "VerifierProtocol",
    "SessionStore",
    # High-level facades
    "CredentialIssuer",
    "PresentationVerifier",
    "InMemorySessionStore",
    # Models
    "EnterpriseAgentCredential",
    "OID4VPChallenge",
    "VerifiablePresentation",
    "VPVerificationResult",
]
