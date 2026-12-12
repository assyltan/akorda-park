from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


class Profile(models.Model):
    """Пайдаланушы рөлі (OneToOne -> User)."""
    DRIVER = "driver"
    ADMIN = "admin"
    ROLE_CHOICES = [(DRIVER, "Жүргізуші"), (ADMIN, "Әкімші")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField("Рөлі", max_length=10, choices=ROLE_CHOICES, default=DRIVER)
    phone = models.CharField("Телефон", max_length=20, blank=True)
    car_number = models.CharField("Көлік нөмірі", max_length=15, blank=True)
    organization = models.CharField("Мекеме / ведомство", max_length=120, blank=True)
    position = models.CharField("Лауазымы", max_length=100, blank=True)
    principal = models.CharField("Кімнің жүргізушісі (депутат / лауазымды тұлға)", max_length=120, blank=True)
    document_number = models.CharField("Куәлік / құжат нөмірі", max_length=30, blank=True)
    PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"
    VERIFY_CHOICES = [(PENDING, "Тексеруде"), (APPROVED, "Расталған"), (REJECTED, "Қабылданбады")]
    verification = models.CharField("Тіркеу мәртебесі", max_length=10, choices=VERIFY_CHOICES, default=PENDING)
    reject_reason = models.CharField("Бас тарту себебі", max_length=200, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    @property
    def is_manager(self):
        return self.role == self.ADMIN or self.user.is_superuser

    @property
    def is_approved(self):
        return self.is_manager or self.verification == self.APPROVED


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(
            user=instance,
            defaults={
                "role": Profile.ADMIN if instance.is_superuser else Profile.DRIVER,
                "verification": Profile.APPROVED if instance.is_superuser else Profile.PENDING,
            },
        )


class Category(models.Model):
    name = models.CharField("Атауы", max_length=60, unique=True)
    hourly_price = models.PositiveIntegerField("Сағаттық баға (₸)", default=0)

    class Meta:
        verbose_name = "Санат"
        verbose_name_plural = "Санаттар"
        ordering = ["name"]

    def __str__(self):
        return self.name


class SpotQuerySet(models.QuerySet):
    def available(self, start, end):
        """Жұмыс істеп тұрған және [start, end) аралығында бос орындар."""
        busy = Booking.objects.filter(
            status=Booking.ACTIVE, start__lt=end, end__gt=start
        ).values("spot_id")
        return self.filter(status=ParkingSpot.WORKING).exclude(pk__in=busy)


class ParkingSpot(models.Model):
    WORKING = "working"
    MAINTENANCE = "maintenance"
    CLOSED = "closed"
    STATUS_CHOICES = [
        (WORKING, "Жұмыс істейді"),
        (MAINTENANCE, "Жөндеуде"),
        (CLOSED, "Жабық"),
    ]

    number = models.CharField("Орын нөмірі", max_length=10, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="spots", verbose_name="Санаты")
    status = models.CharField("Мәртебесі", max_length=12, choices=STATUS_CHOICES, default=WORKING)
    description = models.CharField("Сипаттама", max_length=200, blank=True)

    objects = SpotQuerySet.as_manager()

    class Meta:
        verbose_name = "Тұрақ орны"
        verbose_name_plural = "Тұрақ орындары"
        ordering = ["number"]

    def __str__(self):
        return f"{self.number} ({self.category})"

    @property
    def is_working(self):
        return self.status == self.WORKING


class Booking(models.Model):
    ACTIVE = "active"
    CANCELLED = "cancelled"
    STATUS_CHOICES = [(ACTIVE, "Белсенді"), (CANCELLED, "Күші жойылған")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings", verbose_name="Жүргізуші")
    spot = models.ForeignKey(ParkingSpot, on_delete=models.PROTECT, related_name="bookings", verbose_name="Орын")
    start = models.DateTimeField("Басталуы")
    end = models.DateTimeField("Аяқталуы")
    passengers = models.TextField("Жолаушылар (аты-жөні, құжат №)", blank=True)
    purpose = models.CharField("Келу мақсаты", max_length=150, blank=True)
    status = models.CharField("Мәртебесі", max_length=10, choices=STATUS_CHOICES, default=ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Брон"
        verbose_name_plural = "Брондар"
        ordering = ["-start"]

    def __str__(self):
        return f"{self.spot.number}: {self.start:%d.%m %H:%M}–{self.end:%H:%M}"

    @property
    def can_edit(self):
        return self.status == self.ACTIVE and self.start > timezone.now()

    @property
    def can_cancel(self):
        return self.status == self.ACTIVE and self.end > timezone.now()

    @property
    def total_price(self):
        hours = (self.end - self.start).total_seconds() / 3600
        return round(hours * self.spot.category.hourly_price)

    def clean(self):
        """Негізгі бизнес-ереже: тек жұмыс істеп тұрған және бос орын брондалады."""
        if not (self.start and self.end):
            return
        if self.end <= self.start:
            raise ValidationError("Аяқталу уақыты басталу уақытынан кейін болуы керек.")
        if self.status != self.ACTIVE or not self.spot_id:
            return
        profile = getattr(self.user, "profile", None) if self.user_id else None
        if profile and not profile.is_approved:
            raise ValidationError("Жүргізушінің тіркеуі әкімшімен әлі расталмаған, брондау мүмкін емес.")
        if self.pk is None and self.start < timezone.now():
            raise ValidationError("Өткен уақытқа брондауға болмайды.")
        if not self.spot.is_working:
            raise ValidationError(
                f"{self.spot.number} орны қазір жұмыс істемейді ({self.spot.get_status_display()}), оны брондау мүмкін емес."
            )
        conflict = (
            Booking.objects.filter(spot_id=self.spot_id, status=self.ACTIVE, start__lt=self.end, end__gt=self.start)
            .exclude(pk=self.pk)
            .first()
        )
        if conflict:
            raise ValidationError(
                f"{self.spot.number} орны таңдалған уақытта бос емес: "
                f"{timezone.localtime(conflict.start):%d.%m.%Y %H:%M} – {timezone.localtime(conflict.end):%H:%M} аралығында брондалған."
            )
