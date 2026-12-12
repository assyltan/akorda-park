from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

from .models import Booking, ParkingSpot, Profile
from .permissions import is_manager

DT_FORMAT = "%Y-%m-%dT%H:%M"


class PortalAuthForm(AuthenticationForm):
    """Әр портал өз рөліндегі пайдаланушыны ғана кіргізеді."""
    staff = False

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["username"].label = "Логин"
        self.fields["password"].label = "Құпиясөз"

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if is_manager(user) != self.staff:
            raise ValidationError(
                "Бұл есептік жазба басқа порталға тиесілі. Басты беттен дұрыс порталды таңдаңыз.",
                code="wrong_portal",
            )


class DriverAuthForm(PortalAuthForm):
    staff = False


class StaffAuthForm(PortalAuthForm):
    staff = True


class RegisterForm(UserCreationForm):
    first_name = forms.CharField(label="Аты-жөні", max_length=60)
    organization = forms.CharField(label="Мекеме / ведомство", max_length=120)
    position = forms.CharField(label="Лауазымы", max_length=100, required=False)
    principal = forms.CharField(label="Кімнің жүргізушісі (депутат / лауазымды тұлға)", max_length=120)
    document_number = forms.CharField(label="Куәлік / құжат нөмірі", max_length=30)
    car_number = forms.CharField(label="Көлік мемлекеттік нөмірі", max_length=15)
    phone = forms.CharField(label="Телефон", max_length=20)
    agree = forms.BooleanField(label="Деректерімді тексеруге және өңдеуге келісемін")

    class Meta:
        model = User
        fields = ("username", "first_name")

    def clean_car_number(self):
        return self.cleaned_data["car_number"].replace(" ", "").upper()

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            d = self.cleaned_data
            Profile.objects.filter(user=user).update(
                phone=d["phone"], car_number=d["car_number"], organization=d["organization"],
                position=d["position"], principal=d["principal"], document_number=d["document_number"],
                verification=Profile.PENDING,
            )
        return user


class SpotForm(forms.ModelForm):
    class Meta:
        model = ParkingSpot
        fields = ["number", "category", "status", "description"]

    def clean_number(self):
        return self.cleaned_data["number"].strip().upper()


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["spot", "start", "end", "purpose", "passengers"]
        widgets = {
            "start": forms.DateTimeInput(attrs={"type": "datetime-local"}, format=DT_FORMAT),
            "end": forms.DateTimeInput(attrs={"type": "datetime-local"}, format=DT_FORMAT),
            "passengers": forms.Textarea(attrs={"rows": 3, "placeholder": "Әр жолаушы: аты-жөні, құжат №"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None:
            self.instance.user = user  # модель clean() үшін
        self.fields["spot"].queryset = ParkingSpot.objects.filter(status=ParkingSpot.WORKING).select_related("category")
        for name in ("start", "end"):
            self.fields[name].input_formats = [DT_FORMAT, "%Y-%m-%d %H:%M"]
