"""Typed Walt.id request payloads used by SDK adapters."""

from typing import Any

from pydantic import BaseModel, Field


class IssuerRuntimeOverrides(BaseModel):
    credentialData: dict[str, Any]


class CredentialOfferRequest(BaseModel):
    profileId: str
    authMethod: str
    valueMode: str
    runtimeOverrides: IssuerRuntimeOverrides


class WalletCreateRequest(BaseModel):
    noDidStore: bool = False


class KeyGenerateRequest(BaseModel):
    keyType: str


class DidCreateRequest(BaseModel):
    method: str = "key"
    keyId: str


class CredentialImportRequest(BaseModel):
    rawCredential: str
    label: str = "EnterpriseAgentCredential"


class RequestTokenRequest(BaseModel):
    tokenEndpoint: str
    preAuthorizedCode: str
    clientId: str
    redirectUri: str


class SignProofRequest(BaseModel):
    issuerUrl: str
    nonce: str
    did: str
    keyId: str


class FetchCredentialRequest(BaseModel):
    credentialEndpoint: str
    accessToken: str
    credentialConfigurationId: str
    proofJwt: str
    clientId: str


class PresentCredentialRequest(BaseModel):
    requestUrl: str
    did: str
    keyId: str
    runPolicies: bool = False


class DcqlCredentialQuery(BaseModel):
    id: str
    format: str
    multiple: bool = False
    meta: dict[str, Any] = Field(default_factory=dict)
    require_cryptographic_holder_binding: bool = True


class DcqlQuery(BaseModel):
    credentials: list[DcqlCredentialQuery]


class VerifierCoreFlow(BaseModel):
    dcql_query: DcqlQuery
    signed_request: bool = False
    encrypted_response: bool = False
    policies: dict[str, Any] = Field(default_factory=dict)


class VerifierUrlConfig(BaseModel):
    url_host: str
    url_prefix: str


class VerificationSessionCreateRequest(BaseModel):
    flow_type: str
    core_flow: VerifierCoreFlow
    url_config: VerifierUrlConfig
