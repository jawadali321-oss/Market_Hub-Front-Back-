import pytest


@pytest.mark.django_db
class TestCustomUserManager:
    def test_create_user(self):
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_user(email="mgr1@test.com", password="pass123")
        assert u.pk is not None
        assert u.is_staff is False

    def test_create_user_no_email(self):
        from apps.users.models import CustomUser
        with pytest.raises(ValueError):
            CustomUser.objects.create_user(email="", password="pass")

    def test_create_superuser(self):
        from apps.users.models import CustomUser
        u = CustomUser.objects.create_superuser(email="super2@test.com", password="pass123")
        assert u.is_staff is True
        assert u.is_superuser is True

    def test_create_superuser_flags(self):
        from apps.users.models import CustomUser
        with pytest.raises((ValueError, TypeError)):
            CustomUser.objects.create_superuser(
                email="super3@test.com", password="pass", is_staff=False
            )
