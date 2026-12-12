from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from booking.models import Booking, Category, ParkingSpot, Profile


class Command(BaseCommand):
    help = "Демо санаттар, орындар және пайдаланушылар жасайды (қайта іске қосуға болады)."

    def add_arguments(self, parser):
        parser.add_argument("--admin-password", required=True)
        parser.add_argument("--driver-password", required=True)

    def handle(self, *args, **o):
        cats = {}
        for name, price in [("Стандарт", 300), ("Электромобиль", 500), ("Мүмкіндігі шектеулі жандарға", 200), ("VIP", 900)]:
            cats[name], _ = Category.objects.get_or_create(name=name, defaults={"hourly_price": price})
        layout = [("V", "VIP", 4), ("A", "Стандарт", 10), ("E", "Электромобиль", 4), ("D", "Мүмкіндігі шектеулі жандарға", 3)]
        for prefix, cat, n in layout:
            for i in range(1, n + 1):
                ParkingSpot.objects.get_or_create(number=f"{prefix}-{i:02d}", defaults={"category": cats[cat]})
        ParkingSpot.objects.filter(number__in=["A-06", "E-04"]).update(status=ParkingSpot.MAINTENANCE)
        ParkingSpot.objects.filter(number="V-04").update(status=ParkingSpot.CLOSED)

        admin, created = User.objects.get_or_create(username="admin", defaults={"is_staff": True, "is_superuser": True, "first_name": "Әкімші"})
        if created:
            admin.set_password(o["admin_password"]); admin.save()
        Profile.objects.filter(user=admin).update(role=Profile.ADMIN, verification=Profile.APPROVED)

        driver, created = User.objects.get_or_create(username="driver", defaults={"first_name": "Асқар Нұрлан"})
        if created:
            driver.set_password(o["driver_password"]); driver.save()
        Profile.objects.filter(user=driver).update(
            car_number="777ABC02", phone="+7 700 000 00 00", organization="Демо мекеме",
            position="Жүргізуші", principal="Демо депутат", document_number="DEMO-0001",
            verification=Profile.APPROVED, verified_at=timezone.now(),
        )
        now = timezone.now()
        spot = ParkingSpot.objects.get(number="A-02")
        if not Booking.objects.filter(spot=spot, status=Booking.ACTIVE, end__gt=now).exists():
            Booking.objects.create(user=driver, spot=spot, start=now, end=now + timedelta(hours=4),
                                   purpose="Демо: кеңеске қатысу", passengers="Демо жолаушы, құжат DEMO-1")
        self.stdout.write(self.style.SUCCESS("Демо деректер дайын."))
