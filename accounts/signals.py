from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .models import AccountSession, Profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, raw, **kwargs):
    if created and not raw:
        Profile.objects.create(user=instance)


@receiver(user_logged_in)
def record_login(sender, request, user, **kwargs):
    remember_session(request, user)


@receiver(user_logged_out)
def forget_login(sender, request, user, **kwargs):
    if user and request.session.session_key:
        AccountSession.objects.filter(user=user, session_key=request.session.session_key).delete()


def remember_session(request, user):
    if request.session.session_key is None:
        request.session.save()
    AccountSession.objects.update_or_create(session_key=request.session.session_key, defaults={"user": user})


@receiver(pre_save, sender=Profile)
def sync_profile(sender, instance, raw, update_fields, **kwargs):
    if raw or instance._state.adding:
        return
    if update_fields is None or update_fields.intersection({"display_name", "bio", "appearance", "public_onboarded"}):
        from .firebase import push
        push(instance)
