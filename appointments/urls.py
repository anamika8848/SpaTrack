from django.urls import path
from . import views

app_name = 'appointments'

urlpatterns = [
    path('calendar/', views.appointment_calendar_view, name='calendar'),
    path('queue/', views.appointment_calendar_view, name='queue'),
    path('create/', views.appointment_create_view, name='create'),
    path('online-booking/', views.online_booking_view, name='online_booking'),
    path('<int:pk>/', views.appointment_detail_view, name='detail'),
    path('<int:pk>/update-status/', views.appointment_update_status_view, name='update_status'),

    # APIs for Dynamic Booking Interaction
    path('api/availability/', views.api_check_availability, name='api_availability'),
    path('api/quick-customer/', views.api_quick_add_customer, name='api_quick_customer'),
]
