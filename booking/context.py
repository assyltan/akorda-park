from .models import Profile
from .permissions import is_approved, is_manager


def roles(request):
    u = request.user
    ctx = {"is_manager": is_manager(u), "can_book": False, "pending_count": 0}
    if u.is_authenticated:
        if ctx["is_manager"]:
            ctx["pending_count"] = Profile.objects.filter(role=Profile.DRIVER, verification=Profile.PENDING).count()
        else:
            ctx["can_book"] = is_approved(u)
    return ctx
