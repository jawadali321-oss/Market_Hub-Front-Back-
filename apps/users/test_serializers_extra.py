import pytest


@pytest.fixture
def user(db):
    from apps.users.models import CustomUser
    return CustomUser.objects.create_user(
        email="ser_extra@test.com", password="TestPass123!", role="buyer",
        display_name="Test User"
    )


@pytest.mark.django_db
class TestUserSerializers:
    def test_register_serializer_valid(self):
        from apps.users.serializers import RegisterSerializer
        s = RegisterSerializer(data={
            "email": "newreg@test.com",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
            "role": "buyer",
            "display_name": "New User"
        })
        assert s.is_valid(), s.errors

    def test_register_serializer_password_mismatch(self):
        from apps.users.serializers import RegisterSerializer
        s = RegisterSerializer(data={
            "email": "mismatch@test.com",
            "password": "StrongPass123!",
            "password_confirm": "WrongPass123!",
            "role": "buyer",
            "display_name": "User"
        })
        assert not s.is_valid()

    def test_login_serializer(self):
        from apps.users.serializers import LoginSerializer
        s = LoginSerializer(data={"email": "test@test.com", "password": "pass"})
        s.is_valid()

    def test_user_profile_serializer(self, user):
        from apps.users.serializers import UserProfileSerializer
        s = UserProfileSerializer(user)
        assert "email" in s.data

    def test_kyc_upload_serializer(self):
        from apps.users.serializers import KYCUploadSerializer
        s = KYCUploadSerializer(data={"doc_type": "passport"})
        s.is_valid()

    def test_password_reset_request_serializer(self):
        from apps.users.serializers import PasswordResetRequestSerializer
        s = PasswordResetRequestSerializer(data={"email": "test@test.com"})
        assert s.is_valid()

    def test_update_profile_serializer(self, user):
        from apps.users.serializers import UpdateProfileSerializer
        s = UpdateProfileSerializer(user, data={"display_name": "Updated"}, partial=True)
        assert s.is_valid()
