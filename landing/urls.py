from django.urls import path
from . import views

app_name = 'landing'

urlpatterns = [
    path('', views.landing_page_view, name='home'),
    path('book/', views.book_appointment_dispatcher_view, name='book_dispatch'),
]
