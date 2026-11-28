from django.urls import path

from apps.chat.views import AgentAguiView

urlpatterns = [
    path("agui", AgentAguiView.as_view(), name="chat-agui"),
]
