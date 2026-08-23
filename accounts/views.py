from django.conf import settings
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.permissions import IsTenantUser
from accounts.serializers import APIKeyCreatedSerializer, MeSerializer, SignupSerializer
from accounts.services import generate_api_key, rotate_api_key, signup


class AuthViewSet(viewsets.ViewSet):
    def get_permissions(self):
        if self.action == "signup":
            return [AllowAny()]
        return [IsAuthenticated()]

    @action(detail=False, methods=["post"])
    def signup(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = signup(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            tenant_name=serializer.validated_data["tenant_name"],
        )
        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "user": MeSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"])
    def me(self, request):
        return Response(MeSerializer(request.user).data)


class ConfigView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"api_base_url": settings.API_BASE_URL})


class APIKeyViewSet(viewsets.ViewSet):
    permission_classes = [IsTenantUser]

    def create(self, request):
        try:
            raw_key = generate_api_key(request.tenant)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        request.tenant.refresh_from_db()
        return Response(APIKeyCreatedSerializer({"key": raw_key, "prefix": request.tenant.api_key_prefix}).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"])
    def rotate(self, request):
        raw_key = rotate_api_key(request.tenant)
        request.tenant.refresh_from_db()
        return Response(APIKeyCreatedSerializer({"key": raw_key, "prefix": request.tenant.api_key_prefix}).data)
