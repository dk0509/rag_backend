import json

from django.http import StreamingHttpResponse
from rest_framework import filters, mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsTenantUser
from rag.models import Conversation
from rag.serializers import ConversationSerializer, MessageSerializer, QuerySerializer
from rag.services import list_messages, run_query, tenant_usage


class ConversationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsTenantUser]
    serializer_class = ConversationSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ["title"]

    def get_queryset(self):
        return Conversation.objects.filter(tenant=self.request.tenant, user=self.request.user)

    @action(detail=True, methods=["get"])
    def messages(self, request, pk=None):
        conversation = self.get_object()
        page, next_before, has_more = list_messages(conversation, request.query_params.get("limit"), request.query_params.get("before"))
        return Response({"results": MessageSerializer(page, many=True).data, "next_before": next_before, "has_more": has_more})


class UsageView(APIView):
    permission_classes = [IsAuthenticated, IsTenantUser]

    def get(self, request):
        return Response(tenant_usage(request.tenant))


class QueryView(APIView):
    permission_classes = [IsAuthenticated, IsTenantUser]

    def post(self, request):
        serializer = QuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        payload = run_query(
            request.tenant, request.user, data["question"],
            conversation_id=data.get("conversation_id"), kb_ids=data.get("knowledge_base_ids") or [],
            top_k=data.get("top_k"), threshold=data.get("similarity_threshold"),
            request_id=getattr(request, "request_id", ""),
        )
        return Response(payload)


class QueryStreamView(APIView):
    permission_classes = [IsAuthenticated, IsTenantUser]

    def post(self, request):
        serializer = QuerySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        events = run_query(
            request.tenant, request.user, data["question"],
            conversation_id=data.get("conversation_id"), kb_ids=data.get("knowledge_base_ids") or [],
            top_k=data.get("top_k"), threshold=data.get("similarity_threshold"),
            stream=True, request_id=getattr(request, "request_id", ""),
        )

        def event_stream():
            for event, payload in events:
                yield f"event: {event}\ndata: {json.dumps(payload)}\n\n"

        response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response
