from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class TenantRateThrottle(SimpleRateThrottle):
    scope = "tenant"

    def get_cache_key(self, request, view):
        tenant = getattr(request, "tenant", None)
        ident = tenant.pk if tenant else (request.user.pk if request.user and request.user.is_authenticated else self.get_ident(request))
        return self.cache_format % {"scope": self.scope, "ident": ident}


class BurstUserRateThrottle(UserRateThrottle):
    scope = "user"
