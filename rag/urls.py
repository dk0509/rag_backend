from django.urls import path
from rest_framework.routers import DefaultRouter

from rag.views import ConversationViewSet, QueryStreamView, QueryView, UsageView

router = DefaultRouter()
router.register("conversations", ConversationViewSet, basename="conversation")

urlpatterns = [
    path("query/", QueryView.as_view(), name="query"),
    path("query/stream/", QueryStreamView.as_view(), name="query-stream"),
    path("usage/", UsageView.as_view(), name="usage"),
] + router.urls
