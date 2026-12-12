from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BookingForm, DriverAuthForm, RegisterForm, SpotForm, StaffAuthForm
from .models import Booking, Category, ParkingSpot, Profile
from .permissions import driver_required, is_approved, is_manager, manager_required

DT = "%Y-%m-%dT%H:%M"


def parse_dt(value):
    try:
        return timezone.make_aware(datetime.strptime(value, DT))
    except (ValueError, TypeError):
        return None


def home_for(user):
    return "staff_home" if is_manager(user) else "driver_home"


def default_window():
    t = timezone.localtime() + timedelta(minutes=30)
    start = t.replace(minute=(t.minute // 30) * 30, second=0, microsecond=0)
    return start, start + timedelta(hours=2)


# ---------- Кіру / тіркелу ----------
def landing(request):
    if request.user.is_authenticated:
        return redirect(home_for(request.user))
    return render(request, "booking/landing.html")


class PortalLoginView(LoginView):
    template_name = "registration/login.html"
    redirect_authenticated_user = True
    portal = "driver"

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx["portal"] = self.portal
        return ctx

    def get_success_url(self):
        return self.get_redirect_url() or reverse(home_for(self.request.user))


class DriverLoginView(PortalLoginView):
    authentication_form = DriverAuthForm
    portal = "driver"


class StaffLoginView(PortalLoginView):
    authentication_form = StaffAuthForm
    portal = "staff"


def register(request):
    if request.user.is_authenticated:
        return redirect(home_for(request.user))
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Өтінім қабылданды. Әкімші деректеріңізді тексергеннен кейін брондау ашылады.")
        return redirect("driver_home")
    return render(request, "registration/register.html", {"form": form})


# ---------- Жүргізуші панелі ----------
@driver_required
def driver_home(request):
    mine = Booking.objects.filter(user=request.user).select_related("spot", "spot__category")
    upcoming = mine.filter(status=Booking.ACTIVE, end__gt=timezone.now()).order_by("start")
    return render(request, "booking/driver_home.html", {
        "profile": request.user.profile,
        "upcoming": upcoming[:5],
        "active_count": upcoming.count(),
        "total_count": mine.count(),
    })


# ---------- Тұрақ схемасы ----------
@login_required
def spot_list(request):
    q = request.GET.get("q", "").strip()
    cat = request.GET.get("category", "")
    state = request.GET.get("state", "")
    start, end = parse_dt(request.GET.get("start")), parse_dt(request.GET.get("end"))
    if not (start and end) or end <= start:
        if request.GET.get("start") or request.GET.get("end"):
            messages.error(request, "Аяқталу уақыты басталу уақытынан кейін болуы керек. Әдепкі уақыт көрсетілді.")
        start, end = default_window()

    busy = {
        b.spot_id: b
        for b in Booking.objects.filter(status=Booking.ACTIVE, start__lt=end, end__gt=start).select_related("user")
    }
    qs = ParkingSpot.objects.select_related("category").order_by("category__name", "number")
    if q:
        qs = qs.filter(Q(number__icontains=q) | Q(description__icontains=q))
    if cat.isdigit():
        qs = qs.filter(category_id=int(cat))

    counts = {"free": 0, "busy": 0, "maintenance": 0, "closed": 0}
    zones, current = [], None
    manager = is_manager(request.user)
    for s in qs:
        if s.status == ParkingSpot.WORKING:
            s.state = "busy" if s.pk in busy else "free"
            s.booking = busy.get(s.pk) if manager else None
        else:
            s.state, s.booking = s.status, None
        counts[s.state] += 1
        if state and state != s.state:
            continue
        if current is None or current["category"].pk != s.category_id:
            current = {"category": s.category, "spots": [], "free": 0}
            zones.append(current)
        current["spots"].append(s)
        current["free"] += s.state == "free"

    return render(request, "booking/spot_list.html", {
        "zones": zones, "counts": counts, "categories": Category.objects.all(),
        "q": q, "cat": cat, "state": state,
        "start": timezone.localtime(start).strftime(DT), "end": timezone.localtime(end).strftime(DT),
        "start_label": timezone.localtime(start).strftime("%d.%m.%Y %H:%M"), "end_label": timezone.localtime(end).strftime("%d.%m.%Y %H:%M"),
        "state_choices": [("free", "Бос"), ("busy", "Брондалған"), ("maintenance", "Жөндеуде"), ("closed", "Жабық")],
    })


# ---------- Әкімші: орындарды басқару ----------
@manager_required
def staff_spots(request):
    q = request.GET.get("q", "").strip()
    qs = ParkingSpot.objects.select_related("category")
    if q:
        qs = qs.filter(Q(number__icontains=q) | Q(description__icontains=q) | Q(category__name__icontains=q))
    return render(request, "booking/staff_spots.html", {"spots": qs, "q": q, "statuses": ParkingSpot.STATUS_CHOICES})


@manager_required
def spot_create(request):
    form = SpotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Орын қосылды.")
        return redirect("staff_spots")
    return render(request, "booking/form.html", {"form": form, "title": "Жаңа тұрақ орны", "back": "staff_spots"})


@manager_required
def spot_update(request, pk):
    spot = get_object_or_404(ParkingSpot, pk=pk)
    form = SpotForm(request.POST or None, instance=spot)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Орын жаңартылды.")
        return redirect("staff_spots")
    return render(request, "booking/form.html", {"form": form, "title": f"Орынды өңдеу: {spot.number}", "back": "staff_spots"})


@manager_required
def spot_delete(request, pk):
    spot = get_object_or_404(ParkingSpot, pk=pk)
    if request.method == "POST":
        try:
            spot.delete()
            messages.success(request, "Орын жойылды.")
        except ProtectedError:
            messages.error(request, "Брон тарихы бар орынды жоюға болмайды. Оның орнына мәртебесін «Жабық» етіп қойыңыз.")
        return redirect("staff_spots")
    return render(request, "booking/confirm.html", {"text": f"{spot.number} орнын жоясыз ба?", "back": "staff_spots"})


@manager_required
@require_POST
def spot_status(request, pk):
    spot = get_object_or_404(ParkingSpot, pk=pk)
    new = request.POST.get("status")
    if new in dict(ParkingSpot.STATUS_CHOICES):
        spot.status = new
        spot.save(update_fields=["status"])
        messages.success(request, f"{spot.number}: мәртебесі «{spot.get_status_display()}» болды.")
    else:
        messages.error(request, "Қате мәртебе.")
    return redirect("staff_spots")


# ---------- Әкімші панелі ----------
@manager_required
def staff_home(request):
    now = timezone.now()
    active = Booking.objects.filter(status=Booking.ACTIVE)
    drivers = Profile.objects.filter(role=Profile.DRIVER, user__is_superuser=False)
    spots = ParkingSpot.objects
    return render(request, "booking/staff_home.html", {
        "pending": drivers.filter(verification=Profile.PENDING).select_related("user")[:6],
        "stats": {
            "pending": drivers.filter(verification=Profile.PENDING).count(),
            "approved": drivers.filter(verification=Profile.APPROVED).count(),
            "now": active.filter(start__lte=now, end__gt=now).count(),
            "upcoming": active.filter(start__gt=now).count(),
            "working": spots.filter(status=ParkingSpot.WORKING).count(),
            "maintenance": spots.filter(status=ParkingSpot.MAINTENANCE).count(),
            "closed": spots.filter(status=ParkingSpot.CLOSED).count(),
        },
        "recent": Booking.objects.select_related("spot", "user").order_by("-created_at")[:6],
    })


@manager_required
def staff_drivers(request):
    qs = Profile.objects.filter(role=Profile.DRIVER, user__is_superuser=False).select_related("user").order_by("-user__date_joined")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__first_name__icontains=q) | Q(organization__icontains=q)
                       | Q(car_number__icontains=q) | Q(principal__icontains=q))
    if status in dict(Profile.VERIFY_CHOICES):
        qs = qs.filter(verification=status)
    return render(request, "booking/staff_drivers.html", {
        "profiles": qs, "q": q, "status": status, "status_choices": Profile.VERIFY_CHOICES})


@manager_required
def staff_driver_detail(request, pk):
    profile = get_object_or_404(Profile, pk=pk, role=Profile.DRIVER)
    bookings = Booking.objects.filter(user=profile.user).select_related("spot")[:10]
    return render(request, "booking/staff_driver_detail.html", {"p": profile, "bookings": bookings})


@manager_required
@require_POST
def staff_driver_verify(request, pk):
    profile = get_object_or_404(Profile, pk=pk, role=Profile.DRIVER)
    action = request.POST.get("action")
    if action == "approve":
        profile.verification, profile.reject_reason = Profile.APPROVED, ""
        profile.verified_at = timezone.now()
        messages.success(request, f"{profile.user.first_name or profile.user.username}: тіркеу расталды.")
    elif action == "reject":
        reason = request.POST.get("reason", "").strip()
        if not reason:
            messages.error(request, "Бас тарту себебін көрсетіңіз.")
            return redirect("staff_driver_detail", pk=pk)
        profile.verification, profile.reject_reason = Profile.REJECTED, reason[:200]
        profile.verified_at = timezone.now()
        messages.success(request, "Тіркеу қабылданбады, себебі жүргізушіге көрінеді.")
    elif action == "reset":
        profile.verification = Profile.PENDING
        messages.success(request, "Өтінім қайта тексеруге қайтарылды.")
    else:
        messages.error(request, "Белгісіз әрекет.")
        return redirect("staff_driver_detail", pk=pk)
    profile.save()
    return redirect(request.POST.get("next") or "staff_drivers")


# ---------- Брондар ----------
@login_required
def booking_list(request):
    qs = Booking.objects.select_related("spot", "spot__category", "user", "user__profile")
    if not is_manager(request.user):
        qs = qs.filter(user=request.user)
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        qs = qs.filter(Q(spot__number__icontains=q) | Q(user__username__icontains=q) | Q(user__first_name__icontains=q))
    if status in dict(Booking.STATUS_CHOICES):
        qs = qs.filter(status=status)
    return render(request, "booking/booking_list.html", {
        "bookings": qs, "q": q, "status": status, "status_choices": Booking.STATUS_CHOICES})


@driver_required
def booking_create(request):
    if not is_approved(request.user):
        messages.error(request, "Брондау үшін тіркеуіңізді әкімші растауы керек. Мәртебе: «Тексеруде».")
        return redirect("driver_home")
    initial = {}
    if request.GET.get("spot", "").isdigit():
        initial["spot"] = int(request.GET["spot"])
    for key in ("start", "end"):
        if parse_dt(request.GET.get(key)):
            initial[key] = request.GET[key]
    form = BookingForm(request.POST or None, user=request.user, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                ParkingSpot.objects.select_for_update().get(pk=form.cleaned_data["spot"].pk)
                booking = form.save(commit=False)
                booking.user = request.user
                booking.full_clean()  # жарыс жағдайынан қорғау: құлыптан кейін қайта тексеру
                booking.save()
        except ValidationError as e:
            form.add_error(None, e)
        else:
            messages.success(request, f"{booking.spot.number} орны брондалды. Құны: {booking.total_price} ₸.")
            return redirect("booking_list")
    return render(request, "booking/form.html", {"form": form, "title": "Орынды брондау", "back": "spot_list", "booking_form": True})


@login_required
def booking_update(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    if booking.user_id != request.user.id:
        raise PermissionDenied
    if not booking.can_edit:
        messages.error(request, "Бұл бронды өңдеуге болмайды (күші жойылған немесе басталып кеткен).")
        return redirect("booking_list")
    form = BookingForm(request.POST or None, instance=booking, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                ParkingSpot.objects.select_for_update().get(pk=form.cleaned_data["spot"].pk)
                obj = form.save(commit=False)
                obj.full_clean()
                obj.save()
        except ValidationError as e:
            form.add_error(None, e)
        else:
            messages.success(request, "Брон жаңартылды.")
            return redirect("booking_list")
    return render(request, "booking/form.html", {"form": form, "title": "Бронды өңдеу", "back": "booking_list", "booking_form": True})


@login_required
def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    if booking.user_id != request.user.id and not is_manager(request.user):
        raise PermissionDenied
    if request.method == "POST":
        if booking.can_cancel:
            booking.status = Booking.CANCELLED
            booking.cancelled_at = timezone.now()
            booking.save(update_fields=["status", "cancelled_at"])
            messages.success(request, "Брон күші жойылды (жазба тарихта сақталады).")
        else:
            messages.error(request, "Бұл бронның күшін жою мүмкін емес.")
        return redirect("booking_list")
    return render(request, "booking/confirm.html", {"text": f"{booking} бронының күшін жоясыз ба?", "back": "booking_list"})
