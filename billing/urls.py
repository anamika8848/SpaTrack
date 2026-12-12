from django.urls import path
from . import views

app_name = 'billing'

urlpatterns = [
    # Invoices
    path('invoices/', views.invoice_list_view, name='invoice_list'),
    path('invoices/create/<int:appointment_id>/', views.invoice_create_from_appointment_view, name='invoice_create'),
    path('invoices/<int:pk>/', views.invoice_detail_view, name='invoice_detail'),
    path('invoices/<int:pk>/thermal/', views.invoice_thermal_receipt_view, name='invoice_thermal'),
    path('invoices/<int:pk>/pdf/', views.invoice_download_pdf_view, name='invoice_pdf'),
    path('invoices/<int:pk>/pay/', views.record_payment_view, name='record_payment'),

    # Payments
    path('payments/', views.payment_list_view, name='payment_list'),

    # Appointment Payment Workflow (Card Demo & Cash)
    path('payment/<int:appointment_id>/', views.appointment_payment_view, name='payment'),
    path('payment/<int:appointment_id>/card-demo/', views.process_card_demo_payment_view, name='process_card_payment'),
    path('payment/<int:appointment_id>/select-cash/', views.select_cash_payment_view, name='select_cash_payment'),
    path('payment/<int:appointment_id>/mark-cash-received/', views.mark_cash_received_view, name='mark_cash_received'),
]
