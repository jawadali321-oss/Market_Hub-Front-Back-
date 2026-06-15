from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone
from django.db.models import Q
from .models import Conversation, Message
from apps.users.models import CustomUser

BANNED = ['spam','scam','fraud','abuse','cheat','fake','hack','phish']

def is_profane(text):
    try:
        from better_profanity import profanity
        if profanity.contains_profanity(text):
            return True
    except Exception:
        pass
    return any(w in text.lower() for w in BANNED)

def send_push(user, title, body):
    try:
        import json, os, firebase_admin
        from firebase_admin import credentials, messaging
        if not firebase_admin._apps:
            sa = json.loads(os.environ.get('FIREBASE_SERVICE_ACCOUNT_JSON','{}'))
            firebase_admin.initialize_app(credentials.Certificate(sa))
        from apps.notifications.models import UserDevice
        for token in UserDevice.objects.filter(user=user, is_active=True).values_list('fcm_token', flat=True):
            if token:
                try:
                    messaging.send(messaging.Message(
                        notification=messaging.Notification(title=title, body=body),
                        data={'type':'chat'}, token=token))
                except Exception:
                    pass
    except Exception:
        pass

class ConversationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        if user.role == 'seller':
            convs = Conversation.objects.filter(seller=user).select_related('buyer','seller').order_by('-last_message_at')
        else:
            convs = Conversation.objects.filter(buyer=user).select_related('buyer','seller').order_by('-last_message_at')
        data = []
        for c in convs:
            last_msg = c.messages.last()
            other = c.seller if user.role == 'buyer' else c.buyer
            la = getattr(other, 'last_active', None)
            is_online = bool(la and (timezone.now() - la).total_seconds() < 60)
            data.append({
                'id': str(c.id),
                'other_user': {'id': str(other.id), 'name': other.display_name or other.email,
                    'avatar': other.avatar_url or '', 'is_online': is_online, 'last_active': la},
                'product_id': str(c.product_id) if c.product_id else None,
                'order_id': str(c.order_id) if c.order_id else None,
                'last_message': '[Image]' if last_msg and last_msg.message_type == 'image' else (last_msg.content if last_msg else None),
                'last_message_at': c.last_message_at,
                'unread_count': c.unread_count(user),
                'is_archived': c.is_archived_by_seller if user.role == 'seller' else c.is_archived_by_buyer,
            })
        return Response({'success': True, 'data': data, 'error': None, 'pagination': None})

    def post(self, request):
        user = request.user
        seller_id = request.data.get('seller_id')
        if not seller_id:
            return Response({'success': False, 'data': None, 'error': 'seller_id required.', 'pagination': None}, status=400)
        try:
            seller = CustomUser.objects.get(id=seller_id, role='seller')
        except CustomUser.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Seller not found.', 'pagination': None}, status=404)
        if user.id == seller.id:
            return Response({'success': False, 'data': None, 'error': 'Cannot chat with yourself.', 'pagination': None}, status=400)
        conv, created = Conversation.objects.get_or_create(
            buyer=user, seller=seller, product_id=request.data.get('product_id'),
            defaults={'order_id': request.data.get('order_id')})
        return Response({'success': True, 'data': {'id': str(conv.id), 'created': created,
            'seller': {'id': str(seller.id), 'name': seller.display_name or seller.email, 'avatar': seller.avatar_url or ''}},
            'error': None, 'pagination': None}, status=201 if created else 200)

class MessageListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, conversation_id):
        user = request.user
        try:
            conv = Conversation.objects.get(Q(buyer=user)|Q(seller=user), id=conversation_id)
        except Conversation.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Not found.', 'pagination': None}, status=404)
        conv.messages.filter(is_read=False).exclude(sender=user).update(is_read=True)
        CustomUser.objects.filter(id=user.id).update(last_active=timezone.now())
        msgs = list(reversed(list(conv.messages.select_related('sender', 'reply_to__sender').filter(is_deleted_for_sender=False).order_by('-created_at')[:200])))
        data = [{'id': str(m.id), 'sender_id': str(m.sender.id),
            'sender_name': m.sender.display_name or m.sender.email,
            'content': m.content, 'message_type': m.message_type,
            'is_read': m.is_read, 'created_at': m.created_at,
            'image_url': "http://192.168.10.9:8002" + m.image.url if m.image else None,
            'product_id': str(m.product_id) if m.product_id else None,
            'product_snapshot': m.product_snapshot, 'reply_to': {'id': str(m.reply_to.id), 'content': m.reply_to.content, 'message_type': m.reply_to.message_type, 'sender_name': m.reply_to.sender.display_name or m.reply_to.sender.email} if m.reply_to else None} for m in msgs]
        return Response({'success': True, 'data': data, 'error': None, 'pagination': None})

    def post(self, request, conversation_id):
        user = request.user
        try:
            conv = Conversation.objects.get(Q(buyer=user)|Q(seller=user), id=conversation_id)
        except Conversation.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Not found.', 'pagination': None}, status=404)
        if conv.is_blocked_by_seller and user == conv.buyer:
            return Response({'success': False, 'data': None, 'error': 'You have been blocked by the seller.', 'pagination': None}, status=403)
        content = request.data.get('content', '').strip()
        image = request.FILES.get('image')
        msg_type_check = request.data.get('message_type', 'text')
        if not content and not image and msg_type_check != 'product':
            return Response({'success': False, 'data': None, 'error': 'Message cannot be empty.', 'pagination': None}, status=400)
        if not content and msg_type_check == 'product':
            content = ''
        if content and is_profane(content):
            return Response({'success': False, 'data': None, 'error': 'Message contains inappropriate content.', 'pagination': None}, status=400)
        if image and image.size > 5*1024*1024:
            return Response({'success': False, 'data': None, 'error': 'Image too large. Max 5MB.', 'pagination': None}, status=400)
        msg_type = 'image' if image else request.data.get('message_type','text')
        reply_to_id = request.data.get('reply_to_id')
        create_kwargs = dict(conversation=conv, sender=user, content=content or (image.name if image else ''), message_type=msg_type)
        if reply_to_id:
            try:
                from apps.chat.models import Message as Msg
                create_kwargs['reply_to'] = Msg.objects.get(id=reply_to_id, conversation=conv)
            except: pass
        if image: create_kwargs['image'] = image
        if msg_type in ('product', 'order_ref'):
            pid = request.data.get('product_id')
            if pid: create_kwargs['product_id'] = pid
            snap = request.data.get('product_snapshot')
            if snap:
                import json
                create_kwargs['product_snapshot'] = json.loads(snap) if isinstance(snap, str) else snap
        msg = Message.objects.create(**create_kwargs)
        conv.last_message_at = timezone.now()
        conv.save(update_fields=['last_message_at'])
        CustomUser.objects.filter(id=user.id).update(last_active=timezone.now())
        other = conv.seller if user == conv.buyer else conv.buyer
        send_push(other, f'Message from {user.display_name or user.email}', content[:100])
        return Response({'success': True, 'data': {'id': str(msg.id), 'sender_id': str(user.id),
            'sender_name': user.display_name or user.email, 'content': msg.content,
            'message_type': msg.message_type, 'is_read': msg.is_read, 'created_at': msg.created_at,
            'image_url': "http://192.168.10.9:8002" + msg.image.url if msg.image else None,
            'product_id': str(msg.product_id) if msg.product_id else None,
            'product_snapshot': msg.product_snapshot},
            'error': None, 'pagination': None}, status=201)

class MarkReadView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, conversation_id):
        user = request.user
        try:
            conv = Conversation.objects.get(Q(buyer=user)|Q(seller=user), id=conversation_id)
        except Conversation.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Not found.', 'pagination': None}, status=404)
        conv.messages.filter(is_read=False).exclude(sender=user).update(is_read=True)
        return Response({'success': True, 'data': None, 'error': None, 'pagination': None})

class PresenceView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request, seller_id):
        try:
            seller = CustomUser.objects.get(id=seller_id, role='seller')
        except CustomUser.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Seller not found.', 'pagination': None}, status=404)
        la = getattr(seller, 'last_active', None)
        is_online = bool(la and (timezone.now() - la).total_seconds() < 60)
        return Response({'success': True, 'data': {'seller_id': str(seller_id), 'is_online': is_online, 'last_active': la},
            'error': None, 'pagination': None})

class ArchiveConversationView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, conversation_id):
        user = request.user
        try:
            conv = Conversation.objects.get(Q(buyer=user)|Q(seller=user), id=conversation_id)
        except Conversation.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Not found.', 'pagination': None}, status=404)
        if user.role == 'seller':
            conv.is_archived_by_seller = not conv.is_archived_by_seller
            conv.save(update_fields=['is_archived_by_seller'])
            archived = conv.is_archived_by_seller
        else:
            conv.is_archived_by_buyer = not conv.is_archived_by_buyer
            conv.save(update_fields=['is_archived_by_buyer'])
            archived = conv.is_archived_by_buyer
        return Response({'success': True, 'data': {'archived': archived}, 'error': None, 'pagination': None})

class BlockBuyerView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, conversation_id):
        user = request.user
        if user.role != 'seller':
            return Response({'success': False, 'data': None, 'error': 'Only sellers can block buyers.', 'pagination': None}, status=403)
        try:
            conv = Conversation.objects.get(seller=user, id=conversation_id)
        except Conversation.DoesNotExist:
            return Response({'success': False, 'data': None, 'error': 'Not found.', 'pagination': None}, status=404)
        conv.is_blocked_by_seller = not conv.is_blocked_by_seller
        conv.save(update_fields=['is_blocked_by_seller'])
        return Response({'success': True, 'data': {'blocked': conv.is_blocked_by_seller}, 'error': None, 'pagination': None})

class MessageDeleteView(APIView):
    permission_classes = [IsAuthenticated]
    def delete(self, request, conversation_id, message_id):
        user = request.user
        try:
            conv = Conversation.objects.get(Q(buyer=user)|Q(seller=user), id=conversation_id)
            msg = Message.objects.get(id=message_id, conversation=conv)
        except (Conversation.DoesNotExist, Message.DoesNotExist):
            return Response({'success': False, 'error': 'Not found.'}, status=404)
        if msg.sender != user:
            return Response({'success': False, 'error': 'Cannot delete others message.'}, status=403)
        delete_type = request.data.get('delete_type', 'everyone')
        if delete_type == 'everyone':
            msg.content = 'This message was deleted'
            msg.message_type = 'deleted'
            msg.image = None
            msg.save(update_fields=['content', 'message_type', 'image'])
        else:
            msg.delete()
        return Response({'success': True, 'data': None, 'error': None, 'pagination': None})

class MessageDeleteView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, conversation_id, message_id):
        user = request.user
        delete_type = request.data.get('delete_type', 'for_me')
        try:
            from apps.chat.models import Message
            msg = Message.objects.get(id=message_id, conversation_id=conversation_id)
        except:
            return Response({'success': False, 'error': 'Not found.'}, status=404)

        if delete_type == 'for_everyone':
            if msg.sender != user:
                return Response({'success': False, 'error': 'Not allowed.'}, status=403)
            msg.is_deleted_for_everyone = True
            msg.content = 'This message was deleted'
            msg.save(update_fields=['is_deleted_for_everyone', 'content'])
        else:
            msg.is_deleted_for_sender = True
            msg.save(update_fields=['is_deleted_for_sender'])

        return Response({'success': True, 'data': None, 'error': None, 'pagination': None})
