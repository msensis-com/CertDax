import json

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, visible_group_ids
from app.database import get_db
from app.models.ca_group_account import CaGroupAccount
from app.models.certificate import Certificate, CertificateAuthority
from app.models.provider import DnsProvider
from app.models.user import User
from app.schemas.provider import (
    CertificateAuthorityCreate,
    CertificateAuthorityResponse,
    DnsProviderCreate,
    DnsProviderResponse,
    DnsProviderUpdate,
)
from app.services import secret_store

router = APIRouter()


# Certificate Authorities

@router.get("/cas", response_model=list[CertificateAuthorityResponse])
def list_cas(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cas = db.query(CertificateAuthority).filter(
        or_(
            CertificateAuthority.group_id.in_(visible_group_ids(db, user, "providers")),
            CertificateAuthority.group_id.is_(None),
        ),
        CertificateAuthority.is_active == True,
    ).order_by(CertificateAuthority.name).all()

    # Load per-group overrides for global CAs
    global_ca_ids = [ca.id for ca in cas if ca.group_id is None]
    overrides: dict[int, CaGroupAccount] = {}
    if global_ca_ids:
        rows = db.query(CaGroupAccount).filter(
            CaGroupAccount.ca_id.in_(global_ca_ids),
            CaGroupAccount.group_id == user.group_id,
        ).all()
        overrides = {r.ca_id: r for r in rows}

    result = []
    for ca in cas:
        resp = CertificateAuthorityResponse.model_validate(ca)
        override = overrides.get(ca.id)
        if ca.group_id is None and override:
            resp.contact_email = override.contact_email
            resp.has_account = override.account_url is not None
        elif ca.group_id is None:
            # Global CA with no group override yet — show blank
            resp.contact_email = None
            resp.has_account = False
        else:
            resp.has_account = ca.account_url is not None
        resp.has_eab = ca.eab_kid is not None
        resp.is_global = ca.group_id is None
        result.append(resp)
    return result


@router.post("/cas", response_model=CertificateAuthorityResponse)
def create_ca(
    req: CertificateAuthorityCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    existing = (
        db.query(CertificateAuthority)
        .filter(CertificateAuthority.directory_url == req.directory_url)
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="CA with this URL already exists")

    ca = CertificateAuthority(
        name=req.name,
        directory_url=req.directory_url,
        is_staging=req.is_staging,
        contact_email=req.contact_email,
        eab_kid=secret_store.wrap_with_transit(req.eab_kid) if req.eab_kid else None,
        eab_hmac_key=secret_store.wrap_with_transit(req.eab_hmac_key) if req.eab_hmac_key else None,
        group_id=user.group_id,
    )
    db.add(ca)
    db.commit()
    db.refresh(ca)
    resp = CertificateAuthorityResponse.model_validate(ca)
    resp.has_eab = ca.eab_kid is not None
    resp.is_global = ca.group_id is None
    return resp


@router.put("/cas/{ca_id}", response_model=CertificateAuthorityResponse)
def update_ca(
    ca_id: int,
    req: CertificateAuthorityCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ca = (
        db.query(CertificateAuthority)
        .filter(
            CertificateAuthority.id == ca_id,
            or_(
                CertificateAuthority.group_id.in_(visible_group_ids(db, user, "providers")),
                CertificateAuthority.group_id.is_(None),
            ),
        )
        .first()
    )
    if not ca:
        raise HTTPException(status_code=404, detail="CA not found")

    if ca.group_id is None:
        # Global CA — save email to per-group override, don't modify the CA itself
        override = db.query(CaGroupAccount).filter(
            CaGroupAccount.ca_id == ca.id,
            CaGroupAccount.group_id == user.group_id,
        ).first()
        if not override:
            override = CaGroupAccount(ca_id=ca.id, group_id=user.group_id)
            db.add(override)
        override.contact_email = req.contact_email
        db.commit()
        db.refresh(ca)
        resp = CertificateAuthorityResponse.model_validate(ca)
        resp.contact_email = override.contact_email
        resp.has_account = override.account_url is not None
    else:
        ca.name = req.name
        ca.directory_url = req.directory_url
        ca.is_staging = req.is_staging
        ca.contact_email = req.contact_email
        if req.eab_kid:
            ca.eab_kid = secret_store.wrap_with_transit(req.eab_kid)
        if req.eab_hmac_key:
            ca.eab_hmac_key = secret_store.wrap_with_transit(req.eab_hmac_key)
        db.commit()
        db.refresh(ca)
        resp = CertificateAuthorityResponse.model_validate(ca)
        resp.has_account = ca.account_url is not None

    resp.has_eab = ca.eab_kid is not None
    resp.is_global = ca.group_id is None
    return resp


@router.delete("/cas/{ca_id}")
def delete_ca(
    ca_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ca = (
        db.query(CertificateAuthority)
        .filter(
            CertificateAuthority.id == ca_id,
            CertificateAuthority.group_id.in_(visible_group_ids(db, user, "providers")),
        )
        .first()
    )
    if not ca:
        raise HTTPException(status_code=404, detail="CA not found")

    if ca.group_id is None:
        raise HTTPException(status_code=403, detail="Global CAs cannot be deleted")

    cert_count = (
        db.query(Certificate)
        .filter(Certificate.ca_id == ca_id)
        .count()
    )
    if cert_count > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete: {cert_count} certificate(s) still reference this CA",
        )

    db.delete(ca)
    db.commit()
    return {"detail": "Certificate authority deleted"}


# DNS Providers

@router.get("/dns", response_model=list[DnsProviderResponse])
def list_dns_providers(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    providers = db.query(DnsProvider).filter(DnsProvider.group_id.in_(visible_group_ids(db, user, "providers"))).order_by(DnsProvider.name).all()
    return [DnsProviderResponse.model_validate(p) for p in providers]


@router.post("/dns", response_model=DnsProviderResponse)
def create_dns_provider(
    req: DnsProviderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    provider = DnsProvider(
        name=req.name,
        provider_type=req.provider_type,
        credentials_encrypted=None,
        group_id=user.group_id,
    )
    db.add(provider)
    db.flush()  # assign id before writing to Vault
    if req.credentials:
        provider.credentials_encrypted = secret_store.store_provider_credentials(
            provider.id, json.dumps(req.credentials)
        )
    db.commit()
    db.refresh(provider)
    return DnsProviderResponse.model_validate(provider)


@router.put("/dns/{provider_id}", response_model=DnsProviderResponse)
def update_dns_provider(
    provider_id: int,
    req: DnsProviderUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    provider = db.query(DnsProvider).filter(DnsProvider.id == provider_id, DnsProvider.group_id.in_(visible_group_ids(db, user, "providers"))).first()
    if not provider:
        raise HTTPException(status_code=404, detail="DNS provider not found")

    if req.name is not None:
        provider.name = req.name
    if req.credentials is not None:
        provider.credentials_encrypted = secret_store.store_provider_credentials(
            provider.id, json.dumps(req.credentials)
        )
    if req.is_active is not None:
        provider.is_active = req.is_active

    db.commit()
    db.refresh(provider)
    return DnsProviderResponse.model_validate(provider)


@router.delete("/dns/{provider_id}")
def delete_dns_provider(
    provider_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    provider = db.query(DnsProvider).filter(DnsProvider.id == provider_id, DnsProvider.group_id.in_(visible_group_ids(db, user, "providers"))).first()
    if not provider:
        raise HTTPException(status_code=404, detail="DNS provider not found")

    secret_store.delete_provider_credentials(provider.id)
    db.delete(provider)
    db.commit()
    return {"detail": "DNS provider deleted"}


# ---------------------------------------------------------------------
# acme-dns helper: POST /register against an acme-dns server
# ---------------------------------------------------------------------
#
# joohoi/acme-dns (and any compatible server) hands out per-account
# credentials via an unauthenticated ``POST /register`` endpoint. The
# response carries ``username``, ``password``, ``subdomain`` (UUID),
# and ``fulldomain`` — exactly the four values a CertDax operator
# needs to fill in on the Providers form, plus the CNAME target.
#
# Doing the call from the backend instead of the browser sidesteps
# CORS (acme-dns servers don't ship CORS headers), lets us reach
# acme-dns hosts that aren't browser-routable, and keeps the action
# behind the dashboard's auth.

class AcmeDnsRegisterRequest(BaseModel):
    api_base: str
    allowfrom: list[str] | None = None


class AcmeDnsRegisterResponse(BaseModel):
    username: str
    password: str
    subdomain: str
    fulldomain: str


@router.post("/dns/acmedns/register", response_model=AcmeDnsRegisterResponse)
async def register_acmedns_account(
    req: AcmeDnsRegisterRequest,
    user: User = Depends(get_current_user),
):
    api_base = req.api_base.strip().rstrip("/")
    if not api_base:
        raise HTTPException(status_code=400, detail="api_base is required")
    if not (api_base.startswith("http://") or api_base.startswith("https://")):
        raise HTTPException(
            status_code=400,
            detail="api_base must start with http:// or https://",
        )

    payload: dict = {}
    if req.allowfrom:
        payload["allowfrom"] = req.allowfrom

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(f"{api_base}/register", json=payload)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach acme-dns server: {exc}",
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=502,
            detail=f"acme-dns /register returned HTTP {resp.status_code}: {resp.text[:200]}",
        )

    try:
        data = resp.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail="acme-dns /register returned non-JSON response",
        ) from exc

    missing = [k for k in ("username", "password", "subdomain", "fulldomain") if not data.get(k)]
    if missing:
        raise HTTPException(
            status_code=502,
            detail=f"acme-dns /register response missing fields: {', '.join(missing)}",
        )

    return AcmeDnsRegisterResponse(
        username=data["username"],
        password=data["password"],
        subdomain=data["subdomain"],
        fulldomain=data["fulldomain"],
    )
