from django.urls import path
from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.reports_overview_view, name='overview'),
    path('sales/', views.sales_report_view, name='sales'),
    path('profit-loss/', views.profit_loss_report_view, name='profit_loss'),
    path('appointments/', views.appointment_report_view, name='appointments'),
    path('therapists/', views.therapist_performance_view, name='therapists'),
    path('customers/', views.customer_report_view, name='customers'),
]
