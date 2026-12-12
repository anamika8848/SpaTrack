from datetime import date, timedelta
from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth.models import User

from accounts.models import Profile, Role
from customers.models import Customer
from catalog.models import Category, Service, Package
from therapists.models import Therapist, TherapistStatus
from appointments.models import Appointment, AppointmentItem, AppointmentStatus, AppointmentSource
from billing.models import Invoice, Payment, PaymentMethod, PaymentStatus
from purchases.models import Supplier, Purchase, PurchaseCategory
from expenses.models import Expense, ExpenseCategory
from spa_settings.models import SpaSettings


class EndToEndSystemIntegrationTests(TestCase):
    """
    Comprehensive End-to-End integration tests covering all user journeys,
    role permissions, booking workflows, invoicing, and reporting.
    """
    def setUp(self):
        self.client = Client()

        # 1. Global Spa Settings
        self.settings = SpaSettings.get_settings()
        self.settings.spa_name = "SpaTrack Sanctuary"
        self.settings.allow_customer_cancellation = True
        self.settings.cancellation_notice_hours = 4
        self.settings.save()

        # 2. Master Users for all 4 roles
        # Admin
        self.admin_user = User.objects.create_user(username='admin_e2e', password='SecurePassword123!', is_staff=True, is_superuser=True)
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        # Staff
        self.staff_user = User.objects.create_user(username='staff_e2e', password='SecurePassword123!', is_staff=True)
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # Therapist User & Therapist Profile
        self.therapist_user = User.objects.create_user(
            username='therapist_e2e',
            first_name='Anand',
            last_name='Nair',
            password='SecurePassword123!'
        )
        self.therapist_user.profile.role = Role.THERAPIST
        self.therapist_user.profile.save()

        # Retrieve the therapist profile automatically created by the post_save signal
        self.therapist = Therapist.objects.get(user=self.therapist_user)
        self.therapist.phone = '+91 98765 09901'
        self.therapist.status = TherapistStatus.AVAILABLE
        self.therapist.shift_start_time = '09:00'
        self.therapist.shift_end_time = '18:00'
        self.therapist.working_days = 'MON,TUE,WED,THU,FRI,SAT,SUN'
        self.therapist.save()

        # 3. Catalog: Category and Service
        self.category = Category.objects.create(name='Therapeutic Recovery')
        self.service = Service.objects.create(
            category=self.category,
            name='Abhyanga Herbal Massage',
            description='Warm herbal oil therapy',
            duration_minutes=60,
            original_price=Decimal('2500.00'),
            offer_price=Decimal('2200.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )
        self.therapist.qualified_services.add(self.service)

    def test_journey_1_visitor_booking_registration_and_portal(self):
        """
        Visitor browses landing page -> clicks Book Now with ?service= ->
        redirected to login -> registers new customer -> lands on online booking form ->
        places booking -> views in customer portal -> cancels within policy.
        """
        # Step A: Visitor clicks Book Now on landing page
        dispatch_url = reverse('landing:book_dispatch') + f"?service={self.service.id}"
        resp1 = self.client.get(dispatch_url)
        self.assertEqual(resp1.status_code, 302)
        self.assertIn('/accounts/login/', resp1.url)

        # Step B: Visitor registers as a new customer
        register_url = reverse('accounts:register')
        resp2 = self.client.post(register_url, {
            'username': 'priya_wellness',
            'first_name': 'Priya',
            'last_name': 'Menon',
            'email': 'priya@example.com',
            'phone': '+91 98888 12345',
            'gender': 'F',
            'date_of_birth': '1992-08-20',
            'address': '44 Green Park, Bangalore',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!',
            'next': reverse('appointments:online_booking') + f"?service={self.service.id}"
        })
        self.assertEqual(resp2.status_code, 302)
        self.assertEqual(resp2.url, reverse('appointments:online_booking') + f"?service={self.service.id}")

        # Step C: Customer is now logged in; visits online booking
        resp3 = self.client.get(resp2.url)
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, 'Abhyanga Herbal Massage')

        # Step D: Places online booking for tomorrow at 10:00
        booking_date = timezone.localdate() + timedelta(days=2)
        payload = [{
            'service_id': self.service.id,
            'name': self.service.name,
            'duration': self.service.duration_minutes,
            'price': float(self.service.offer_price),
            'tax': float(self.service.tax_percentage),
            'therapist_id': self.therapist.id
        }]
        import json
        resp4 = self.client.post(reverse('appointments:online_booking'), {
            'appointment_date': booking_date.strftime('%Y-%m-%d'),
            'start_time': '10:00',
            'items_payload': json.dumps(payload),
            'notes': 'Looking forward to soothing massage.'
        }, follow=True)
        self.assertEqual(resp4.status_code, 200)

        # Verify appointment created in PENDING payment status
        appt = Appointment.objects.filter(customer__user__username='priya_wellness').first()
        self.assertIsNotNone(appt)
        self.assertEqual(appt.status, AppointmentStatus.PENDING)
        self.assertEqual(appt.source, AppointmentSource.ONLINE)

        # Step D2: Customer completes simulated Card payment
        pay_url = reverse('billing:process_card_payment', kwargs={'appointment_id': appt.pk})
        card_payload = {
            'cardholder_name': 'Priya Patel',
            'card_number': '4242 4242 4242 4242',
            'expiry_date': '12/28',
            'cvv': '123'
        }
        resp_pay = self.client.post(pay_url, card_payload, follow=True)
        self.assertEqual(resp_pay.status_code, 200)
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.CONFIRMED)

        # Step E: Customer cancels booking via portal
        cancel_url = reverse('customers:cancel_appointment', kwargs={'pk': appt.pk})
        resp5 = self.client.post(cancel_url, {'cancel_reason': 'Travelling for business.'}, follow=True)
        self.assertEqual(resp5.status_code, 200)
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.CANCELLED)

    def test_journey_2_staff_reception_booking_invoicing_payment(self):
        """
        Staff logs in -> checks calendar -> creates walk-in appointment ->
        generates tax invoice -> records payment -> verifies receipt & zero balance.
        """
        self.client.login(username='staff_e2e', password='SecurePassword123!')

        # Create customer first
        customer = Customer.objects.create(
            first_name='Dev',
            last_name='Kapoor',
            phone='+91 97777 55443',
            email='dev@kapoor.com'
        )

        # Staff creates appointment
        import json
        appt_date = timezone.localdate()
        payload = [{
            'service_id': self.service.id,
            'therapist_id': self.therapist.id
        }]
        resp1 = self.client.post(reverse('appointments:create'), {
            'customer_id': customer.id,
            'appointment_date': appt_date.strftime('%Y-%m-%d'),
            'start_time': '14:00',
            'source': AppointmentSource.WALK_IN,
            'items_payload': json.dumps(payload),
        }, follow=True)
        self.assertEqual(resp1.status_code, 200)

        appt = Appointment.objects.filter(customer=customer).first()
        self.assertIsNotNone(appt)

        # Staff creates invoice
        resp2 = self.client.post(reverse('billing:invoice_create', kwargs={'appointment_id': appt.pk}), {
            'confirm_create': '1'
        }, follow=True)
        self.assertEqual(resp2.status_code, 200)

        invoice = Invoice.objects.filter(appointment=appt).first()
        self.assertIsNotNone(invoice)
        self.assertTrue(invoice.grand_total > Decimal('0.00'))

        # Staff records full payment via UPI
        pay_url = reverse('billing:record_payment', kwargs={'pk': invoice.pk})
        resp3 = self.client.post(pay_url, {
            'amount': str(invoice.balance_amount),
            'payment_method': PaymentMethod.UPI,
            'transaction_reference': 'UPI-REF-TEST-9988',
        }, follow=True)
        self.assertEqual(resp3.status_code, 200)

        invoice.refresh_from_db()
        self.assertEqual(invoice.payment_status, PaymentStatus.PAID)
        self.assertEqual(invoice.balance_amount, Decimal('0.00'))

    def test_journey_3_therapist_session_progress_completion(self):
        """
        Therapist logs in -> views assigned session on dashboard ->
        marks in-progress -> completes treatment.
        """
        customer = Customer.objects.create(first_name='Rohan', last_name='Mehra', phone='9876543299')
        appt = Appointment.objects.create(
            customer=customer,
            appointment_date=timezone.localdate(),
            start_time='11:00',
            end_time='12:00',
            status=AppointmentStatus.CONFIRMED,
            source=AppointmentSource.WALK_IN,
            grand_total=Decimal('2200.00')
        )
        item = AppointmentItem.objects.create(
            appointment=appt,
            service=self.service,
            therapist=self.therapist,
            start_time='11:00',
            end_time='12:00',
            duration_minutes=60,
            original_price=self.service.original_price,
            offer_price=self.service.offer_price,
            tax_percentage=self.service.tax_percentage,
            tax_amount=self.service.tax_amount,
            final_price=self.service.total_price_with_tax,
            status=AppointmentStatus.CONFIRMED
        )

        self.client.login(username='therapist_e2e', password='SecurePassword123!')
        resp1 = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, 'Abhyanga Herbal Massage')

        # Therapist marks session COMPLETED
        update_url = reverse('therapists:update_session_status', kwargs={'item_id': item.id})
        resp2 = self.client.post(update_url, {'status': AppointmentStatus.COMPLETED}, follow=True)
        self.assertEqual(resp2.status_code, 200)

        item.refresh_from_db()
        self.assertEqual(item.status, AppointmentStatus.COMPLETED)
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.COMPLETED)

    def test_journey_4_admin_procurement_expenses_and_pnl_report(self):
        """
        Admin logs in -> registers supplier -> logs product purchase ->
        records operating expense -> generates P&L report.
        """
        self.client.login(username='admin_e2e', password='SecurePassword123!')

        # Step A: Register Supplier
        resp_sup = self.client.post(reverse('purchases:supplier_create'), {
            'name': 'Himalayan Organic Formulations',
            'phone': '+91 99990 00000',
            'is_active': True,
        }, follow=True)
        self.assertEqual(resp_sup.status_code, 200)
        supplier = Supplier.objects.get(name='Himalayan Organic Formulations')

        # Step B: Record Purchase
        resp_pur = self.client.post(reverse('purchases:create'), {
            'supplier': supplier.id,
            'product_name': 'Bespoke Sandalwood Scrub',
            'category': PurchaseCategory.SKINCARE,
            'quantity': '10',
            'unit': 'Kg',
            'unit_price': '500.00',
            'purchase_date': timezone.localdate().strftime('%Y-%m-%d'),
            'payment_status': 'PAID',
        }, follow=True)
        self.assertEqual(resp_pur.status_code, 200)

        # Step C: Record Expense
        resp_exp = self.client.post(reverse('expenses:create'), {
            'title': 'High-Speed Broadband Fiber Connection',
            'category': ExpenseCategory.SOFTWARE,
            'amount': '2000.00',
            'expense_date': timezone.localdate().strftime('%Y-%m-%d'),
            'payment_method': 'NET_BANKING',
        }, follow=True)
        self.assertEqual(resp_exp.status_code, 200)

        # Step D: View P&L report
        resp_pnl = self.client.get(reverse('reports:profit_loss'))
        self.assertEqual(resp_pnl.status_code, 200)
        self.assertContains(resp_pnl, 'Total Operating Outflow')
        self.assertContains(resp_pnl, 'Net Operating Profit')
