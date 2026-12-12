from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.UserLoginView.as_view(), name='login'),
    path('logout/', views.UserLogoutView.as_view(), name='logout'),
    path('register/', views.CustomerRegisterView.as_view(), name='register'),
    path('redirect/', views.role_redirect_view, name='role_redirect'),
    path('profile/', views.user_profile_view, name='profile'),
    path('change-password/', views.change_password_view, name='change_password'),
]
