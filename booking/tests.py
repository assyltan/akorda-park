from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Booking, Category, ParkingSpot, Profile


class BaseCase(TestCase):
    def setUp(self):
        cat = Category.objects.create(name="Стандарт", hourly_price=300)
        self.spot = ParkingSpot.objects.create(number="A-01", category=cat)
        self.driver = User.objects.create_user("d1", password="x12345678!")
        self.driver2 = User.objects.create_user("d2", password="x12345678!")
        self.admin = User.objects.create_user("adm", password="x12345678!")
        Profile.objects.filter(user=self.admin).update(role=Profile.ADMIN, verification=Profile.APPROVED)
        Profile.objects.filter(user__in=[self.driver, self.driver2]).update(verification=Profile.APPROVED)
        self.t0 = timezone.now() + timedelta(days=1)

    def make(self, user, s, e, spot=None):
        user = User.objects.get(pk=user.pk)  # свежий профиль (кэш сигналынан аулақ болу)
        b = Booking(user=user, spot=spot or self.spot, start=self.t0 + timedelta(hours=s), end=self.t0 + timedelta(hours=e))
        b.full_clean(); b.save(); return b


class BusinessRuleTests(BaseCase):
    def test_overlap_rejected(self):
        self.make(self.driver, 1, 3)
        with self.assertRaises(ValidationError):
            self.make(self.driver2, 2, 4)

    def test_adjacent_allowed(self):
        self.make(self.driver, 1, 3)
        self.make(self.driver2, 3, 5)

    def test_maintenance_spot_rejected(self):
        self.spot.status = ParkingSpot.MAINTENANCE; self.spot.save()
        with self.assertRaises(ValidationError):
            self.make(self.driver, 1, 2)

    def test_cancelled_frees_spot(self):
        b = self.make(self.driver, 1, 3)
        b.status = Booking.CANCELLED; b.save()
        self.make(self.driver2, 1, 3)

    def test_end_before_start_and_past(self):
        with self.assertRaises(ValidationError):
            self.make(self.driver, 3, 1)
        with self.assertRaises(ValidationError):
            self.make(self.driver, -48, -46)

    def test_available_queryset(self):
        self.make(self.driver, 1, 3)
        self.assertEqual(ParkingSpot.objects.available(self.t0 + timedelta(hours=2), self.t0 + timedelta(hours=4)).count(), 0)
        self.assertEqual(ParkingSpot.objects.available(self.t0 + timedelta(hours=3), self.t0 + timedelta(hours=4)).count(), 1)


class AccessTests(BaseCase):
    def test_driver_cannot_manage_spots(self):
        self.client.login(username="d1", password="x12345678!")
        self.assertEqual(self.client.get(reverse("spot_create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("spot_status", args=[self.spot.pk]), {"status": "closed"}).status_code, 403)

    def test_admin_changes_status(self):
        self.client.login(username="adm", password="x12345678!")
        self.client.post(reverse("spot_status", args=[self.spot.pk]), {"status": "maintenance"})
        self.spot.refresh_from_db(); self.assertEqual(self.spot.status, "maintenance")

    def test_anonymous_redirected(self):
        self.assertEqual(self.client.get(reverse("spot_list")).status_code, 302)
        self.assertEqual(self.client.get(reverse("staff_home")).status_code, 302)

    def test_cannot_cancel_foreign_booking(self):
        b = self.make(self.driver, 1, 2)
        self.client.login(username="d2", password="x12345678!")
        self.assertEqual(self.client.post(reverse("booking_cancel", args=[b.pk])).status_code, 403)

    def test_view_blocks_double_booking(self):
        self.make(self.driver, 1, 3)
        self.client.login(username="d2", password="x12345678!")
        fmt = "%Y-%m-%dT%H:%M"
        r = self.client.post(reverse("booking_create"), {
            "spot": self.spot.pk,
            "start": timezone.localtime(self.t0 + timedelta(hours=2)).strftime(fmt),
            "end": timezone.localtime(self.t0 + timedelta(hours=4)).strftime(fmt)})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "бос емес")
        self.assertEqual(Booking.objects.count(), 1)

    def test_cancel_archives_not_deletes(self):
        b = self.make(self.driver, 1, 2)
        self.client.login(username="d1", password="x12345678!")
        self.client.post(reverse("booking_cancel", args=[b.pk]))
        b.refresh_from_db(); self.assertEqual(b.status, "cancelled")


class VerificationAndPortalTests(BaseCase):
    def test_unapproved_driver_cannot_book(self):
        Profile.objects.filter(user=self.driver).update(verification=Profile.PENDING)
        with self.assertRaises(ValidationError):
            self.make(self.driver, 1, 2)
        self.client.login(username="d1", password="x12345678!")
        r = self.client.get(reverse("booking_create"))
        self.assertRedirects(r, reverse("driver_home"))

    def test_admin_approves_driver(self):
        Profile.objects.filter(user=self.driver).update(verification=Profile.PENDING)
        pk = self.driver.profile.pk
        self.client.login(username="adm", password="x12345678!")
        self.client.post(reverse("staff_driver_verify", args=[pk]), {"action": "approve"})
        self.driver.profile.refresh_from_db()
        self.assertEqual(self.driver.profile.verification, Profile.APPROVED)

    def test_reject_requires_reason(self):
        pk = self.driver.profile.pk
        self.client.login(username="adm", password="x12345678!")
        self.client.post(reverse("staff_driver_verify", args=[pk]), {"action": "reject", "reason": ""})
        self.driver.profile.refresh_from_db()
        self.assertEqual(self.driver.profile.verification, Profile.APPROVED)

    def test_driver_cannot_open_staff_pages(self):
        self.client.login(username="d1", password="x12345678!")
        for name in ("staff_home", "staff_drivers", "staff_spots"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_portals_are_separate(self):
        r = self.client.post(reverse("staff_login"), {"username": "d1", "password": "x12345678!"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "басқа порталға")
        r = self.client.post(reverse("driver_login"), {"username": "adm", "password": "x12345678!"})
        self.assertContains(r, "басқа порталға")
        r = self.client.post(reverse("staff_login"), {"username": "adm", "password": "x12345678!"})
        self.assertRedirects(r, reverse("staff_home"))

    def test_scheme_shows_states(self):
        self.make(self.driver, 1, 3)
        self.client.login(username="d1", password="x12345678!")
        fmt = "%Y-%m-%dT%H:%M"
        r = self.client.get(reverse("spot_list"), {"start": timezone.localtime(self.t0 + timedelta(hours=2)).strftime(fmt),
                                                   "end": timezone.localtime(self.t0 + timedelta(hours=4)).strftime(fmt)})
        self.assertContains(r, "Брондалған")
