from django.urls import path
from . import views
urlpatterns = [
    path('', views.ConversationListCreateView.as_view(), name='conversation-list'),
    path('<uuid:conversation_id>/messages/', views.MessageListCreateView.as_view(), name='message-list'),
    path('<uuid:conversation_id>/read/', views.MarkReadView.as_view(), name='mark-read'),
    path('<uuid:conversation_id>/archive/', views.ArchiveConversationView.as_view(), name='archive'),
    path('<uuid:conversation_id>/block/', views.BlockBuyerView.as_view(), name='block-buyer'),
    path('<uuid:conversation_id>/messages/<uuid:message_id>/', views.MessageDeleteView.as_view(), name='message-delete'),
    path('presence/<uuid:seller_id>/', views.PresenceView.as_view(), name='presence'),
]
