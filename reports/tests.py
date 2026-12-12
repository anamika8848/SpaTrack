from datetime import date
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth.models import User
from accounts.models import Profile, Role
from billing.models import Invoice, Payment, PaymentStatus
from customers.models import Customer
from appointments.models import Appointment, AppointmentStatus, AppointmentSource
from purchases.models import Supplier, Purchase, PurchaseCategory
from expenses.models import Expense, ExpenseCategory


class ReportsModuleTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(username='admin_rep', password='password123', is_staff=True, is_superuser=True)
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        self.customer = Customer.objects.create(
            first_name='Ananya',
            last_name='Pandey',
            phone='+91 99000 88776',
            email='ananya@client.com'
        )

        # Create appointment and invoice
        self.appointment = Appointment.objects.create(
            customer=self.customer,
            appointment_date=timezone.localdate(),
            start_time='10:00',
            end_time='11:00',
            status=AppointmentStatus.COMPLETED,
            source=AppointmentSource.ONLINE,
            grand_total=Decimal('2000.00'),
            created_by=self.admin_user
        )

        self.invoice = Invoice.objects.create(
            appointment=self.appointment,
            customer=self.customer,
            customer_name=self.customer.full_name,
            customer_phone=self.customer.phone,
            subtotal=Decimal('2000.00'),
            taxable_amount=Decimal('2000.00'),
            total_tax=Decimal('360.00'),
            grand_total=Decimal('2360.00'),
            paid_amount=Decimal('2360.00'),
            balance_amount=Decimal('0.00'),
            payment_status=PaymentStatus.PAID,
            created_by=self.admin_user
        )

        self.payment = Payment.objects.create(
            invoice=self.invoice,
            amount=Decimal('2360.00'),
            payment_method='UPI',
            received_by=self.admin_user
        )

        # Create purchase and expense
        self.supplier = Supplier.objects.create(name='Vendor Test', phone='9876543210')
        self.purchase = Purchase.objects.create(
            supplier=self.supplier,
            product_name='Herbal Scrub',
            category=PurchaseCategory.SKINCARE,
            quantity=Decimal('2'),
            unit_price=Decimal('300.00'),
            created_by=self.admin_user
        )

        self.expense = Expense.objects.create(
            title='Laundry Service',
            category=ExpenseCategory.MAINTENANCE,
            amount=Decimal('400.00'),
            created_by=self.admin_user
        )

    def test_reports_overview_view(self):
        """Admin can access executive reports hub."""
        self.client.login(username='admin_rep', password='password123')
        response = self.client.get(reverse('reports:overview'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Reports &amp; Business Intelligence')

    def test_sales_report_and_csv_export(self):
        """Sales report view and CSV download."""
        self.client.login(username='admin_rep', password='password123')
        # View HTML
        response = self.client.get(reverse('reports:sales'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.invoice.invoice_number)

        # Export CSV
        csv_resp = self.client.get(reverse('reports:sales') + '?export=csv')
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp['Content-Type'], 'text/csv')
        self.assertIn(self.invoice.invoice_number.encode(), csv_resp.content)

    def test_profit_and_loss_calculation(self):
        """Profit & Loss statement computes Revenue - (Purchases + Expenses)."""
        self.client.login(username='admin_rep', password='password123')
        response = self.client.get(reverse('reports:profit_loss'))
        self.assertEqual(response.status_code, 200)
        # Revenue = 2360, Purchases = 600, Expenses = 400 => Net Profit = 1360
        self.assertContains(response, '1360.00')

    def test_appointment_analytics_report(self):
        """Appointment report displays statistics and source channel distribution."""
        self.client.login(username='admin_rep', password='password123')
        response = self.client.get(reverse('reports:appointments'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.appointment.booking_reference)
