from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    path('admin/', views.admin_dashboard_view, name='admin_dashboard'),
    path('staff/', views.staff_dashboard_view, name='staff_dashboard'),
]
