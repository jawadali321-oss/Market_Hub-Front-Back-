"""
Custom exception handler for MarketHub.
Returns consistent {success, data, error, pagination} envelope.
"""
import logging
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status

logger = logging.getLogger(__name__)


def custom_exception_handler(exc, context):
    """Override DRF default exception handler to use MarketHub envelope."""
    response = exception_handler(exc, context)

    if response is not None:
        error_detail = response.data
        if isinstance(error_detail, dict):
            # Flatten field errors into a readable message
            messages = []
            for field, errors in error_detail.items():
                if isinstance(errors, list):
                    for err in errors:
                        messages.append(f"{field}: {err}" if field != 'non_field_errors' else str(err))
                else:
                    messages.append(str(errors))
            error_message = ' | '.join(messages) if messages else str(error_detail)
        elif isinstance(error_detail, list):
            error_message = ' | '.join([str(e) for e in error_detail])
        else:
            error_message = str(error_detail)

        response.data = {
            'success': False,
            'data': None,
            'error': error_message,
            'pagination': None,
        }
    else:
        # Unhandled exception - 500
        logger.exception(f"Unhandled exception in {context.get('view')}: {exc}")
        response = Response(
            {
                'success': False,
                'data': None,
                'error': 'An unexpected error occurred. Our team has been notified.',
                'pagination': None,
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    return response


def success_response(data=None, message=None, status_code=status.HTTP_200_OK, pagination=None):
    """Helper to build standard success response."""
    return Response(
        {
            'success': True,
            'data': data,
            'error': None,
            'message': message,
            'pagination': pagination,
        },
        status=status_code,
    )
