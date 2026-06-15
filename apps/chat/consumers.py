import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone
from .models import Conversation, Message
from apps.users.models import CustomUser
from django.db.models import Q

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.conversation_id = self.scope['url_route']['kwargs']['conversation_id']
        self.room = f'chat_{self.conversation_id}'
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close(); return
        if not await self.in_conv(user, self.conversation_id):
            await self.close(); return
        await self.channel_layer.group_add(self.room, self.channel_name)
        await self.accept()
        await self.set_active(user)

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.room, self.channel_name)

    async def receive(self, text_data):
        user = self.scope.get('user')
        if not user or not user.is_authenticated: return
        data = json.loads(text_data)
        content = data.get('content', '').strip()
        if not content: return
        msg = await self.save_msg(user, self.conversation_id, content, data.get('message_type', 'text'))
        await self.set_active(user)
        await self.channel_layer.group_send(self.room, {
            'type': 'chat_message', 'id': str(msg.id),
            'sender_id': str(user.id), 'sender_name': user.display_name or user.email,
            'content': msg.content, 'message_type': msg.message_type,
            'created_at': msg.created_at.isoformat(),
        })

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({k: event[k] for k in ['id','sender_id','sender_name','content','message_type','created_at']}))

    @database_sync_to_async
    def in_conv(self, user, conv_id):
        return Conversation.objects.filter(Q(buyer=user)|Q(seller=user), id=conv_id).exists()

    @database_sync_to_async
    def save_msg(self, user, conv_id, content, msg_type):
        conv = Conversation.objects.get(id=conv_id)
        msg = Message.objects.create(conversation=conv, sender=user, content=content, message_type=msg_type)
        conv.last_message_at = timezone.now()
        conv.save(update_fields=['last_message_at'])
        return msg

    @database_sync_to_async
    def set_active(self, user):
        CustomUser.objects.filter(id=user.id).update(last_active=timezone.now())
