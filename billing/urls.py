from django.urls import path
from rest_framework.routers import DefaultRouter

from billing.views import CreditBalanceView, CreditTransactionViewSet

router = DefaultRouter()
router.register("credits/transactions", CreditTransactionViewSet, basename="credit-transaction")

urlpatterns = [
    path("credits/", CreditBalanceView.as_view(), name="credit-balance"),
] + router.urls
