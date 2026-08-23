from rest_framework import serializers

from accounts.models import Permission, Tenant, User


class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    tenant_name = serializers.CharField(max_length=120)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value.lower()


class TenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ("id", "name", "plan", "credits_balance", "api_key_prefix", "created_at")
        read_only_fields = fields


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ("code", "name")
        read_only_fields = fields


class MeSerializer(serializers.ModelSerializer):
    tenant = TenantSerializer(read_only=True)
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "role", "is_superuser", "permissions", "tenant")
        read_only_fields = fields

    def get_permissions(self, obj):
        return obj.permission_codes()


class MemberSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "role", "permissions")
        read_only_fields = fields

    def get_permissions(self, obj):
        return obj.permission_codes()


class CreateMemberSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    permissions = serializers.ListField(child=serializers.SlugField(), required=False, default=list)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value.lower()

    def validate_permissions(self, value):
        codes = list(dict.fromkeys(value))
        found = set(Permission.objects.filter(code__in=codes).values_list("code", flat=True))
        missing = [code for code in codes if code not in found]
        if missing:
            raise serializers.ValidationError(f"Unknown permissions: {', '.join(missing)}")
        return codes


class UpdateMemberSerializer(serializers.Serializer):
    permissions = serializers.ListField(child=serializers.SlugField())

    def validate_permissions(self, value):
        codes = list(dict.fromkeys(value))
        found = set(Permission.objects.filter(code__in=codes).values_list("code", flat=True))
        missing = [code for code in codes if code not in found]
        if missing:
            raise serializers.ValidationError(f"Unknown permissions: {', '.join(missing)}")
        return codes


class APIKeyCreatedSerializer(serializers.Serializer):
    key = serializers.CharField()
    prefix = serializers.CharField()
