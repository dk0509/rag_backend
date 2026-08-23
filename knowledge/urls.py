from rest_framework.routers import DefaultRouter

from knowledge.views import DocumentViewSet, KnowledgeBaseViewSet

router = DefaultRouter()
router.register("knowledge-bases", KnowledgeBaseViewSet, basename="knowledge-base")
router.register("documents", DocumentViewSet, basename="document")

urlpatterns = router.urls
