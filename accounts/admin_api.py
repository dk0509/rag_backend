from datetime import timedelta

from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import filters, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Tenant, User
from accounts.permissions import IsSuperUser
from billing.models import CreditTransaction
from billing.serializers import CreditTransactionSerializer
from billing.services import grant_credits
from knowledge.models import Document, KnowledgeBase
from rag.models import QueryLog
from rag.services import _percentile, _queries_per_day
from rag_backend.pagination import StandardPagination


class AdminTenantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ("id", "name", "plan", "credits_balance", "created_at")
        read_only_fields = fields


class AdminUserSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "role", "permissions", "date_joined")
        read_only_fields = fields

    def get_permissions(self, obj):
        return obj.permission_codes()


class AdminQueryLogSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = QueryLog
        fields = ("id", "user_email", "query_text", "kb_ids", "latency_ms", "credits_charged", "created_at")
        read_only_fields = fields


class GrantCreditsSerializer(serializers.Serializer):
    amount = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=255)


class AdminTenantViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsSuperUser]
    serializer_class = AdminTenantSerializer
    queryset = Tenant.objects.all()
    filter_backends = [filters.SearchFilter]
    search_fields = ["name"]

    def get_queryset(self):
        qs = Tenant.objects.all()
        plan = self.request.query_params.get("plan")
        if plan in (Tenant.PLAN_FREE, Tenant.PLAN_PAID):
            qs = qs.filter(plan=plan)
        return qs

    def list(self, request):
        page = self.paginate_queryset(self.get_queryset())
        return self.get_paginated_response(AdminTenantSerializer(page, many=True).data)

    def retrieve(self, request, pk=None):
        tenant = self.get_object()
        paginator = StandardPagination()
        users = paginator.paginate_queryset(tenant.users.prefetch_related("permissions").order_by("id"), request)
        data = AdminTenantSerializer(tenant).data
        data["kb_count"] = KnowledgeBase.objects.filter(tenant=tenant).count()
        data["doc_count"] = Document.objects.filter(tenant=tenant).count()
        data["users"] = {
            "count": paginator.count,
            "next": paginator.get_next_link(),
            "previous": paginator.get_previous_link(),
            "results": AdminUserSerializer(users, many=True).data,
        }
        return Response(data)

    def partial_update(self, request, pk=None):
        tenant = self.get_object()
        plan = request.data.get("plan")
        if plan not in (Tenant.PLAN_FREE, Tenant.PLAN_PAID):
            raise ValidationError({"plan": "Must be free or paid."})
        tenant.plan = plan
        tenant.save(update_fields=["plan"])
        return Response(AdminTenantSerializer(tenant).data)

    @action(detail=True, methods=["get", "post"])
    def credits(self, request, pk=None):
        tenant = self.get_object()
        if request.method == "POST":
            serializer = GrantCreditsSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            grant_credits(tenant, serializer.validated_data["amount"], serializer.validated_data["reason"])
            tenant.refresh_from_db()
            return Response(AdminTenantSerializer(tenant).data)
        qs = tenant.credit_transactions.all()
        tx_type = request.query_params.get("type")
        if tx_type in (CreditTransaction.TYPE_GRANT, CreditTransaction.TYPE_DEDUCT):
            qs = qs.filter(type=tx_type)
        page = self.paginate_queryset(qs)
        return self.get_paginated_response(CreditTransactionSerializer(page, many=True).data)

    @action(detail=True, methods=["get"])
    def queries(self, request, pk=None):
        tenant = self.get_object()
        page = self.paginate_queryset(QueryLog.objects.filter(tenant=tenant))
        return self.get_paginated_response(AdminQueryLogSerializer(page, many=True).data)


def platform_analytics():
    now = timezone.now()
    logs = QueryLog.objects.all()
    latencies = list(logs.filter(created_at__gte=now - timedelta(days=30)).values_list("latency_ms", flat=True))
    granted = CreditTransaction.objects.filter(type=CreditTransaction.TYPE_GRANT).aggregate(total=Sum("amount"))["total"] or 0
    deducted = CreditTransaction.objects.filter(type=CreditTransaction.TYPE_DEDUCT).aggregate(total=Sum("amount"))["total"] or 0
    docs = Document.objects.all()
    top = (
        logs.filter(created_at__gte=now - timedelta(days=30))
        .values("tenant_id", "tenant__name")
        .annotate(query_count=Count("id"))
        .order_by("-query_count")[:5]
    )
    return {
        "tenant_count": Tenant.objects.count(),
        "credits_granted": granted,
        "credits_deducted": deducted,
        "queries_last_7_days": logs.filter(created_at__gte=now - timedelta(days=7)).count(),
        "queries_last_30_days": logs.filter(created_at__gte=now - timedelta(days=30)).count(),
        "ingests_last_7_days": docs.filter(created_at__gte=now - timedelta(days=7)).count(),
        "ingests_last_30_days": docs.filter(created_at__gte=now - timedelta(days=30)).count(),
        "queries_per_day": _queries_per_day(logs, 7),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "p95_latency_ms": _percentile(latencies, 0.95),
        "top_tenants": [
            {"id": row["tenant_id"], "name": row["tenant__name"], "query_count": row["query_count"]} for row in top
        ],
    }


class AnalyticsView(APIView):
    permission_classes = [IsAuthenticated, IsSuperUser]

    def get(self, request):
        return Response(platform_analytics())
