from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.landing, name="landing"),
    path("driver/login/", views.DriverLoginView.as_view(), name="driver_login"),
    path("staff/login/", views.StaffLoginView.as_view(), name="staff_login"),
    path("driver/register/", views.register, name="register"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),

    path("driver/", views.driver_home, name="driver_home"),
    path("spots/", views.spot_list, name="spot_list"),
    path("bookings/", views.booking_list, name="booking_list"),
    path("bookings/new/", views.booking_create, name="booking_create"),
    path("bookings/<int:pk>/edit/", views.booking_update, name="booking_update"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),

    path("staff/", views.staff_home, name="staff_home"),
    path("staff/drivers/", views.staff_drivers, name="staff_drivers"),
    path("staff/drivers/<int:pk>/", views.staff_driver_detail, name="staff_driver_detail"),
    path("staff/drivers/<int:pk>/verify/", views.staff_driver_verify, name="staff_driver_verify"),
    path("staff/spots/", views.staff_spots, name="staff_spots"),
    path("staff/spots/new/", views.spot_create, name="spot_create"),
    path("staff/spots/<int:pk>/edit/", views.spot_update, name="spot_update"),
    path("staff/spots/<int:pk>/delete/", views.spot_delete, name="spot_delete"),
    path("staff/spots/<int:pk>/status/", views.spot_status, name="spot_status"),
]
