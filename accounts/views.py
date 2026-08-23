from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import Permission
from accounts.permissions import IsTenantOwner, IsTenantUser
from accounts.serializers import APIKeyCreatedSerializer, CreateMemberSerializer, MeSerializer
from accounts.serializers import MemberSerializer, PermissionSerializer, SignupSerializer, UpdateMemberSerializer
from accounts.services import create_member, generate_api_key, remove_member, rotate_api_key
from accounts.services import signup, update_member_permissions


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


class PermissionCatalogView(APIView):
    permission_classes = [IsAuthenticated, IsTenantUser]

    def get(self, request):
        return Response(PermissionSerializer(Permission.objects.all(), many=True).data)


class MemberViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsTenantOwner]
    serializer_class = MemberSerializer

    def get_queryset(self):
        return self.request.tenant.users.prefetch_related("permissions").order_by("id")

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(MemberSerializer(page, many=True).data)

    def create(self, request):
        serializer = CreateMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = create_member(request.tenant, **serializer.validated_data)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(MemberSerializer(user).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        user = get_object_or_404(self.get_queryset(), pk=pk)
        serializer = UpdateMemberSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            user = update_member_permissions(request.user, user, **serializer.validated_data)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(MemberSerializer(user).data)

    def destroy(self, request, pk=None):
        user = get_object_or_404(self.get_queryset(), pk=pk)
        try:
            remove_member(request.user, user)
        except ValueError as exc:
            raise ValidationError({"detail": str(exc)}) from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class APIKeyViewSet(viewsets.ViewSet):
    permission_classes = [IsTenantOwner]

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
