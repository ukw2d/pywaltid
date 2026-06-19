"""Public Pydantic v2 models for credentials and presentations."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EnterpriseAgentCredential(BaseModel):
    """SD-JWT VC claims for an enterprise AI agent identity."""

    org_id: str
    org_name: str
    org_did: str = ""
    agent_id: str
    agent_did: str = ""
    spending_limit: int = Field(
        description="Maximum spend authorized per transaction (USD cents)"
    )


class CredentialSubject(BaseModel):
    """Credential subject with an extensible claim set."""

    model_config = ConfigDict(extra="allow")

    id: str


class VerifiableCredentialData(BaseModel):
    """Unsigned VC payload passed to the issuer profile runtime overrides."""

    model_config = ConfigDict(populate_by_name=True)

    context: list[str] = Field(alias="@context")
    type: list[str]
    id: str
    credentialSubject: CredentialSubject


class OID4VPChallenge(BaseModel):
    """Transport-neutral OID4VP verifier challenge/service response."""

    nonce: str
    state: str = Field(
        description="Verifier session ID, used to retrieve the verification result"
    )
    presentation_request_uri: str = Field(
        description="Wallet authorization request URI, often openid4vp://authorize?...request_uri=..."
    )
    response_mode: str = Field(
        default="direct_post",
        description="OID4VP response mode expected by the verifier",
    )
    credential_query: dict[str, Any] = Field(
        default_factory=dict,
        description="Credential query requested by the verifier, usually DCQL",
    )

    @property
    def session_id(self) -> str:
        return self.state

    @property
    def authorization_request_uri(self) -> str:
        return self.presentation_request_uri


class VerifiablePresentation(BaseModel):
    """Result of wallet-side OID4VP presentation handling."""

    transmitted: bool = Field(
        default=False,
        description="True when the wallet transmitted the Authorization Response to the verifier",
    )
    state: str = Field(default="", description="Verifier session/state this presentation answers")
    response_mode: str = Field(default="direct_post")
    vp_token: str = Field(
        default="",
        description="Legacy/local VP token value when the wallet returns one instead of direct_post transmission",
    )


class VPVerificationResult(BaseModel):
    """Result of verifying an OID4VP verifier session."""

    verified: bool
    holder_did: str | None = None
    credential: EnterpriseAgentCredential | None = None
    error: str | None = None
