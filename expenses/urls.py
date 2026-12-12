from django.urls import path
from . import views

app_name = 'expenses'

urlpatterns = [
    path('', views.expense_list_view, name='list'),
    path('create/', views.expense_create_view, name='create'),
    path('<int:pk>/', views.expense_detail_view, name='detail'),
    path('<int:pk>/edit/', views.expense_edit_view, name='edit'),
    path('<int:pk>/delete/', views.expense_delete_view, name='delete'),
]
