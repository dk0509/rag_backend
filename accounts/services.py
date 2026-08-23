import hashlib
import secrets

from django.conf import settings
from django.db import transaction

from accounts.models import Permission, Tenant, User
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


def resolve_permissions(codes):
    codes = list(dict.fromkeys(codes or []))
    if not codes:
        return []
    perms = list(Permission.objects.filter(code__in=codes))
    found = {perm.code for perm in perms}
    missing = [code for code in codes if code not in found]
    if missing:
        raise ValueError(f"Unknown permissions: {', '.join(missing)}")
    return perms


def set_user_permissions(user, codes):
    user.permissions.set(resolve_permissions(codes))
    return user


def create_member(tenant, email, password, permissions=None):
    if User.objects.filter(email__iexact=email).exists():
        raise ValueError("A user with this email already exists.")
    user = User.objects.create_user(email=email.lower(), password=password, tenant=tenant, role=User.ROLE_MEMBER)
    set_user_permissions(user, permissions)
    return user


def update_member_permissions(actor, user, permissions):
    if user.tenant_id != actor.tenant_id: raise ValueError("User is not in this workspace.")
    if user.role == User.ROLE_OWNER: raise ValueError("Owner permissions cannot be changed.")
    set_user_permissions(user, permissions)
    return user


def remove_member(actor, user):
    if user.tenant_id != actor.tenant_id: raise ValueError("User is not in this workspace.")
    if user.role == User.ROLE_OWNER: raise ValueError("Cannot remove the tenant owner.")
    if user.pk == actor.pk: raise ValueError("Cannot remove yourself.")
    user.delete()
