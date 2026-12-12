from django.contrib import admin

from .models import Booking, Category, ParkingSpot, Profile


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "hourly_price")
    search_fields = ("name",)


@admin.register(ParkingSpot)
class ParkingSpotAdmin(admin.ModelAdmin):
    list_display = ("number", "category", "status")
    list_filter = ("category", "status")
    list_editable = ("status",)
    search_fields = ("number", "description")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("spot", "user", "start", "end", "status")
    list_filter = ("status", "spot__category")
    search_fields = ("spot__number", "user__username", "passengers")
    date_hierarchy = "start"


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "verification", "organization", "principal", "car_number")
    list_filter = ("role", "verification")
    search_fields = ("user__username", "user__first_name", "car_number", "organization", "principal")
