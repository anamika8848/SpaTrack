from django.urls import path
from . import views

app_name = 'purchases'

urlpatterns = [
    path('', views.purchase_list_view, name='list'),
    path('create/', views.purchase_create_view, name='create'),
    path('<int:pk>/', views.purchase_detail_view, name='detail'),
    path('<int:pk>/edit/', views.purchase_edit_view, name='edit'),
    path('<int:pk>/delete/', views.purchase_delete_view, name='delete'),

    # Suppliers
    path('suppliers/', views.supplier_list_view, name='supplier_list'),
    path('suppliers/create/', views.supplier_create_view, name='supplier_create'),
    path('suppliers/<int:pk>/edit/', views.supplier_edit_view, name='supplier_edit'),
]
