from rest_framework import serializers

from billing.models import CreditTransaction


class CreditTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CreditTransaction
        fields = ("id", "amount", "type", "reason", "reference", "created_at")
        read_only_fields = fields
