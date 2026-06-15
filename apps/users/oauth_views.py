
import requests as http_requests
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from .models import CustomUser

class GoogleOAuthCallbackView(APIView):
    """GET /api/v1/auth/oauth/google/callback/"""
    permission_classes = [AllowAny]

    def get(self, request):
        code = request.query_params.get("code")
        if not code:
            return Response({"success": False, "error": "No code provided."}, status=400)

        # Exchange code for token
        token_resp = http_requests.post(settings.GOOGLE_OAUTH_TOKEN_URI if hasattr(settings, "GOOGLE_OAUTH_TOKEN_URI") else "https://oauth2.googleapis.com/token", data={
            "code": code,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "grant_type": "authorization_code",
        })
        token_data = token_resp.json()
        if "error" in token_data:
            return Response({"success": False, "error": token_data["error"]}, status=400)

        # Get user info
        user_info = http_requests.get("https://www.googleapis.com/oauth2/v2/userinfo", headers={
            "Authorization": f"Bearer {token_data["access_token"]}"
        }).json()

        email = user_info.get("email")
        if not email:
            return Response({"success": False, "error": "Could not get email from Google."}, status=400)

        # Get or create user
        user, created = CustomUser.objects.get_or_create(
            email=email,
            defaults={
                "display_name": user_info.get("name", ""),
                "avatar_url": user_info.get("picture", ""),
                "is_verified": True,
                "role": "buyer",
                "auth_provider": "google",
            }
        )
        if not created:
            update_fields = []
            if not user.is_verified:
                user.is_verified = True
                update_fields.append("is_verified")
            # Avatar update karo
            if user_info.get("picture") and not user.avatar_url:
                user.avatar_url = user_info.get("picture")
                update_fields.append("avatar_url")
            if update_fields:
                user.save(update_fields=update_fields)

        # Generate JWT
        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        refresh_token = str(refresh)
        role = user.role
        user_id = str(user.id)
        from django.http import HttpResponse
        deep_link = (
            f"onboardingui://login"
            f"?access_token={access_token}"
            f"&refresh_token={refresh_token}"
            f"&role={role}"
            f"&user_id={user_id}"
        )
        html = f"""<!DOCTYPE html><html><head><title>...</title></head><body><script>window.location.href="{deep_link}";</script></body></html>"""
        from django.http import HttpResponse as HR
        resp = HR(html)
        resp['Content-Type'] = 'text/html'
        return resp


class GoogleOAuthInitView(APIView):
    """GET /api/v1/auth/oauth/google/ — redirect to Google"""
    permission_classes = [AllowAny]

    def get(self, request):
        import urllib.parse
        params = urllib.parse.urlencode({
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
        })
        auth_url = f"https://accounts.google.com/o/oauth2/auth?{params}"
        return Response({"success": True, "data": {"auth_url": auth_url + "&ngrok-skip-browser-warning=1"}, "error": None, "pagination": None})
