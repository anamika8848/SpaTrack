from datetime import date, time, timedelta
from decimal import Decimal
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.exceptions import ValidationError

from accounts.models import Role
from customers.models import Customer, CustomerStatus
from catalog.models import Category, Service
from therapists.models import Therapist, TherapistLeave, TherapistStatus
from appointments.models import Appointment, AppointmentItem, AppointmentStatus, AppointmentSource
from appointments.services import (
    is_therapist_available,
    find_best_therapist_for_service,
    generate_available_time_slots,
    book_appointment_with_items,
    resolve_therapist_schedule,
)


class AppointmentSchedulingTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff_user = User.objects.create_user(username='staff_apt', password='pwd')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # Customer
        self.customer = Customer.objects.create(
            first_name='Sunita',
            last_name='Rao',
            phone='+91 99999 55555'
        )

        # Category & Services
        self.cat = Category.objects.create(name='Therapeutic Massages')
        self.srv_massage = Service.objects.create(
            name='Swedish Massage',
            category=self.cat,
            description='Relaxing full body',
            duration_minutes=60,
            original_price=Decimal('1500.00'),
            offer_price=Decimal('1200.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )
        self.srv_facial = Service.objects.create(
            name='Herbal Facial',
            category=self.cat,
            description='Herbal treatment',
            duration_minutes=30,
            original_price=Decimal('800.00'),
            offer_price=Decimal('700.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )

        # Therapist 1
        u1 = User.objects.create_user(username='therapist_anna', password='pwd')
        self.therapist1 = Therapist.objects.create(
            user=u1,
            phone='+91 98888 11111',
            experience_years=5,
            specialization='Swedish & Deep Tissue',
            working_days='MON,TUE,WED,THU,FRI,SAT',
            shift_start_time=time(9, 0),
            shift_end_time=time(18, 0),
            break_start_time=time(13, 0),
            break_end_time=time(14, 0),
            status=TherapistStatus.AVAILABLE
        )
        self.therapist1.qualified_services.add(self.srv_massage, self.srv_facial)

        # Therapist 2
        u2 = User.objects.create_user(username='therapist_vikram', password='pwd')
        self.therapist2 = Therapist.objects.create(
            user=u2,
            phone='+91 98888 22222',
            experience_years=3,
            specialization='Facials & Reflexology',
            working_days='MON,TUE,WED,THU,FRI,SAT',
            shift_start_time=time(9, 0),
            shift_end_time=time(18, 0),
            break_start_time=time(13, 0),
            break_end_time=time(14, 0),
            status=TherapistStatus.AVAILABLE
        )
        self.therapist2.qualified_services.add(self.srv_facial)  # Not qualified for massage

        # Pick a valid weekday (e.g. next Monday)
        today = date.today()
        days_ahead = (0 - today.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7
        self.test_date = today + timedelta(days=days_ahead)

    def test_multi_service_sequential_booking(self):
        """Test multi-service booking with snapshot prices and sequential timings."""
        items_payload = [
            {'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id},
            {'service_id': self.srv_facial.id, 'therapist_id': 'ANY'},
        ]

        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='10:00',
            items_payload=items_payload,
            source=AppointmentSource.WALK_IN,
            created_by=self.staff_user
        )

        self.assertEqual(appt.items.count(), 2)
        item1 = appt.items.first()
        item2 = appt.items.last()

        # Item 1: 10:00 to 11:00 (60 mins)
        self.assertEqual(item1.start_time, time(10, 0))
        self.assertEqual(item1.end_time, time(11, 0))
        self.assertEqual(item1.duration_minutes, 60)
        self.assertEqual(item1.therapist, self.therapist1)

        # Item 2: 11:00 to 11:30 (30 mins)
        self.assertEqual(item2.start_time, time(11, 0))
        self.assertEqual(item2.end_time, time(11, 30))
        self.assertEqual(item2.duration_minutes, 30)

        # Totals check
        self.assertEqual(appt.total_duration_minutes, 90)
        self.assertEqual(appt.subtotal, Decimal('2300.00'))  # 1500 + 800
        self.assertEqual(appt.discount, Decimal('400.00'))  # (1500-1200) + (800-700) = 300 + 100
        self.assertTrue(appt.booking_reference.startswith('APT-'))

    def test_conflict_double_booking_prevention(self):
        """Prevent double booking a therapist during overlapping times."""
        # Book Therapist 1 from 10:00 to 11:00
        book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='10:00',
            items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
        )

        # Attempt to book Therapist 1 again during an overlapping slot (10:30 to 11:30)
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=self.test_date,
                start_time_str='10:30',
                items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
            )

    def test_shift_and_break_enforcement(self):
        """Ensure appointments cannot overlap lunch break or fall outside shifts."""
        # Break is 13:00 to 14:00
        ok, reason = is_therapist_available(self.therapist1, self.test_date, time(13, 0), time(14, 0), self.srv_massage)
        self.assertFalse(ok)
        self.assertIn("lunch break", reason)

        # Shift is 09:00 to 18:00
        ok, reason = is_therapist_available(self.therapist1, self.test_date, time(8, 0), time(9, 0), self.srv_massage)
        self.assertFalse(ok)
        self.assertIn("outside working shift", reason)

    def test_unqualified_therapist_rejection(self):
        """Therapist 2 is NOT qualified for Swedish Massage."""
        ok, reason = is_therapist_available(self.therapist2, self.test_date, time(10, 0), time(11, 0), self.srv_massage)
        self.assertFalse(ok)
        self.assertIn("not certified/qualified", reason)

    def test_automatic_fair_therapist_assignment(self):
        """Automatically assigns available qualified therapist with fewer bookings."""
        # Give Therapist 1 one booking on test_date
        book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='09:00',
            items_payload=[{'service_id': self.srv_facial.id, 'therapist_id': self.therapist1.id}],
        )

        # For another booking of Facial (both qualified), Therapist 2 has 0 bookings, Therapist 1 has 1 booking
        best = find_best_therapist_for_service(self.srv_facial, self.test_date, time(11, 0), time(11, 30))
        self.assertEqual(best, self.therapist2)

    def test_leave_enforcement(self):
        """Therapist on leave cannot be assigned."""
        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=self.test_date,
            end_date=self.test_date,
            reason='Personal Leave',
            status=TherapistLeave.LeaveStatus.APPROVED
        )
        ok, reason = is_therapist_available(self.therapist1, self.test_date, time(10, 0), time(11, 0), self.srv_massage)
        self.assertFalse(ok)
        self.assertIn("on scheduled leave", reason)

    def test_calendar_view_loads(self):
        """Test calendar Day view."""
        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('appointments:calendar') + f"?view=day&date={self.test_date}")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Appointment Calendar")

    # -------------------------------------------------------------------------
    # Comprehensive Verification Scenarios (Requirements 1 - 9)
    # -------------------------------------------------------------------------

    def test_scenario_1_time_slot_auto_assigns_eligible_therapist(self):
        """Scenario 1: Selecting a time slot identifies qualified therapists and auto-assigns an eligible therapist."""
        self.client.force_login(self.staff_user)
        url = reverse('appointments:api_availability') + f"?date={self.test_date}&services={self.srv_massage.id}&start_time=10:00"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(len(data['slots']) > 0)
        self.assertTrue(len(data['schedule']) == 1)
        item = data['schedule'][0]
        self.assertIsNotNone(item['assigned_therapist'])
        self.assertEqual(item['assigned_therapist']['id'], self.therapist1.id)
        self.assertEqual(item['assigned_therapist']['code'], self.therapist1.therapist_code)
        self.assertEqual(item['start_time'], '10:00')
        self.assertEqual(item['end_time'], '11:00')

    def test_scenario_2_unqualified_therapist_never_assigned(self):
        """Scenario 2: Unqualified therapist is never auto-assigned or manually assigned."""
        # Therapist 2 is NOT qualified for Swedish Massage
        self.client.force_login(self.staff_user)
        # Attempt manual booking of Therapist 2 for Massage
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=self.test_date,
                start_time_str='10:00',
                items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist2.id}],
                created_by=self.staff_user
            )

    def test_scenario_3_therapist_on_leave_excluded(self):
        """Scenario 3: A therapist on approved leave is excluded from availability."""
        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=self.test_date,
            end_date=self.test_date,
            reason='Medical Leave',
            status=TherapistLeave.LeaveStatus.APPROVED
        )
        self.client.force_login(self.staff_user)
        url = reverse('appointments:api_availability') + f"?date={self.test_date}&services={self.srv_massage.id}&start_time=10:00"
        response = self.client.get(url)
        data = response.json()
        item = data['schedule'][0]
        # Since Therapist 1 is on leave and Therapist 2 is unqualified for massage, no therapist available
        self.assertIsNone(item['assigned_therapist'])
        self.assertIn("No qualified therapist", item['error'])

    def test_scenario_4_break_timings_respected(self):
        """Scenario 4: Break timings (13:00 - 14:00) prevent booking."""
        avail, reason = is_therapist_available(self.therapist1, self.test_date, time(13, 0), time(14, 0), self.srv_massage)
        self.assertFalse(avail)
        self.assertIn("lunch break", reason)

        # Booking during break raises ValidationError
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=self.test_date,
                start_time_str='13:00',
                items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
                created_by=self.staff_user
            )

    def test_scenario_5_existing_appointment_conflicts_detected(self):
        """Scenario 5: Existing appointment conflicts are detected and prevent overlapping booking."""
        # First booking at 10:00 - 11:00
        book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='10:00',
            items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user
        )

        # Overlapping booking 10:30 - 11:30 must fail
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=self.test_date,
                start_time_str='10:30',
                items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
                created_by=self.staff_user
            )

    def test_scenario_6_sequential_services_therapist_assignments(self):
        """Scenario 6: Sequential services receive consecutive non-overlapping timings."""
        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='10:00',
            items_payload=[
                {'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id},
                {'service_id': self.srv_facial.id, 'therapist_id': 'ANY'},
            ],
            is_simultaneous=False,
            created_by=self.staff_user
        )
        items = list(appt.items.all())
        self.assertEqual(len(items), 2)
        # Treatment 1: 10:00 - 11:00
        self.assertEqual(items[0].start_time, time(10, 0))
        self.assertEqual(items[0].end_time, time(11, 0))
        # Treatment 2: 11:00 - 11:30
        self.assertEqual(items[1].start_time, time(11, 0))
        self.assertEqual(items[1].end_time, time(11, 30))

    def test_scenario_7_simultaneous_services_receive_different_therapists(self):
        """Scenario 7: Simultaneous services receive distinct therapists and cannot assign the same therapist."""
        # Both therapist1 and therapist2 are qualified for srv_facial
        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='10:00',
            items_payload=[
                {'service_id': self.srv_facial.id, 'therapist_id': 'ANY'},
                {'service_id': self.srv_facial.id, 'therapist_id': 'ANY'},
            ],
            is_simultaneous=True,
            created_by=self.staff_user
        )
        items = list(appt.items.all())
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].start_time, time(10, 0))
        self.assertEqual(items[1].start_time, time(10, 0))
        # Must be assigned to different therapists
        self.assertNotEqual(items[0].therapist_id, items[1].therapist_id)

        # Attempting to assign the SAME therapist to two simultaneous treatments must fail
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=self.test_date,
                start_time_str='10:00',
                items_payload=[
                    {'service_id': self.srv_facial.id, 'therapist_id': self.therapist1.id},
                    {'service_id': self.srv_facial.id, 'therapist_id': self.therapist1.id},
                ],
                is_simultaneous=True,
                created_by=self.staff_user
            )

    def test_scenario_8_manual_therapist_selection(self):
        """Scenario 8: Staff can manually select another eligible therapist."""
        # Both therapist 1 and 2 qualified for facial. Staff explicitly picks therapist 2
        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='11:00',
            items_payload=[
                {'service_id': self.srv_facial.id, 'therapist_id': self.therapist2.id},
            ],
            created_by=self.staff_user
        )
        item = appt.items.first()
        self.assertEqual(item.therapist, self.therapist2)

    def test_scenario_9_customer_and_staff_visibility(self):
        """Scenario 9: Customer sees name, code, specialization, experience; staff also sees contact phone."""
        # Create customer user account
        u_cust = User.objects.create_user(username='cust_viewer', password='pwd')
        u_cust.profile.role = Role.CUSTOMER
        u_cust.profile.save()
        customer_obj = Customer.objects.get(user=u_cust)

        appt = book_appointment_with_items(
            customer=customer_obj,
            appt_date=self.test_date,
            start_time_str='11:00',
            items_payload=[
                {'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id},
            ],
            created_by=self.staff_user
        )

        # Customer views appointment details
        self.client.force_login(u_cust)
        res_cust = self.client.get(reverse('appointments:detail', kwargs={'pk': appt.pk}))
        self.assertEqual(res_cust.status_code, 200)
        self.assertContains(res_cust, self.therapist1.full_name)
        self.assertContains(res_cust, self.therapist1.therapist_code)
        self.assertContains(res_cust, "Deep Tissue")
        # Phone number must NOT be exposed to customer
        self.assertNotContains(res_cust, self.therapist1.phone)

        # Customer portal shows assigned therapist
        res_portal = self.client.get(reverse('customers:portal'))
        self.assertEqual(res_portal.status_code, 200)
        self.assertContains(res_portal, self.therapist1.therapist_code)
        self.assertContains(res_portal, self.therapist1.full_name)

        # Staff views appointment details
        self.client.force_login(self.staff_user)
        res_staff = self.client.get(reverse('appointments:detail', kwargs={'pk': appt.pk}))
        self.assertEqual(res_staff.status_code, 200)
        self.assertContains(res_staff, self.therapist1.full_name)
        self.assertContains(res_staff, self.therapist1.therapist_code)
        self.assertContains(res_staff, self.therapist1.phone)

    def test_scenario_10_changing_date_or_time_recalculates_availability(self):
        """Scenario 10: Changing date or time recalculates availability."""
        # Book therapist 1 at 10:00 on test_date
        book_appointment_with_items(
            customer=self.customer,
            appt_date=self.test_date,
            start_time_str='10:00',
            items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user
        )

        self.client.force_login(self.staff_user)
        # Check slot 10:00 on test_date: Therapist 1 is busy -> no therapist available for massage
        res1 = self.client.get(reverse('appointments:api_availability') + f"?date={self.test_date}&services={self.srv_massage.id}&start_time=10:00")
        data1 = res1.json()
        self.assertIsNone(data1['schedule'][0]['assigned_therapist'])

        # Check slot 14:00 on test_date: Therapist 1 is free -> therapist 1 is assigned
        res2 = self.client.get(reverse('appointments:api_availability') + f"?date={self.test_date}&services={self.srv_massage.id}&start_time=14:00")
        data2 = res2.json()
        self.assertIsNotNone(data2['schedule'][0]['assigned_therapist'])
        self.assertEqual(data2['schedule'][0]['assigned_therapist']['id'], self.therapist1.id)

    def test_walk_in_customer_without_account_can_book_and_receive_invoice(self):
        """Customers without login accounts can receive appointments and invoices normally."""
        walk_in = Customer.objects.create(
            first_name='Amit',
            last_name='Verma',
            phone='+91 97777 88888',
            status=CustomerStatus.ACTIVE
        )
        self.assertIsNone(walk_in.user)

        # Book appointment
        appt = book_appointment_with_items(
            customer=walk_in,
            appt_date=self.test_date,
            start_time_str='11:00',
            items_payload=[{'service_id': self.srv_massage.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user
        )
        self.assertIsNotNone(appt)
        self.assertEqual(appt.customer, walk_in)

        # Create invoice
        from billing.services import create_invoice_for_appointment
        invoice = create_invoice_for_appointment(
            appointment=appt,
            user=self.staff_user
        )
        self.assertEqual(invoice.customer, walk_in)
        self.assertIsNone(invoice.customer.user)

        # Generating portal account later preserves the appointment and invoice
        self.client.force_login(self.staff_user)
        resp = self.client.post(reverse('customers:generate_account', kwargs={'pk': walk_in.pk}))
        self.assertEqual(resp.status_code, 302)

        walk_in.refresh_from_db()
        self.assertIsNotNone(walk_in.user)
        self.assertEqual(walk_in.user.username, 'amitverma')

        # Customer logs into portal and sees their appointment service and invoice
        self.client.force_login(walk_in.user)
        portal_resp = self.client.get(reverse('customers:portal'))
        self.assertEqual(portal_resp.status_code, 200)
        self.assertContains(portal_resp, self.srv_massage.name)
        self.assertContains(portal_resp, invoice.invoice_number)

    def test_client_selection_dropdown_shows_only_valid_customers(self):
        """
        Client selection dropdown in Create Appointment form must display ONLY:
        1. Customers registered through online self-registration / portal accounts.
        2. Walk-in customers created by staff/admin without portal accounts.
        Must EXCLUDE:
        3. Therapist accounts.
        4. Staff accounts.
        5. Admin accounts.
        """
        from appointments.forms import AppointmentCreateForm
        from customers.models import get_valid_appointment_customers

        # 1. Customer with portal account
        u_cust = User.objects.create_user(username='customer_portal_user', password='pwd')
        u_cust.profile.role = Role.CUSTOMER
        u_cust.profile.save()
        cust_portal = Customer.objects.filter(user=u_cust).first()
        if not cust_portal:
            cust_portal = Customer.objects.create(
                user=u_cust,
                first_name='Portal',
                last_name='Customer',
                phone='+91 91111 00001',
                status=CustomerStatus.ACTIVE
            )
        else:
            cust_portal.first_name = 'Portal'
            cust_portal.last_name = 'Customer'
            cust_portal.status = CustomerStatus.ACTIVE
            cust_portal.save()

        # 2. Walk-in customer without portal account (user=None)
        cust_walkin = Customer.objects.create(
            first_name='Walkin',
            last_name='Client',
            phone='+91 91111 00002',
            user=None,
            status=CustomerStatus.ACTIVE
        )

        # 3. Therapist account (with Therapist record and associated Customer record)
        u_ther = User.objects.create_user(username='therapist_dr_roy', password='pwd')
        u_ther.profile.role = Role.THERAPIST
        u_ther.profile.save()
        ther_obj = Therapist.objects.filter(user=u_ther).first()
        if not ther_obj:
            ther_obj = Therapist.objects.create(
                user=u_ther,
                phone='+91 91111 00003',
                experience_years=5,
                specialization='Deep Tissue',
                status=TherapistStatus.AVAILABLE
            )
        ther_cust = Customer.objects.filter(user=u_ther).first()
        if not ther_cust:
            ther_cust = Customer.objects.create(
                user=u_ther,
                first_name='Roy',
                last_name='Therapist',
                phone='+91 91111 00003',
                status=CustomerStatus.ACTIVE
            )

        # 4. Staff account
        u_staff = User.objects.create_user(username='staff_desk_clerk', is_staff=True, password='pwd')
        u_staff.profile.role = Role.STAFF
        u_staff.profile.save()
        staff_cust = Customer.objects.filter(user=u_staff).first()
        if not staff_cust:
            staff_cust = Customer.objects.create(
                user=u_staff,
                first_name='Staff',
                last_name='Clerk',
                phone='+91 91111 00004',
                status=CustomerStatus.ACTIVE
            )

        # 5. Admin account
        u_admin = User.objects.create_superuser(username='super_spa_admin', password='pwd', email='admin@spa.com')
        u_admin.profile.role = Role.ADMIN
        u_admin.profile.save()
        admin_cust = Customer.objects.filter(user=u_admin).first()
        if not admin_cust:
            admin_cust = Customer.objects.create(
                user=u_admin,
                first_name='Super',
                last_name='Admin',
                phone='+91 91111 00005',
                status=CustomerStatus.ACTIVE
            )

        # Verify get_valid_appointment_customers() query directly
        valid_qs = list(get_valid_appointment_customers())
        self.assertIn(cust_portal, valid_qs)
        self.assertIn(cust_walkin, valid_qs)
        self.assertNotIn(ther_cust, valid_qs)
        self.assertNotIn(staff_cust, valid_qs)
        self.assertNotIn(admin_cust, valid_qs)

        # Verify AppointmentCreateForm customer field queryset
        form = AppointmentCreateForm()
        form_cust_qs = list(form.fields['customer'].queryset)
        self.assertIn(cust_portal, form_cust_qs)
        self.assertIn(cust_walkin, form_cust_qs)
        self.assertNotIn(ther_cust, form_cust_qs)
        self.assertNotIn(staff_cust, form_cust_qs)
        self.assertNotIn(admin_cust, form_cust_qs)

        # Verify Staff Create Appointment Page (GET)
        self.client.force_login(self.staff_user)
        res = self.client.get(reverse('appointments:create'))
        self.assertEqual(res.status_code, 200)

        # Context check
        context_custs = list(res.context['customers'])
        self.assertIn(cust_portal, context_custs)
        self.assertIn(cust_walkin, context_custs)
        self.assertNotIn(ther_cust, context_custs)
        self.assertNotIn(staff_cust, context_custs)
        self.assertNotIn(admin_cust, context_custs)

        # HTML content check
        self.assertContains(res, f'value="{cust_portal.id}"')
        self.assertContains(res, f'value="{cust_walkin.id}"')
        self.assertNotContains(res, f'value="{ther_cust.id}"')
        self.assertNotContains(res, f'value="{staff_cust.id}"')
        self.assertNotContains(res, f'value="{admin_cust.id}"')

        # Submitting therapist as client must fail validation and not create appointment
        import json
        payload = [{
            'service_id': self.srv_massage.id,
            'therapist_id': self.therapist1.id
        }]
        res_fail_ther = self.client.post(reverse('appointments:create'), {
            'customer_id': ther_cust.id,
            'appointment_date': self.test_date.strftime('%Y-%m-%d'),
            'start_time': '10:00',
            'items_payload': json.dumps(payload),
        })
        self.assertEqual(res_fail_ther.status_code, 200)
        self.assertContains(res_fail_ther, "Please select a valid registered or walk-in client")
        self.assertFalse(Appointment.objects.filter(customer=ther_cust).exists())



