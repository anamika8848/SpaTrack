from django.urls import path
from . import views

app_name = 'therapists'

urlpatterns = [
    path('dashboard/', views.therapist_dashboard_view, name='dashboard'),
    path('sessions/<int:item_id>/update-status/', views.therapist_update_session_status_view, name='update_session_status'),
    path('availability/change-status/', views.therapist_change_status_view, name='change_status'),
    path('availability/early-return/', views.therapist_early_return_view, name='early_return'),
    path('leaves/apply/', views.therapist_leave_apply_view, name='leave_apply'),
    path('leaves/<int:leave_id>/cancel/', views.therapist_leave_cancel_view, name='leave_cancel'),
    path('leaves/<int:leave_id>/approve/', views.admin_leave_approve_view, name='leave_approve'),
    path('leaves/<int:leave_id>/reject/', views.admin_leave_reject_view, name='leave_reject'),
    path('leaves/', views.admin_leave_list_view, name='leave_list'),
    path('', views.therapist_list_view, name='list'),
    path('create/', views.therapist_create_view, name='create'),
    path('<int:pk>/', views.therapist_detail_view, name='detail'),
    path('<int:pk>/edit/', views.therapist_edit_view, name='edit'),
    path('<int:pk>/toggle/', views.therapist_toggle_view, name='toggle'),
    path('<int:pk>/leaves/add/', views.therapist_leave_create_view, name='leave_create'),
]
