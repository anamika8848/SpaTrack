from datetime import date, time, timedelta
from decimal import Decimal
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.exceptions import ValidationError

from accounts.models import Role
from customers.models import Customer
from catalog.models import Category, Service
from therapists.models import Therapist, TherapistStatus
from appointments.models import Appointment, AppointmentItem, AppointmentStatus, AppointmentSource
from billing.models import Invoice, InvoiceItem, Payment, PaymentMethod, PaymentStatus
from billing.services import (
    generate_sequential_invoice_number,
    create_invoice_for_appointment,
    record_invoice_payment
)
from billing.pdf_generator import generate_invoice_pdf_response


class BillingAndInvoiceTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff_user = User.objects.create_user(username='staff_bill', password='pwd')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        self.customer = Customer.objects.create(
            first_name='Kavita',
            last_name='Nair',
            phone='+91 91234 56789',
            email='kavita@test.com'
        )

        cat = Category.objects.create(name='Spa Massages')
        self.service = Service.objects.create(
            name='Aromatherapy Massage',
            category=cat,
            description='Essential oils',
            duration_minutes=60,
            original_price=Decimal('2000.00'),
            offer_price=Decimal('1600.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )

        u = User.objects.create_user(username='therapist_bill', password='pwd')
        self.therapist = Therapist.objects.create(
            user=u,
            phone='+91 97777 88888',
            experience_years=4,
            specialization='Aromatherapy',
            status=TherapistStatus.AVAILABLE
        )

        self.appointment = Appointment.objects.create(
            customer=self.customer,
            source=AppointmentSource.WALK_IN,
            status=AppointmentStatus.CONFIRMED,
            appointment_date=date.today(),
            start_time=time(11, 0),
            end_time=time(12, 0),
            total_duration_minutes=60,
            subtotal=Decimal('2000.00'),
            discount=Decimal('400.00'),
            tax_amount=Decimal('288.00'),
            grand_total=Decimal('1888.00'),
            created_by=self.staff_user
        )

        self.item = AppointmentItem.objects.create(
            appointment=self.appointment,
            service=self.service,
            therapist=self.therapist,
            sequence_order=1,
            start_time=time(11, 0),
            end_time=time(12, 0),
            duration_minutes=60,
            original_price=Decimal('2000.00'),
            offer_price=Decimal('1600.00'),
            discount=Decimal('400.00'),
            tax_percentage=Decimal('18.00'),
            tax_amount=Decimal('288.00'),
            final_price=Decimal('1888.00'),
            status=AppointmentStatus.CONFIRMED
        )

    def test_sequential_invoice_numbering(self):
        inv1 = generate_sequential_invoice_number(2026)
        self.assertEqual(inv1, 'INV-2026-0001')

    def test_invoice_creation_and_financial_breakdown(self):
        invoice = create_invoice_for_appointment(self.appointment, user=self.staff_user)
        self.assertTrue(invoice.invoice_number.startswith('INV-'))
        self.assertEqual(invoice.customer_name, 'Kavita Nair')
        self.assertEqual(invoice.subtotal, Decimal('2000.00'))
        self.assertEqual(invoice.discount, Decimal('400.00'))
        self.assertEqual(invoice.taxable_amount, Decimal('1600.00'))
        self.assertEqual(invoice.cgst_amount, Decimal('144.00'))
        self.assertEqual(invoice.sgst_amount, Decimal('144.00'))
        self.assertEqual(invoice.total_tax, Decimal('288.00'))
        self.assertEqual(invoice.grand_total, Decimal('1888.00'))
        self.assertEqual(invoice.balance_amount, Decimal('1888.00'))
        self.assertEqual(invoice.payment_status, PaymentStatus.PENDING)

        # Appointment should now be COMPLETED
        self.appointment.refresh_from_db()
        self.assertEqual(self.appointment.status, AppointmentStatus.COMPLETED)

        # Duplicate invoice prevention
        with self.assertRaises(ValidationError):
            create_invoice_for_appointment(self.appointment, user=self.staff_user)

    def test_payment_settlements(self):
        invoice = create_invoice_for_appointment(self.appointment, user=self.staff_user)

        # Partial Payment: ₹1000
        p1 = record_invoice_payment(invoice, Decimal('1000.00'), method=PaymentMethod.UPI, user=self.staff_user)
        self.assertEqual(p1.amount, Decimal('1000.00'))
        self.assertTrue(p1.receipt_number.startswith('REC-'))
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal('1000.00'))
        self.assertEqual(invoice.balance_amount, Decimal('888.00'))
        self.assertEqual(invoice.payment_status, PaymentStatus.PARTIAL)

        # Complete Settlement: ₹888
        p2 = record_invoice_payment(invoice, Decimal('888.00'), method=PaymentMethod.CASH, user=self.staff_user)
        invoice.refresh_from_db()
        self.assertEqual(invoice.paid_amount, Decimal('1888.00'))
        self.assertEqual(invoice.balance_amount, Decimal('0.00'))
        self.assertEqual(invoice.payment_status, PaymentStatus.PAID)

        # Exceeding balance rejection
        with self.assertRaises(ValidationError):
            record_invoice_payment(invoice, Decimal('100.00'), user=self.staff_user)

    def test_pdf_generation_response(self):
        invoice = create_invoice_for_appointment(self.appointment, user=self.staff_user)
        response = generate_invoice_pdf_response(invoice)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(len(response.content) > 1000)

    def test_invoice_views(self):
        invoice = create_invoice_for_appointment(self.appointment, user=self.staff_user)
        self.client.force_login(self.staff_user)

        # Invoice Detail A4
        res = self.client.get(reverse('billing:invoice_detail', args=[invoice.pk]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, invoice.invoice_number)

        # Thermal Receipt 80mm
        res_thermal = self.client.get(reverse('billing:invoice_thermal', args=[invoice.pk]))
        self.assertEqual(res_thermal.status_code, 200)
        self.assertContains(res_thermal, "SPATRACK")
        self.assertContains(res_thermal, invoice.invoice_number)


class PaymentWorkflowTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Admin User
        self.admin_user = User.objects.create_user(username='admin_test', password='password123')
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        # Staff User
        self.staff_user = User.objects.create_user(username='staff_test', password='password123')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # Customer 1
        self.cust_user1 = User.objects.create_user(username='cust_arun', password='password123')
        self.cust_user1.profile.role = Role.CUSTOMER
        self.cust_user1.profile.save()
        self.customer1 = Customer.objects.filter(user=self.cust_user1).first()
        if not self.customer1:
            self.customer1 = Customer.objects.create(
                user=self.cust_user1,
                first_name='Arun',
                last_name='Kumar',
                phone='+91 91111 22222',
                email='arun@test.com'
            )
        else:
            self.customer1.first_name = 'Arun'
            self.customer1.last_name = 'Kumar'
            self.customer1.phone = '+91 91111 22222'
            self.customer1.email = 'arun@test.com'
            self.customer1.save()

        # Customer 2 (Unrelated)
        self.cust_user2 = User.objects.create_user(username='cust_sneha', password='password123')
        self.cust_user2.profile.role = Role.CUSTOMER
        self.cust_user2.profile.save()
        self.customer2 = Customer.objects.filter(user=self.cust_user2).first()
        if not self.customer2:
            self.customer2 = Customer.objects.create(
                user=self.cust_user2,
                first_name='Sneha',
                last_name='Patel',
                phone='+91 93333 44444',
                email='sneha@test.com'
            )
        else:
            self.customer2.first_name = 'Sneha'
            self.customer2.last_name = 'Patel'
            self.customer2.phone = '+91 93333 44444'
            self.customer2.email = 'sneha@test.com'
            self.customer2.save()

        # Therapist User
        self.therapist_user = User.objects.create_user(username='therapist_deepa', password='password123')
        self.therapist_user.profile.role = Role.THERAPIST
        self.therapist_user.profile.save()
        self.therapist = Therapist.objects.filter(user=self.therapist_user).first()
        if not self.therapist:
            self.therapist = Therapist.objects.create(
                user=self.therapist_user,
                phone='+91 95555 66666',
                experience_years=6,
                specialization='Holistic Therapy',
                working_days='MON,TUE,WED,THU,FRI,SAT,SUN',
                shift_start_time=time(9, 0),
                shift_end_time=time(19, 0),
                break_start_time=time(13, 0),
                break_end_time=time(14, 0),
                status=TherapistStatus.AVAILABLE
            )
        else:
            self.therapist.phone = '+91 95555 66666'
            self.therapist.experience_years = 6
            self.therapist.specialization = 'Holistic Therapy'
            self.therapist.working_days = 'MON,TUE,WED,THU,FRI,SAT,SUN'
            self.therapist.shift_start_time = time(9, 0)
            self.therapist.shift_end_time = time(19, 0)
            self.therapist.break_start_time = time(13, 0)
            self.therapist.break_end_time = time(14, 0)
            self.therapist.status = TherapistStatus.AVAILABLE
            self.therapist.save()

        # Category and Service
        cat = Category.objects.create(name='Body Treatments')
        self.service = Service.objects.create(
            name='Ayurvedic Scrub',
            category=cat,
            description='Herbal body polish',
            duration_minutes=60,
            original_price=Decimal('2500.00'),
            offer_price=Decimal('2000.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )
        self.therapist.qualified_services.add(self.service)

        self.target_date = date.today()

        self.valid_card_data = {
            'cardholder_name': 'Aarav Sharma',
            'card_number': '4242 4242 4242 4242',
            'expiry_date': '12/28',
            'cvv': '123',
        }

    def _create_pending_appointment(self, customer, source=AppointmentSource.ONLINE, created_by=None):
        if not created_by:
            created_by = customer.user
        appt = Appointment.objects.create(
            customer=customer,
            source=source,
            status=AppointmentStatus.PENDING,
            appointment_date=self.target_date,
            start_time=time(10, 0),
            end_time=time(11, 0),
            total_duration_minutes=60,
            subtotal=Decimal('2500.00'),
            discount=Decimal('500.00'),
            tax_amount=Decimal('360.00'),
            grand_total=Decimal('2360.00'),
            created_by=created_by
        )
        AppointmentItem.objects.create(
            appointment=appt,
            service=self.service,
            therapist=self.therapist,
            sequence_order=1,
            start_time=time(10, 0),
            end_time=time(11, 0),
            duration_minutes=60,
            original_price=Decimal('2500.00'),
            offer_price=Decimal('2000.00'),
            discount=Decimal('500.00'),
            tax_percentage=Decimal('18.00'),
            tax_amount=Decimal('360.00'),
            final_price=Decimal('2360.00'),
            status=AppointmentStatus.PENDING
        )
        return appt

    def test_customer_online_booking_displays_only_card_payment(self):
        """Customer online booking displays ONLY Card Payment and does not show Cash Payment."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

        self.client.force_login(self.cust_user1)
        res = self.client.get(reverse('billing:payment', args=[appt.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, appt.booking_reference)
        self.assertContains(res, "Credit / Debit Card")
        self.assertContains(res, "Demo Mode")
        # Cash payment options must NOT be displayed
        self.assertNotContains(res, "Pay Cash at Spa")
        self.assertNotContains(res, "Staff Desk Console")

    def test_customer_online_booking_cannot_select_cash_via_backend(self):
        """Customer cannot select cash for an online booking via a direct backend POST request."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)

        select_url = reverse('billing:select_cash_payment', args=[appt.id])
        res = self.client.post(select_url, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Cash payment is not available for online bookings")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)
        self.assertFalse(appt.is_cash_payment_selected)

    def test_payment_page_does_not_display_separate_cash_selection_option(self):
        """Payment page does NOT display the separate Cash Payment selection option."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.WALK_IN, created_by=self.staff_user)
        self.client.force_login(self.staff_user)

        res = self.client.get(reverse('billing:payment', args=[appt.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Credit / Debit Card")
        # Separate cash selection step must NOT be displayed
        self.assertNotContains(res, "Pay Cash at Spa (Reserve Slot)")
        self.assertNotContains(res, "Awaiting Cash Payment")

    def test_appointment_detail_displays_mark_cash_as_paid_for_staff(self):
        """Staff-created appointment details page displays 'Mark Cash as Paid' button for staff/admin."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.WALK_IN, created_by=self.staff_user)
        self.client.force_login(self.staff_user)

        res = self.client.get(reverse('appointments:detail', args=[appt.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Mark Cash as Paid")
        self.assertContains(res, "Confirm Cash Payment Collection")
        self.assertContains(res, "Confirm Cash as Paid")

    def test_appointment_detail_does_not_display_mark_cash_as_paid_for_customer(self):
        """Customer cannot see 'Mark Cash as Paid' button on appointment details page."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)

        res = self.client.get(reverse('appointments:detail', args=[appt.id]))
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, "Mark Cash as Paid")

    def test_staff_created_appointment_redirects_directly_to_detail_page(self):
        """Creating an appointment as staff redirects directly to Appointment Details page, not payment page."""
        self.client.force_login(self.staff_user)
        import json
        payload = [{
            'service_id': self.service.id,
            'package_id': None,
            'original_price': 2500.0,
            'offer_price': 2000.0,
            'discount': 500.0,
            'tax': 18.0,
            'therapist_id': self.therapist.id
        }]
        res = self.client.post(reverse('appointments:create'), {
            'customer_id': self.customer1.id,
            'appointment_date': self.target_date.strftime('%Y-%m-%d'),
            'start_time': '10:00',
            'source': AppointmentSource.WALK_IN,
            'items_payload': json.dumps(payload),
            'notes': 'Walk-in booking.'
        })
        self.assertEqual(res.status_code, 302)
        created_appt = Appointment.objects.filter(customer=self.customer1).order_by('-id').first()
        self.assertRedirects(res, reverse('appointments:detail', args=[created_appt.id]))

    def test_card_demo_payment_success(self):
        """Simulated Card payment sets appointment to CONFIRMED, creates invoice and CARD payment."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)

        pay_url = reverse('billing:process_card_payment', args=[appt.id])
        res = self.client.post(pay_url, self.valid_card_data, follow=True)
        self.assertEqual(res.status_code, 200)

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.CONFIRMED)
        self.assertEqual(appt.items.first().status, AppointmentStatus.CONFIRMED)
        self.assertEqual(appt.payment_display_status, "Paid – Card")

        # Invoice check
        invoice = Invoice.objects.filter(appointment=appt).first()
        self.assertIsNotNone(invoice)
        self.assertEqual(invoice.payment_status, PaymentStatus.PAID)
        self.assertEqual(invoice.grand_total, Decimal('2360.00'))
        self.assertEqual(invoice.paid_amount, Decimal('2360.00'))
        self.assertEqual(invoice.balance_amount, Decimal('0.00'))

        # Payment record check
        payment = invoice.payments.first()
        self.assertIsNotNone(payment)
        self.assertEqual(payment.payment_method, PaymentMethod.CARD)
        self.assertEqual(payment.amount, Decimal('2360.00'))
        self.assertTrue(payment.transaction_reference.startswith('DEMO-CARD-'))

    def test_staff_mark_cash_received_workflow(self):
        """Staff marks cash received for staff-created walk-in: appointment becomes CONFIRMED, invoice & cash payment recorded."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.WALK_IN, created_by=self.staff_user)
        self.client.force_login(self.staff_user)

        cash_url = reverse('billing:mark_cash_received', args=[appt.id])
        res = self.client.post(cash_url, follow=True)
        self.assertEqual(res.status_code, 200)

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.CONFIRMED)
        self.assertEqual(appt.payment_display_status, "Paid – Cash")

        invoice = Invoice.objects.filter(appointment=appt).first()
        self.assertIsNotNone(invoice)
        self.assertEqual(invoice.payment_status, PaymentStatus.PAID)

        payment = invoice.payments.first()
        self.assertIsNotNone(payment)
        self.assertEqual(payment.payment_method, PaymentMethod.CASH)
        self.assertEqual(payment.received_by, self.staff_user)
        self.assertTrue(payment.transaction_reference.startswith('CASH-RECV-'))

    def test_customer_and_therapist_cannot_mark_cash_received(self):
        """Customer and Therapist cannot access or trigger mark_cash_received."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.WALK_IN, created_by=self.staff_user)
        cash_url = reverse('billing:mark_cash_received', args=[appt.id])

        # Customer attempts
        self.client.force_login(self.cust_user1)
        res_cust = self.client.post(cash_url, follow=True)
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)
        self.assertNotEqual(appt.status, AppointmentStatus.CONFIRMED)

        # Therapist attempts
        self.client.force_login(self.therapist_user)
        res_ther = self.client.post(cash_url, follow=True)
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_customer_cannot_access_other_customer_payment_page(self):
        """Customer 2 cannot view or pay for Customer 1's appointment."""
        appt = self._create_pending_appointment(self.customer1)
        self.client.force_login(self.cust_user2)

        # Payment page GET
        res = self.client.get(reverse('billing:payment', args=[appt.id]))
        self.assertEqual(res.status_code, 302)

        # Process payment POST
        res_pay = self.client.post(reverse('billing:process_card_payment', args=[appt.id]), self.valid_card_data)
        self.assertEqual(res_pay.status_code, 302)
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_prevent_duplicate_payment_and_invoice(self):
        """Double submitting card payment does not duplicate invoice or payment."""
        appt = self._create_pending_appointment(self.customer1)
        self.client.force_login(self.cust_user1)

        pay_url = reverse('billing:process_card_payment', args=[appt.id])
        # First payment
        res1 = self.client.post(pay_url, self.valid_card_data, follow=True)
        self.assertEqual(res1.status_code, 200)

        # Second payment attempt on already confirmed appointment
        res2 = self.client.post(pay_url, self.valid_card_data, follow=True)
        self.assertEqual(res2.status_code, 200)

        # Exactly 1 invoice and 1 payment
        self.assertEqual(Invoice.objects.filter(appointment=appt).count(), 1)
        invoice = Invoice.objects.get(appointment=appt)
        self.assertEqual(invoice.payments.count(), 1)

    def test_therapist_dashboard_excludes_pending_appointments(self):
        """Therapist dashboard does not show unconfirmed PENDING appointments."""
        # Test future upcoming appointment
        self.target_date = date.today() + timedelta(days=1)
        appt = self._create_pending_appointment(self.customer1)
        self.client.force_login(self.therapist_user)

        res = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(res.status_code, 200)
        # Should NOT contain the pending booking reference or service
        self.assertNotContains(res, appt.booking_reference)

        # Now pay via Card
        self.client.force_login(self.cust_user1)
        self.client.post(reverse('billing:process_card_payment', args=[appt.id]), self.valid_card_data, follow=True)

        # Re-check therapist dashboard - now it SHOULD appear
        self.client.force_login(self.therapist_user)
        res_confirmed = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(res_confirmed.status_code, 200)
        self.assertContains(res_confirmed, appt.booking_reference)

    def test_card_payment_page_initial_form_is_empty(self):
        """Card payment form rendered on the payment page starts completely empty."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)

        res = self.client.get(reverse('billing:payment', args=[appt.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'id="id_cardholder_name"')
        self.assertContains(res, 'id="id_card_number"')
        self.assertContains(res, 'id="id_expiry_date"')
        self.assertContains(res, 'id="id_cvv"')
        self.assertContains(res, 'placeholder="MM/YY"')
        self.assertContains(res, 'Demo Simulation')

    def test_card_payment_empty_form_fails(self):
        """Submitting an empty card payment form fails validation and retains PENDING status."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)

        pay_url = reverse('billing:process_card_payment', args=[appt.id])
        res = self.client.post(pay_url, {}, follow=True)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Card Payment Failed")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)
        self.assertEqual(Invoice.objects.filter(appointment=appt).count(), 0)

    def test_card_payment_invalid_cardholder_name_fails(self):
        """Cardholder name must contain alphabetic characters and spaces only (min 2 chars)."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        # Test with numbers in name
        bad_data = self.valid_card_data.copy()
        bad_data['cardholder_name'] = 'Aarav123'
        res = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res, "Cardholder name must accept alphabetic characters and spaces only")

        # Test with single character
        bad_data['cardholder_name'] = 'A'
        res2 = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res2, "Cardholder name must be at least 2 characters")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_card_payment_invalid_luhn_card_number_fails(self):
        """Card number failing Luhn algorithm checksum must be rejected."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        bad_data = self.valid_card_data.copy()
        # 4242 4242 4242 4241 fails Luhn checksum
        bad_data['card_number'] = '4242 4242 4242 4241'
        res = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res, "failed Luhn checksum validation")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_card_payment_invalid_card_length_or_characters_fails(self):
        """Card number with too few digits or non-numeric characters is rejected."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        bad_data = self.valid_card_data.copy()
        bad_data['card_number'] = '12345678'
        res = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res, "Card number must be between 13 and 19 digits")

        bad_data['card_number'] = '4242-abcd-efgh-4242'
        res2 = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res2, "Card number must accept numeric input only")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_card_payment_invalid_expiry_format_fails(self):
        """Expiry date not following MM/YY format is rejected."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        bad_data = self.valid_card_data.copy()
        bad_data['expiry_date'] = '13/28'  # month 13 invalid
        res = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res, "Expiry date must follow MM/YY format")

        bad_data['expiry_date'] = '2028'
        res2 = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res2, "Expiry date must follow MM/YY format")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_card_payment_expired_card_fails(self):
        """Card with expiry date in the past must be rejected."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        bad_data = self.valid_card_data.copy()
        bad_data['expiry_date'] = '01/20'
        res = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res, "Card has expired")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_card_payment_invalid_cvv_fails(self):
        """CVV must be 3 or 4 numeric digits."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        bad_data = self.valid_card_data.copy()
        bad_data['cvv'] = '12'
        res = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res, "CVV must be 3 or 4 digits")

        bad_data['cvv'] = '12345'
        res2 = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res2, "CVV must be 3 or 4 digits")

        bad_data['cvv'] = 'abc'
        res3 = self.client.post(pay_url, bad_data, follow=True)
        self.assertContains(res3, "CVV must accept numeric input only")

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.PENDING)

    def test_card_details_never_stored_in_database(self):
        """Card credentials (card number, CVV, expiry) are strictly in-memory and NEVER stored in DB."""
        appt = self._create_pending_appointment(self.customer1, source=AppointmentSource.ONLINE)
        self.client.force_login(self.cust_user1)
        pay_url = reverse('billing:process_card_payment', args=[appt.id])

        res = self.client.post(pay_url, self.valid_card_data, follow=True)
        self.assertEqual(res.status_code, 200)

        # Inspect database records
        invoice = Invoice.objects.get(appointment=appt)
        payment = invoice.payments.first()

        # Check Payment model fields
        self.assertNotIn('4242', payment.transaction_reference)
        self.assertNotIn('123', payment.transaction_reference)
        self.assertNotIn('4242', payment.notes)
        self.assertNotIn('123', payment.notes)

        # Check raw representation of payment
        payment_dict = payment.__dict__
        for val in payment_dict.values():
            if isinstance(val, str):
                self.assertNotIn('4242424242424242', val)
                self.assertNotIn('123', val)

        # Check Invoice representation
        invoice_dict = invoice.__dict__
        for val in invoice_dict.values():
            if isinstance(val, str):
                self.assertNotIn('4242424242424242', val)
                self.assertNotIn('123', val)

    def test_invoice_and_payment_default_sorting(self):
        """Invoices must sort newest invoice date first, and payments must sort newest payment date/time first."""
        from datetime import date, timedelta
        from django.utils import timezone

        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        two_days_ago = today - timedelta(days=2)

        staff_user, _ = User.objects.get_or_create(username='staff_sort_test', defaults={'email': 'staff_sort@test.com'})
        staff_user.profile.role = Role.STAFF
        staff_user.profile.save()

        cust = Customer.objects.create(
            first_name='Anil',
            last_name='Deshmukh',
            phone='+91 99998 77771',
            email='anil@example.com'
        )

        # Clear existing invoices for explicit ordering test
        Payment.objects.all().delete()
        Invoice.objects.all().delete()

        inv1 = Invoice.objects.create(
            invoice_number='INV-2026-9001',
            customer=cust,
            invoice_date=two_days_ago,
            customer_name=cust.full_name,
            customer_phone=cust.phone,
            subtotal=Decimal('1000.00'),
            taxable_amount=Decimal('1000.00'),
            grand_total=Decimal('1180.00'),
            balance_amount=Decimal('1180.00')
        )
        inv2 = Invoice.objects.create(
            invoice_number='INV-2026-9002',
            customer=cust,
            invoice_date=today,
            customer_name=cust.full_name,
            customer_phone=cust.phone,
            subtotal=Decimal('2000.00'),
            taxable_amount=Decimal('2000.00'),
            grand_total=Decimal('2360.00'),
            balance_amount=Decimal('2360.00')
        )
        inv3 = Invoice.objects.create(
            invoice_number='INV-2026-9003',
            customer=cust,
            invoice_date=yesterday,
            customer_name=cust.full_name,
            customer_phone=cust.phone,
            subtotal=Decimal('1500.00'),
            taxable_amount=Decimal('1500.00'),
            grand_total=Decimal('1770.00'),
            balance_amount=Decimal('1770.00')
        )

        self.client.force_login(staff_user)
        resp_inv = self.client.get(reverse('billing:invoice_list'))
        self.assertEqual(resp_inv.status_code, 200)
        invoices = list(resp_inv.context['invoices'])
        self.assertEqual([inv.id for inv in invoices], [inv2.id, inv3.id, inv1.id])

        # Test Payment ordering (newest payment date/time first)
        now = timezone.now()
        pay1 = Payment.objects.create(
            invoice=inv2,
            payment_date=now - timedelta(hours=5),
            amount=Decimal('500.00'),
            payment_method=PaymentMethod.CASH,
            received_by=staff_user
        )
        pay2 = Payment.objects.create(
            invoice=inv2,
            payment_date=now,
            amount=Decimal('1000.00'),
            payment_method=PaymentMethod.UPI,
            received_by=staff_user
        )
        pay3 = Payment.objects.create(
            invoice=inv3,
            payment_date=now - timedelta(days=1),
            amount=Decimal('700.00'),
            payment_method=PaymentMethod.CARD,
            received_by=staff_user
        )

        resp_pay = self.client.get(reverse('billing:payment_list'))
        self.assertEqual(resp_pay.status_code, 200)
        payments = list(resp_pay.context['payments'])
        self.assertEqual([p.id for p in payments], [pay2.id, pay1.id, pay3.id])


