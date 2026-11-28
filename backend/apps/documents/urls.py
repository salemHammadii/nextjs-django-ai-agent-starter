from django.urls import path

from apps.documents.views import DocumentDetailView, DocumentFileView, DocumentListCreateView

urlpatterns = [
    path("documents", DocumentListCreateView.as_view(), name="document-list"),
    path("documents/<uuid:pk>", DocumentDetailView.as_view(), name="document-detail"),
    path("documents/<uuid:pk>/file", DocumentFileView.as_view(), name="document-file"),
]
