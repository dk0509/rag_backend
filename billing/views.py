from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsTenantUser, TenantScopedMixin
from billing.models import CreditTransaction
from billing.serializers import CreditTransactionSerializer


class CreditBalanceView(APIView):
    permission_classes = [IsAuthenticated, IsTenantUser]

    def get(self, request):
        tenant = request.tenant
        return Response({
            "credits_balance": tenant.credits_balance,
            "plan": tenant.plan,
            "api_key_prefix": tenant.api_key_prefix or None,
        })


class CreditTransactionViewSet(TenantScopedMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, IsTenantUser]
    serializer_class = CreditTransactionSerializer
    queryset = CreditTransaction.objects.all()

    def get_queryset(self):
        qs = super().get_queryset()
        tx_type = self.request.query_params.get("type")
        if tx_type in (CreditTransaction.TYPE_GRANT, CreditTransaction.TYPE_DEDUCT):
            qs = qs.filter(type=tx_type)
        return qs
