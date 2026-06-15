"""
FR-BUY-012: Saved Payment Methods views.
Stripe Customer creation, PaymentMethod attach, list, delete, set-default.
Card data NEVER touches MarketHub — Stripe.js tokenises on client side.
"""
import logging
import stripe
from django.conf import settings
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from apps.users.permissions import IsBuyer
from .models import SavedPaymentMethod
from .serializers import SavedPaymentMethodSerializer, AddPaymentMethodSerializer

logger = logging.getLogger(__name__)


def _get_or_create_stripe_customer(user) -> str:
    """
    Retrieve or create a Stripe Customer ID for the buyer.
    The Stripe customer ID is cached in the first SavedPaymentMethod
    or fetched fresh from Stripe if the buyer already has one.
    """
    existing = SavedPaymentMethod.objects.filter(
        buyer=user
    ).exclude(stripe_customer_id='').first()

    if existing:
        return existing.stripe_customer_id

    # Create a new Stripe Customer
    stripe.api_key = settings.STRIPE_SECRET_KEY
    customer = stripe.Customer.create(
        email=user.email,
        name=user.display_name or user.email,
        metadata={'markethub_user_id': str(user.id)},
    )
    return customer.id


@extend_schema(request=AddPaymentMethodSerializer, responses={200: SavedPaymentMethodSerializer})
class SavedPaymentMethodListView(APIView):
    """
    GET  /api/v1/payments/methods/        — list saved methods
    POST /api/v1/payments/methods/        — attach new Stripe PaymentMethod
    """
    permission_classes = [IsBuyer]

    def get(self, request):
        methods = SavedPaymentMethod.objects.filter(buyer=request.user)
        return Response({
            'success': True,
            'data': SavedPaymentMethodSerializer(methods, many=True).data,
            'error': None,
            'pagination': None,
        })

    def post(self, request):
        serializer = AddPaymentMethodSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {'success': False, 'data': None,
                 'error': ' | '.join(f'{k}: {v[0]}' for k,v in serializer.errors.items()), 'pagination': None},
                status=400,
            )

        pm_id = serializer.validated_data['payment_method_id']
        set_default = serializer.validated_data['set_as_default']

        # Idempotency: don't allow duplicate
        if SavedPaymentMethod.objects.filter(
            buyer=request.user, stripe_payment_method_id=pm_id
        ).exists():
            return Response(
                {'success': False, 'data': None,
                 'error': 'This payment method is already saved.', 'pagination': None},
                status=409,
            )

        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            customer_id = _get_or_create_stripe_customer(request.user)

            # Attach PaymentMethod to Customer
            pm = stripe.PaymentMethod.attach(pm_id, customer=customer_id)
            card = pm.card if hasattr(pm, 'card') else type('obj', (object,), {})()

            if set_default:
                # Unset previous default
                SavedPaymentMethod.objects.filter(
                    buyer=request.user, is_default=True
                ).update(is_default=False)

            method = SavedPaymentMethod.objects.create(
                buyer=request.user,
                stripe_customer_id=customer_id,
                stripe_payment_method_id=pm_id,
                type='card',
                card_brand=getattr(card, 'brand', '') if card else '',
                card_last4=getattr(card, 'last4', '') if card else '',
                card_exp_month=getattr(card, 'exp_month', None) if card else None,
                card_exp_year=getattr(card, 'exp_year', None) if card else None,
                is_default=set_default,
            )
            return Response(
                {'success': True,
                 'data': SavedPaymentMethodSerializer(method).data,
                 'error': None, 'pagination': None},
                status=201,
            )
        except stripe.error.StripeError as e:
            logger.error(f'Stripe attach error for user {request.user.id}: {e}')
            return Response(
                {'success': False, 'data': None,
                 'error': str(e), 'pagination': None},
                status=400,
            )


@extend_schema(request=AddPaymentMethodSerializer, responses={200: SavedPaymentMethodSerializer})
class SavedPaymentMethodDetailView(APIView):
    """
    DELETE /api/v1/payments/methods/<id>/         — detach and delete
    PATCH  /api/v1/payments/methods/<id>/default/ — set as default
    """
    permission_classes = [IsBuyer]

    def _get_method(self, request, pk):
        try:
            return SavedPaymentMethod.objects.get(id=pk, buyer=request.user)
        except SavedPaymentMethod.DoesNotExist:
            return None

    def delete(self, request, pk):
        method = self._get_method(request, pk)
        if not method:
            return Response(
                {'success': False, 'data': None,
                 'error': 'Payment method not found.', 'pagination': None},
                status=404,
            )
        try:
            stripe.api_key = settings.STRIPE_SECRET_KEY
            stripe.PaymentMethod.detach(method.stripe_payment_method_id)
        except stripe.error.StripeError as e:
            logger.warning(f'Stripe detach error (still deleting locally): {e}')
        method.delete()
        return Response(status=204)

    def patch(self, request, pk):
        """Set this method as default."""
        method = self._get_method(request, pk)
        if not method:
            return Response(
                {'success': False, 'data': None,
                 'error': 'Payment method not found.', 'pagination': None},
                status=404,
            )
        SavedPaymentMethod.objects.filter(
            buyer=request.user, is_default=True
        ).update(is_default=False)
        method.is_default = True
        method.save(update_fields=['is_default'])
        return Response({
            'success': True,
            'data': SavedPaymentMethodSerializer(method).data,
            'error': None,
            'pagination': None,
        })
