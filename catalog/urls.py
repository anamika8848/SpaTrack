from django.urls import path
from . import views

app_name = 'catalog'

urlpatterns = [
    # Services
    path('services/', views.service_list_view, name='service_list'),
    path('services/create/', views.service_create_view, name='service_create'),
    path('services/<int:pk>/edit/', views.service_edit_view, name='service_edit'),
    path('services/<int:pk>/toggle/', views.service_toggle_view, name='service_toggle'),

    # Categories
    path('categories/', views.category_list_view, name='category_list'),

    # Packages
    path('packages/', views.package_list_view, name='package_list'),
    path('packages/create/', views.package_create_view, name='package_create'),
    path('packages/<int:pk>/edit/', views.package_edit_view, name='package_edit'),
    path('packages/<int:pk>/toggle/', views.package_toggle_view, name='package_toggle'),
]
