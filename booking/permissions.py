from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse


def is_manager(user):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, "profile", None)
    return bool(profile and profile.is_manager)


def is_approved(user):
    profile = getattr(user, "profile", None)
    return bool(user.is_authenticated and (is_manager(user) or (profile and profile.is_approved)))


def manager_required(view):
    """Тек әкімші рөлі. Тексеру сервер жағында."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), reverse("staff_login"))
        if not is_manager(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper


def driver_required(view):
    """Тек жүргізуші порталы; әкімші өз панеліне бағытталады."""
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if is_manager(request.user):
            return redirect("staff_home")
        return view(request, *args, **kwargs)
    return wrapper
