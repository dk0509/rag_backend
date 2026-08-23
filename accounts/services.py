import hashlib
import secrets

from django.conf import settings
from django.db import transaction

from accounts.models import Tenant, User
from billing.services import grant_credits


def signup(email, password, tenant_name):
    with transaction.atomic():
        tenant = Tenant.objects.create(name=tenant_name)
        user = User.objects.create_user(email=email, password=password, tenant=tenant, role=User.ROLE_OWNER)
        grant_credits(tenant, settings.FREE_TIER_CREDITS, reason="free_tier_signup")
        tenant.refresh_from_db()
        return user


def _set_api_key(tenant):
    raw_key = f"rag_{secrets.token_urlsafe(32)}"
    tenant.api_key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    tenant.api_key_prefix = raw_key[:12]
    tenant.save(update_fields=["api_key_hash", "api_key_prefix"])
    return raw_key


def generate_api_key(tenant):
    if tenant.api_key_hash:
        raise ValueError("An API key already exists. Rotate it instead.")
    return _set_api_key(tenant)


def rotate_api_key(tenant):
    return _set_api_key(tenant)
