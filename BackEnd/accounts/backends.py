from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailVeyaKullaniciAdiBackend(ModelBackend):
    """Girişte e-posta veya kullanıcı adı kabul eder."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None or password is None:
            return None
        User = get_user_model()
        kimlik = username.strip()
        try:
            user = User.objects.get(Q(email__iexact=kimlik) | Q(username__iexact=kimlik))
        except User.DoesNotExist:
            User().set_password(password)  # zamanlama saldırısına karşı aynı süreyi harca
            return None
        except User.MultipleObjectsReturned:
            user = User.objects.filter(email__iexact=kimlik).first()
            if user is None:
                return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None
