import hashlib

from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from accounts.models import Tenant, User


class TenantJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        request.tenant = user.tenant
        return user, token


class APIKeyAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw_key = request.headers.get("X-API-Key")
        if not raw_key:
            return None
        digest = hashlib.sha256(raw_key.encode()).hexdigest()
        tenant = Tenant.objects.filter(api_key_hash=digest).exclude(api_key_hash="").first()
        if tenant is None:
            raise AuthenticationFailed("Invalid API key.")
        user = tenant.users.filter(role=User.ROLE_OWNER).order_by("id").first()
        if user is None:
            raise AuthenticationFailed("This tenant has no owner.")
        request.tenant = tenant
        return user, None
