from rest_framework import serializers

from accounts.models import Tenant, User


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


class MeSerializer(serializers.ModelSerializer):
    tenant = TenantSerializer(read_only=True)

    class Meta:
        model = User
        fields = ("id", "email", "role", "is_superuser", "tenant")
        read_only_fields = fields


class APIKeyCreatedSerializer(serializers.Serializer):
    key = serializers.CharField()
    prefix = serializers.CharField()
