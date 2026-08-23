from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import CanAddDocuments, CanManageKnowledgeBases, IsTenantUser, TenantScopedMixin
from knowledge.models import Document, KnowledgeBase
from knowledge.s3 import delete_object
from knowledge.serializers import CompleteUploadSerializer, DocumentSerializer, KnowledgeBaseSerializer, PresignSerializer
from knowledge.services import complete_document, presign_document
from knowledge.tasks import ingest_document


class KnowledgeBaseViewSet(TenantScopedMixin, viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsTenantUser]
    serializer_class = KnowledgeBaseSerializer
    queryset = KnowledgeBase.objects.all()
    filter_backends = [filters.SearchFilter]
    search_fields = ["name"]

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsTenantUser(), CanManageKnowledgeBases()]
        if self.action in ("presign", "complete"):
            return [IsAuthenticated(), IsTenantUser(), CanAddDocuments()]
        return [IsAuthenticated(), IsTenantUser()]

    def perform_create(self, serializer):
        serializer.save(tenant=self.request.tenant)

    @action(detail=True, methods=["post"], url_path="documents/presign")
    def presign(self, request, pk=None):
        kb = self.get_object()
        serializer = PresignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = presign_document(
            request.tenant, kb,
            filename=serializer.validated_data["filename"],
            content_type=serializer.validated_data["content_type"],
            size=serializer.validated_data["size"],
        )
        return Response(payload)

    @action(detail=True, methods=["post"], url_path="documents/complete")
    def complete(self, request, pk=None):
        kb = self.get_object()
        serializer = CompleteUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = complete_document(
            request.tenant, kb,
            key=serializer.validated_data["key"],
            filename=serializer.validated_data["filename"],
        )
        ingest_document.delay(document.id)
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="documents")
    def documents(self, request, pk=None):
        kb = self.get_object()
        qs = kb.documents.all()
        status_filter = request.query_params.get("status")
        search = request.query_params.get("search")
        if status_filter:
            qs = qs.filter(status=status_filter)
        if search:
            qs = qs.filter(filename__icontains=search)
        page = self.paginate_queryset(qs)
        serializer = DocumentSerializer(page, many=True)
        return self.get_paginated_response(serializer.data)


class DocumentViewSet(TenantScopedMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsTenantUser]
    serializer_class = DocumentSerializer
    queryset = Document.objects.all()

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAuthenticated(), IsTenantUser(), CanAddDocuments()]
        return [IsAuthenticated(), IsTenantUser()]

    def perform_destroy(self, instance):
        delete_object(instance.s3_key)
        instance.delete()
