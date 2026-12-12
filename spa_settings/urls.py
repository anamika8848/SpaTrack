from django.urls import path
from . import views

app_name = 'spa_settings'

urlpatterns = [
    path('', views.spa_settings_view, name='manage'),
]
