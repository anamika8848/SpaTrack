from django.urls import path
from . import views

app_name = 'customers'

urlpatterns = [
    path('portal/', views.customer_portal_view, name='portal'),
    path('portal/cancel-appointment/<int:pk>/', views.customer_cancel_appointment_view, name='cancel_appointment'),
    path('', views.customer_list_view, name='list'),
    path('create/', views.customer_create_view, name='create'),
    path('<int:pk>/', views.customer_detail_view, name='detail'),
    path('<int:pk>/edit/', views.customer_edit_view, name='edit'),
    path('<int:pk>/toggle-status/', views.customer_toggle_status_view, name='toggle_status'),
    path('<int:pk>/generate-account/', views.customer_generate_account_view, name='generate_account'),
]
