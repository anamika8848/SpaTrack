from datetime import date, time, timedelta
from decimal import Decimal
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from accounts.models import Role
from catalog.models import Category, Service
from therapists.models import Therapist, TherapistStatus, TherapistLeave


class TherapistManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(username='admin_t', password='pwd')
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        self.category = Category.objects.create(name='Therapies')
        self.service = Service.objects.create(
            name='Aromatherapy',
            category=self.category,
            description='Relaxing oil therapy',
            duration_minutes=60,
            original_price=Decimal('1500.00'),
            offer_price=Decimal('1200.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )

    # ----------------------------------------------------------------
    # Existing tests (preserved)
    # ----------------------------------------------------------------

    def test_therapist_creation_and_qualifications(self):
        t_user = User.objects.create_user(username='therapist_test1', password='pwd')
        therapist = Therapist.objects.create(
            user=t_user,
            phone='+91 97777 00001',
            experience_years=3,
            specialization='Aromatherapy & Reflexology',
            working_days='MON,TUE,WED,THU,FRI'
        )
        therapist.qualified_services.add(self.service)

        self.assertTrue(therapist.therapist_code.startswith('THER-'))
        self.assertTrue(therapist.is_working_on_day('MON'))
        self.assertTrue(therapist.is_working_on_day('FRI'))
        self.assertFalse(therapist.is_working_on_day('SAT'))
        self.assertEqual(therapist.qualified_services.count(), 1)

    def test_leave_creation(self):
        t_user = User.objects.create_user(username='therapist_test2', password='pwd')
        therapist = Therapist.objects.create(user=t_user, phone='+91 97777 00002')
        leave = TherapistLeave.objects.create(
            therapist=therapist,
            start_date='2026-12-01',
            end_date='2026-12-05',
            reason='Annual Vacation',
            status=TherapistLeave.LeaveStatus.APPROVED
        )
        self.assertEqual(therapist.leaves.count(), 1)
        self.assertEqual(leave.status, 'APPROVED')

    # ----------------------------------------------------------------
    # New tests: TherapistForm.save() via HTTP POST (the actual bug path)
    # ----------------------------------------------------------------

    def _create_therapist_via_form(self, username='ther_via_form', password='SecurePass123!'):
        """Helper: submit the therapist creation form as admin and return response."""
        self.client.login(username='admin_t', password='pwd')
        return self.client.post(reverse('therapists:create'), {
            'first_name': 'Ravi',
            'last_name': 'Kumar',
            'username': username,
            'email': 'ravi@spatrack.com',
            'password': password,
            'phone': '+91 98765 11111',
            'gender': 'M',
            'experience_years': 5,
            'specialization': 'Deep Tissue & Ayurvedic',
            'bio': 'Certified practitioner with 5 years experience.',
            'working_days': 'MON,TUE,WED,THU,FRI,SAT',
            'shift_start_time': '09:00',
            'shift_end_time': '18:00',
            'break_start_time': '13:00',
            'break_end_time': '14:00',
            'status': TherapistStatus.AVAILABLE,
            'qualified_services': [self.service.pk],
        })

    def test_create_therapist_via_form_no_integrity_error(self):
        """Creating a new therapist via the admin form must not raise IntegrityError 1062."""
        response = self._create_therapist_via_form(username='ther_no_dupe')
        # Successful creation redirects (302) to the therapist detail page.
        self.assertEqual(response.status_code, 302,
            "Expected redirect after creation; got non-302 (form may have errors or IntegrityError).")

    def test_create_therapist_exactly_one_record(self):
        """Exactly one Therapist row must exist for the new user — no duplicates."""
        self._create_therapist_via_form(username='ther_one_record')
        therapist_user = User.objects.get(username='ther_one_record')
        count = Therapist.objects.filter(user=therapist_user).count()
        self.assertEqual(count, 1, f"Expected 1 Therapist record, found {count}.")

    def test_create_therapist_correct_role_assigned(self):
        """Newly created therapist must have Role.THERAPIST on their Profile."""
        self._create_therapist_via_form(username='ther_role_check')
        therapist_user = User.objects.get(username='ther_role_check')
        self.assertEqual(therapist_user.profile.role, Role.THERAPIST)

    def test_create_therapist_all_professional_fields_saved(self):
        """All submitted professional details must be persisted on the Therapist record."""
        self._create_therapist_via_form(username='ther_fields_check')
        therapist_user = User.objects.get(username='ther_fields_check')
        therapist = Therapist.objects.get(user=therapist_user)

        self.assertEqual(therapist.phone, '+91 98765 11111')
        self.assertEqual(therapist.experience_years, 5)
        self.assertEqual(therapist.specialization, 'Deep Tissue & Ayurvedic')
        self.assertEqual(therapist.working_days, 'MON,TUE,WED,THU,FRI,SAT')
        self.assertEqual(str(therapist.shift_start_time), '09:00:00')
        self.assertEqual(str(therapist.shift_end_time), '18:00:00')
        self.assertEqual(therapist.status, TherapistStatus.AVAILABLE)
        self.assertEqual(therapist_user.first_name, 'Ravi')
        self.assertEqual(therapist_user.last_name, 'Kumar')

    def test_create_therapist_qualified_services_m2m_saved(self):
        """The submitted qualified_services ManyToMany relation must be saved."""
        self._create_therapist_via_form(username='ther_m2m_check')
        therapist_user = User.objects.get(username='ther_m2m_check')
        therapist = Therapist.objects.get(user=therapist_user)
        self.assertIn(self.service, therapist.qualified_services.all())

    def test_new_therapist_login_account_works(self):
        """The newly created therapist account must be usable for login."""
        self._create_therapist_via_form(username='ther_login_check', password='SecurePass123!')
        # Log out admin first
        self.client.logout()
        logged_in = self.client.login(username='ther_login_check', password='SecurePass123!')
        self.assertTrue(logged_in, "New therapist login account is not usable.")

    def test_edit_existing_therapist_does_not_create_duplicate(self):
        """Editing an existing therapist must NOT create an additional Therapist record."""
        self._create_therapist_via_form(username='ther_edit_base')
        therapist_user = User.objects.get(username='ther_edit_base')
        therapist = Therapist.objects.get(user=therapist_user)

        self.client.login(username='admin_t', password='pwd')
        self.client.post(reverse('therapists:edit', kwargs={'pk': therapist.pk}), {
            'first_name': 'Ravi',
            'last_name': 'Kumar',
            'username': 'ther_edit_base',
            'email': 'ravi.edited@spatrack.com',
            'password': '',
            'phone': '+91 98765 22222',
            'gender': 'M',
            'experience_years': 6,
            'specialization': 'Swedish & Hot Stone',
            'bio': 'Updated bio.',
            'working_days': 'MON,TUE,WED,THU,FRI',
            'shift_start_time': '10:00',
            'shift_end_time': '19:00',
            'break_start_time': '14:00',
            'break_end_time': '15:00',
            'status': TherapistStatus.AVAILABLE,
            'qualified_services': [self.service.pk],
        })

        count = Therapist.objects.filter(user=therapist_user).count()
        self.assertEqual(count, 1, "Edit operation created a duplicate Therapist record.")

    def test_edit_therapist_updates_fields_correctly(self):
        """Editing an existing therapist must update all submitted fields."""
        self._create_therapist_via_form(username='ther_edit_fields')
        therapist_user = User.objects.get(username='ther_edit_fields')
        therapist = Therapist.objects.get(user=therapist_user)

        self.client.login(username='admin_t', password='pwd')
        self.client.post(reverse('therapists:edit', kwargs={'pk': therapist.pk}), {
            'first_name': 'Ravi',
            'last_name': 'Kumar',
            'username': 'ther_edit_fields',
            'email': 'ravi.updated@spatrack.com',
            'password': '',
            'phone': '+91 98765 33333',
            'gender': 'M',
            'experience_years': 7,
            'specialization': 'Reflexology',
            'bio': '',
            'working_days': 'MON,WED,FRI',
            'shift_start_time': '10:00',
            'shift_end_time': '17:00',
            'break_start_time': '13:00',
            'break_end_time': '14:00',
            'status': TherapistStatus.AVAILABLE,
            'qualified_services': [],
        })

        therapist.refresh_from_db()
        self.assertEqual(therapist.phone, '+91 98765 33333')
        self.assertEqual(therapist.experience_years, 7)
        self.assertEqual(therapist.specialization, 'Reflexology')
        self.assertEqual(therapist.working_days, 'MON,WED,FRI')

    def test_sequential_therapist_code_from_highest_numeric_code(self):
        """Code generation must find the highest existing numeric code and increment it."""
        u1 = User.objects.create_user(username='ther_high_code', password='pwd')
        t1 = Therapist.objects.create(user=u1, therapist_code='THER-0015')

        u2 = User.objects.create_user(username='ther_next_code', password='pwd')
        t2 = Therapist.objects.create(user=u2)
        self.assertEqual(t2.therapist_code, 'THER-0016')

    def test_therapist_code_generation_via_profile_signal(self):
        """Profile post_save signal auto-creates Therapist with sequential code."""
        u = User.objects.create_user(username='ther_signal_gen', password='pwd')
        u.profile.role = Role.THERAPIST
        u.profile.save()

        therapist = Therapist.objects.get(user=u)
        self.assertTrue(therapist.therapist_code.startswith('THER-'))
        self.assertRegex(therapist.therapist_code, r'^THER-\d{4}$')

    def test_therapist_model_ordering(self):
        """Model default ordering must be ascending therapist_code."""
        self.assertEqual(list(Therapist._meta.ordering), ['therapist_code'])

    def test_therapist_list_view_ordered_by_therapist_code(self):
        """Therapist list view must display practitioners ordered ascending by therapist_code."""
        u_z = User.objects.create_user(username='ther_z', first_name='Zara', password='pwd')
        t_z = Therapist.objects.create(user=u_z, therapist_code='THER-0001')

        u_a = User.objects.create_user(username='ther_a', first_name='Adam', password='pwd')
        t_a = Therapist.objects.create(user=u_a, therapist_code='THER-0002')

        self.client.login(username='admin_t', password='pwd')
        response = self.client.get(reverse('therapists:list'))
        self.assertEqual(response.status_code, 200)

        therapists = list(response.context['therapists'])
        codes = [t.therapist_code for t in therapists]
        self.assertEqual(codes, sorted(codes))

    def test_therapist_dashboard_shows_upcoming_appointments(self):
        """Dashboard displays upcoming appointment details for the logged-in therapist."""
        from datetime import date, time, timedelta
        from customers.models import Customer
        from appointments.models import Appointment, AppointmentItem, AppointmentStatus

        # Create therapist
        u = User.objects.create_user(username='ther_dashboard_test', password='pwd')
        u.profile.role = Role.THERAPIST
        u.profile.save()
        therapist = Therapist.objects.get(user=u)

        # Create customer
        customer = Customer.objects.create(
            first_name='Anil',
            last_name='Kapoor',
            phone='+91 98888 77777'
        )

        # Future appointment (e.g. tomorrow)
        tomorrow = date.today() + timedelta(days=1)
        appt = Appointment.objects.create(
            booking_reference='APT-2026-TEST1',
            customer=customer,
            appointment_date=tomorrow,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=AppointmentStatus.CONFIRMED,
            subtotal=Decimal('1200.00'),
            tax_amount=Decimal('216.00'),
            grand_total=Decimal('1416.00'),
            created_by=self.admin_user
        )
        AppointmentItem.objects.create(
            appointment=appt,
            service=self.service,
            therapist=therapist,
            start_time=time(10, 0),
            end_time=time(11, 0),
            duration_minutes=60,
            original_price=Decimal('1500.00'),
            offer_price=Decimal('1200.00'),
            final_price=Decimal('1416.00'),
            status=AppointmentStatus.CONFIRMED
        )

        self.client.force_login(u)
        response = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(response.status_code, 200)

        # Assert all required fields appear
        self.assertContains(response, 'Anil Kapoor')
        self.assertContains(response, 'APT-2026-TEST1')
        self.assertContains(response, self.service.name)
        self.assertContains(response, '10:00 AM')
        self.assertContains(response, '11:00 AM')
        self.assertContains(response, '60 mins')
        self.assertContains(response, '+91 98888 77777')
        self.assertContains(response, 'Confirmed')
        self.assertContains(response, 'View Details')
        self.assertContains(response, reverse('appointments:detail', kwargs={'pk': appt.pk}))

    def test_therapist_cannot_see_other_therapist_appointments(self):
        """A therapist cannot see appointments assigned to other therapists."""
        from datetime import date, time, timedelta
        from customers.models import Customer
        from appointments.models import Appointment, AppointmentItem, AppointmentStatus

        # Therapist 1
        u1 = User.objects.create_user(username='ther1', password='pwd')
        u1.profile.role = Role.THERAPIST
        u1.profile.save()
        t1 = Therapist.objects.get(user=u1)

        # Therapist 2
        u2 = User.objects.create_user(username='ther2', password='pwd')
        u2.profile.role = Role.THERAPIST
        u2.profile.save()
        t2 = Therapist.objects.get(user=u2)

        customer = Customer.objects.create(first_name='Seema', phone='+91 97777 12345')
        future_date = date.today() + timedelta(days=2)
        appt = Appointment.objects.create(
            booking_reference='APT-2026-FOR-T1',
            customer=customer,
            appointment_date=future_date,
            start_time=time(14, 0),
            end_time=time(15, 0),
            status=AppointmentStatus.CONFIRMED,
            subtotal=Decimal('1200.00'),
            tax_amount=Decimal('216.00'),
            grand_total=Decimal('1416.00'),
            created_by=self.admin_user
        )
        AppointmentItem.objects.create(
            appointment=appt,
            service=self.service,
            therapist=t1,
            start_time=time(14, 0),
            end_time=time(15, 0),
            duration_minutes=60,
            original_price=Decimal('1500.00'),
            offer_price=Decimal('1200.00'),
            final_price=Decimal('1416.00'),
            status=AppointmentStatus.CONFIRMED
        )

        # Log in as Therapist 2 -> cannot see Therapist 1's appointment
        self.client.force_login(u2)
        response = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'APT-2026-FOR-T1')
        self.assertNotContains(response, 'Seema')

        # Detail view access control
        detail_resp = self.client.get(reverse('appointments:detail', kwargs={'pk': appt.pk}))
        self.assertEqual(detail_resp.status_code, 302)
        self.assertIn(reverse('therapists:dashboard'), detail_resp.url)

    def test_therapist_dashboard_empty_state(self):
        """Friendly empty state is displayed when therapist has no upcoming bookings."""
        u = User.objects.create_user(username='ther_empty_test', password='pwd')
        u.profile.role = Role.THERAPIST
        u.profile.save()

        self.client.force_login(u)
        response = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No upcoming appointments scheduled')


class TherapistLiveAvailabilityTests(TestCase):
    """
    Complete test suite covering all 14 Therapist Live Availability Status
    and Leave Management requirements.
    """

    def setUp(self):
        from datetime import time
        from customers.models import Customer

        self.client = Client()

        # 1. Admin User
        self.admin_user = User.objects.create_superuser(username='admin_avail_user', password='pwd')
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        # 2. Front-Desk Staff User
        self.staff_user = User.objects.create_user(username='staff_avail_user', password='pwd')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # 3. Customer User & Profile
        self.cust_user = User.objects.create_user(username='cust_avail_user', password='pwd')
        self.cust_user.profile.role = Role.CUSTOMER
        self.cust_user.profile.save()
        self.customer = Customer.objects.filter(user=self.cust_user).first()
        if not self.customer:
            self.customer = Customer.objects.create(
                user=self.cust_user,
                first_name='Ananya',
                last_name='Das',
                phone='+91 91111 22222',
                email='ananya@spatrack.com'
            )
        else:
            self.customer.first_name = 'Ananya'
            self.customer.last_name = 'Das'
            self.customer.save()

        # 4. Catalog Services
        self.category = Category.objects.create(name='Wellness Therapies')
        self.service1 = Service.objects.create(
            name='Swedish Massage',
            category=self.category,
            duration_minutes=60,
            original_price=Decimal('2000.00'),
            offer_price=Decimal('1800.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )
        self.service2 = Service.objects.create(
            name='Deep Tissue Massage',
            category=self.category,
            duration_minutes=60,
            original_price=Decimal('2500.00'),
            offer_price=Decimal('2200.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )

        # 5. Therapist 1 (Aarav Sharma)
        self.t1_user = User.objects.create_user(username='ther1_aarav', password='pwd')
        self.t1_user.first_name = 'Aarav'
        self.t1_user.last_name = 'Sharma'
        self.t1_user.save()
        self.t1_user.profile.role = Role.THERAPIST
        self.t1_user.profile.save()
        self.therapist1 = Therapist.objects.get(user=self.t1_user)
        self.therapist1.working_days = 'MON,TUE,WED,THU,FRI,SAT,SUN'
        self.therapist1.shift_start_time = time(8, 0)
        self.therapist1.shift_end_time = time(20, 0)
        self.therapist1.break_start_time = time(13, 0)
        self.therapist1.break_end_time = time(14, 0)
        self.therapist1.status = TherapistStatus.AVAILABLE
        self.therapist1.save()
        self.therapist1.qualified_services.add(self.service1, self.service2)

        # 6. Therapist 2 (Meena Nair)
        self.t2_user = User.objects.create_user(username='ther2_meena', password='pwd')
        self.t2_user.first_name = 'Meena'
        self.t2_user.last_name = 'Nair'
        self.t2_user.save()
        self.t2_user.profile.role = Role.THERAPIST
        self.t2_user.profile.save()
        self.therapist2 = Therapist.objects.get(user=self.t2_user)
        self.therapist2.working_days = 'MON,TUE,WED,THU,FRI,SAT,SUN'
        self.therapist2.shift_start_time = time(8, 0)
        self.therapist2.shift_end_time = time(20, 0)
        self.therapist2.break_start_time = time(13, 0)
        self.therapist2.break_end_time = time(14, 0)
        self.therapist2.status = TherapistStatus.AVAILABLE
        self.therapist2.save()
        self.therapist2.qualified_services.add(self.service1, self.service2)

    def test_01_therapist_changes_status_to_available(self):
        """1. Therapist changes status to Available."""
        self.therapist1.status = TherapistStatus.OFFLINE
        self.therapist1.save()

        self.client.force_login(self.t1_user)
        response = self.client.post(reverse('therapists:change_status'), {'status': 'AVAILABLE'})
        self.assertEqual(response.status_code, 302)

        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.AVAILABLE)
        self.assertIsNotNone(self.therapist1.status_updated_at)

    def test_02_therapist_changes_status_to_taking_a_break(self):
        """2. Therapist changes status to Taking a Break."""
        self.client.force_login(self.t1_user)
        response = self.client.post(reverse('therapists:change_status'), {'status': 'ON_BREAK'})
        self.assertEqual(response.status_code, 302)

        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.ON_BREAK)

    def test_03_therapist_changes_status_to_offline(self):
        """3. Therapist changes status to Offline."""
        self.client.force_login(self.t1_user)
        response = self.client.post(reverse('therapists:change_status'), {'status': 'OFFLINE'})
        self.assertEqual(response.status_code, 302)

        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.OFFLINE)

    def test_04_therapist_cannot_change_another_therapist_status(self):
        """4. Therapist cannot change another therapist's status."""
        self.client.force_login(self.t1_user)
        # Malicious POST attempting to update therapist2 by supplying external parameters
        response = self.client.post(reverse('therapists:change_status'), {
            'status': 'OFFLINE',
            'therapist_id': self.therapist2.id,
        })
        self.assertEqual(response.status_code, 302)

        self.therapist2.refresh_from_db()
        # Therapist 2 must remain AVAILABLE
        self.assertEqual(self.therapist2.status, TherapistStatus.AVAILABLE)

        # Unauthenticated request must be denied
        self.client.logout()
        unauth_resp = self.client.post(reverse('therapists:change_status'), {'status': 'OFFLINE'})
        self.assertEqual(unauth_resp.status_code, 302)
        self.assertIn('login', unauth_resp.url)

    def test_05_admin_approved_leave_automatically_makes_therapist_unavailable(self):
        """5. Admin-approved leave automatically makes the therapist unavailable."""
        from datetime import date, time, timedelta
        from appointments.services import is_therapist_available

        today = date.today()
        # Admin creates and approves leave covering today
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today,
            end_date=today + timedelta(days=2),
            reason='Annual Leave',
            status=TherapistLeave.LeaveStatus.APPROVED,
            approved_by=self.admin_user
        )

        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.ON_LEAVE)

        # Check availability
        avail, reason = is_therapist_available(self.therapist1, today, time(10, 0), time(11, 0), self.service1)
        self.assertFalse(avail)
        self.assertIn("leave", reason.lower())

    def test_06_therapist_cannot_receive_new_assignments_during_leave(self):
        """6. Therapist cannot receive new assignments during leave."""
        from datetime import date, time, timedelta
        from django.core.exceptions import ValidationError
        from appointments.services import book_appointment_with_items, get_available_therapists_for_service

        today = date.today()
        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today,
            end_date=today + timedelta(days=2),
            status=TherapistLeave.LeaveStatus.APPROVED,
            approved_by=self.admin_user
        )
        self.therapist1.refresh_from_db()

        # Slot availability check excludes therapist1
        available_therapists = get_available_therapists_for_service(self.service1, today, time(10, 0), time(11, 0))
        self.assertNotIn(self.therapist1, available_therapists)

        # Explicit booking attempt raises ValidationError
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=today,
                start_time_str='10:00',
                items_payload=[{'service_id': self.service1.id, 'therapist_id': self.therapist1.id}],
                created_by=self.staff_user
            )

    def test_07_therapist_can_initiate_early_return(self):
        """7. Therapist can initiate early return."""
        from datetime import date, timedelta

        today = date.today()
        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today,
            end_date=today + timedelta(days=3),
            reason='Rest',
            status=TherapistLeave.LeaveStatus.APPROVED,
            approved_by=self.admin_user
        )
        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.ON_LEAVE)

        # Therapist visits workspace: sees button and leave details
        self.client.force_login(self.t1_user)
        dashboard_resp = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(dashboard_resp.status_code, 200)
        self.assertContains(dashboard_resp, "I'm Available Now")
        self.assertContains(dashboard_resp, "You are currently on approved leave")

        # Therapist confirms early return
        post_resp = self.client.post(reverse('therapists:early_return'))
        self.assertEqual(post_resp.status_code, 302)

        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.AVAILABLE)

    def test_08_early_return_updates_leave_record_correctly(self):
        """8. Early return updates the leave record correctly."""
        from datetime import date, timedelta

        today = date.today()
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=3),
            reason='Family visit',
            status=TherapistLeave.LeaveStatus.APPROVED,
            approved_by=self.admin_user
        )

        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:early_return'))

        leave.refresh_from_db()
        self.assertTrue(leave.is_early_return)
        self.assertEqual(leave.early_return_date, today)
        self.assertIsNotNone(leave.early_return_at)
        # End date shortened to day before early return
        self.assertEqual(leave.end_date, today - timedelta(days=1))

    def test_09_early_returning_therapist_becomes_eligible_for_new_appointments(self):
        """9. Early-returning therapist becomes eligible for new appointments."""
        from datetime import date, time, timedelta
        from appointments.services import is_therapist_available, book_appointment_with_items
        from appointments.models import AppointmentStatus

        today = date.today()
        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today,
            end_date=today + timedelta(days=3),
            status=TherapistLeave.LeaveStatus.APPROVED,
            approved_by=self.admin_user
        )

        # Early return
        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:early_return'))
        self.therapist1.refresh_from_db()

        # Check eligibility immediately
        avail, reason = is_therapist_available(self.therapist1, today, time(10, 0), time(11, 0), self.service1)
        self.assertTrue(avail, f"Therapist should be available after early return, got: {reason}")

        # Successfully book appointment
        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=today,
            start_time_str='10:00',
            items_payload=[{'service_id': self.service1.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user,
            status=AppointmentStatus.CONFIRMED
        )
        self.assertIsNotNone(appt.id)
        self.assertEqual(appt.items.first().therapist, self.therapist1)

    def test_10_leave_history_is_preserved(self):
        """10. Leave history is preserved (audit trail)."""
        from datetime import date, timedelta

        today = date.today()
        original_start = today - timedelta(days=2)
        original_end = today + timedelta(days=4)

        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=original_start,
            end_date=original_end,
            reason='Conference',
            status=TherapistLeave.LeaveStatus.APPROVED,
            approved_by=self.admin_user
        )

        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:early_return'))

        leave.refresh_from_db()
        # Original dates and approval information must be preserved
        self.assertEqual(leave.original_start_date, original_start)
        self.assertEqual(leave.original_end_date, original_end)
        self.assertEqual(leave.approved_by, self.admin_user)
        self.assertEqual(leave.early_return_date, today)
        self.assertIsNotNone(leave.early_return_at)

        # Ensure original leave record was NOT deleted
        self.assertEqual(TherapistLeave.objects.filter(therapist=self.therapist1).count(), 1)

    def test_11_staff_dashboard_displays_updated_status(self):
        """11. Staff dashboard displays the updated status with colored badges."""
        self.therapist1.status = TherapistStatus.AVAILABLE
        self.therapist1.save()
        self.therapist2.status = TherapistStatus.ON_BREAK
        self.therapist2.save()

        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('dashboard:staff_dashboard'))
        self.assertEqual(response.status_code, 200)

        # Aarav Sharma: Available
        self.assertContains(response, 'Aarav Sharma')
        self.assertContains(response, self.therapist1.therapist_code)
        self.assertContains(response, 'Available')

        # Meena Nair: Taking a Break
        self.assertContains(response, 'Meena Nair')
        self.assertContains(response, self.therapist2.therapist_code)
        self.assertContains(response, 'Taking a Break')

        # Filter option test
        filter_resp = self.client.get(reverse('dashboard:staff_dashboard') + '?status=AVAILABLE')
        self.assertEqual(filter_resp.status_code, 200)
        self.assertContains(filter_resp, 'Aarav Sharma')
        self.assertNotContains(filter_resp, 'Meena Nair')

    def test_12_existing_confirmed_appointments_remain_unchanged(self):
        """12. Existing confirmed appointments remain unchanged when therapist changes availability."""
        from datetime import date
        from appointments.services import book_appointment_with_items
        from appointments.models import AppointmentStatus

        today = date.today()
        # Pre-existing confirmed appointment
        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=today,
            start_time_str='11:00',
            items_payload=[{'service_id': self.service1.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user,
            status=AppointmentStatus.CONFIRMED
        )
        self.assertEqual(appt.status, AppointmentStatus.CONFIRMED)

        # Therapist goes on break
        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:change_status'), {'status': 'ON_BREAK'})

        # Verify booking is intact
        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.CONFIRMED)
        self.assertEqual(appt.items.first().status, AppointmentStatus.CONFIRMED)
        self.assertEqual(appt.items.first().therapist, self.therapist1)

    def test_13_online_and_staff_booking_workflows_respect_availability(self):
        """13. Online and staff booking workflows respect therapist availability."""
        from datetime import date, time
        from django.core.exceptions import ValidationError
        from appointments.services import get_available_therapists_for_service, book_appointment_with_items

        today = date.today()
        # Therapist 1 is OFFLINE
        self.therapist1.status = TherapistStatus.OFFLINE
        self.therapist1.save()

        # Online availability query excludes therapist1
        available = get_available_therapists_for_service(self.service1, today, time(10, 0), time(11, 0))
        self.assertNotIn(self.therapist1, available)

        # Staff booking validation rejects assignment of therapist1
        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=today,
                start_time_str='10:00',
                items_payload=[{'service_id': self.service1.id, 'therapist_id': self.therapist1.id}],
                created_by=self.staff_user
            )

    def test_14_simultaneous_treatments_respect_therapist_availability(self):
        """14. Simultaneous treatments respect therapist availability."""
        from datetime import date, time
        from django.core.exceptions import ValidationError
        from appointments.services import book_appointment_with_items, generate_available_time_slots

        today = date.today()
        # Therapist 1 is AVAILABLE, Therapist 2 is ON_BREAK
        self.therapist1.status = TherapistStatus.AVAILABLE
        self.therapist1.save()
        self.therapist2.status = TherapistStatus.ON_BREAK
        self.therapist2.save()

        services_data = [
            {'service': self.service1, 'duration': 60},
            {'service': self.service2, 'duration': 60},
        ]

        # Simultaneous booking requires 2 distinct available therapists
        slots = generate_available_time_slots(today, services_data, is_simultaneous=True)
        # With only 1 therapist available, no simultaneous slot can be offered
        self.assertEqual(len(slots), 0)

        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=today,
                start_time_str='10:00',
                items_payload=[
                    {'service_id': self.service1.id, 'therapist_id': 'ANY'},
                    {'service_id': self.service2.id, 'therapist_id': 'ANY'},
                ],
                is_simultaneous=True,
                created_by=self.staff_user
            )

        # Once therapist 2 returns to AVAILABLE, simultaneous booking succeeds
        self.therapist2.status = TherapistStatus.AVAILABLE
        self.therapist2.save()

        slots_after = generate_available_time_slots(today, services_data, is_simultaneous=True)
        self.assertTrue(len(slots_after) > 0)

        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=today,
            start_time_str='10:00',
            items_payload=[
                {'service_id': self.service1.id, 'therapist_id': 'ANY'},
                {'service_id': self.service2.id, 'therapist_id': 'ANY'},
            ],
            is_simultaneous=True,
            created_by=self.staff_user
        )
        self.assertIsNotNone(appt.id)
        therapist_ids = {it.therapist_id for it in appt.items.all()}
        self.assertEqual(len(therapist_ids), 2)


class TherapistLeaveWorkflowTests(TestCase):
    """
    Comprehensive tests for Therapist Leave Application and Admin Approval Workflow:
    1. Therapist can submit a leave application.
    2. Therapist cannot submit an application for another therapist.
    3. New application receives PENDING status.
    4. Pending leave does not affect therapist availability.
    5. Admin can approve a pending application.
    6. Approved leave changes availability appropriately.
    7. Rejected leave does not affect availability.
    8. Therapist cannot approve or reject their own application.
    9. Staff cannot approve or reject leave.
    10. Approved leave blocks new appointment assignments.
    11. Pending leave does not block appointment assignments.
    12. Existing confirmed appointments are not automatically cancelled.
    13. Conflicting appointments generate an admin warning.
    14. Early return continues to work correctly.
    15. Leave history and audit information are preserved.
    """

    def setUp(self):
        from datetime import time
        from django.utils import timezone
        from customers.models import Customer
        from appointments.models import Appointment, AppointmentItem, AppointmentStatus

        self.client = Client()

        # Admin user
        self.admin_user = User.objects.create_superuser(username='admin_wf', password='pwd')
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        # Staff user
        self.staff_user = User.objects.create_user(username='staff_wf', password='pwd')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # Therapist 1 user
        self.t1_user = User.objects.create_user(username='therapist_wf1', password='pwd')
        self.t1_user.profile.role = Role.THERAPIST
        self.t1_user.profile.save()
        self.therapist1 = Therapist.objects.get(user=self.t1_user)
        self.therapist1.phone = '+91 96666 00001'
        self.therapist1.specialization = 'Ayurvedic & Deep Tissue'
        self.therapist1.working_days = 'MON,TUE,WED,THU,FRI,SAT,SUN'
        self.therapist1.shift_start_time = time(9, 0)
        self.therapist1.shift_end_time = time(18, 0)
        self.therapist1.break_start_time = time(13, 0)
        self.therapist1.break_end_time = time(14, 0)
        self.therapist1.status = TherapistStatus.AVAILABLE
        self.therapist1.save()

        # Therapist 2 user
        self.t2_user = User.objects.create_user(username='therapist_wf2', password='pwd')
        self.t2_user.profile.role = Role.THERAPIST
        self.t2_user.profile.save()
        self.therapist2 = Therapist.objects.get(user=self.t2_user)
        self.therapist2.phone = '+91 96666 00002'
        self.therapist2.specialization = 'Swedish Massage'
        self.therapist2.working_days = 'MON,TUE,WED,THU,FRI,SAT,SUN'
        self.therapist2.shift_start_time = time(9, 0)
        self.therapist2.shift_end_time = time(18, 0)
        self.therapist2.break_start_time = time(13, 0)
        self.therapist2.break_end_time = time(14, 0)
        self.therapist2.status = TherapistStatus.AVAILABLE
        self.therapist2.save()

        # Service
        cat = Category.objects.create(name='Wellness Therapies')
        self.service = Service.objects.create(
            name='Ayurvedic Rejuvenation',
            category=cat,
            duration_minutes=60,
            original_price=Decimal('2500.00'),
            offer_price=Decimal('2200.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )
        self.therapist1.qualified_services.add(self.service)
        self.therapist2.qualified_services.add(self.service)

        # Customer
        self.customer = Customer.objects.create(
            first_name='Sunita',
            last_name='Menon',
            phone='+91 94444 11111'
        )

    def test_01_therapist_can_submit_leave_application(self):
        """1. Therapist can submit a leave application."""
        from django.utils import timezone
        today = timezone.localdate()
        start = today + timedelta(days=5)
        end = today + timedelta(days=7)

        self.client.force_login(self.t1_user)
        response = self.client.post(reverse('therapists:leave_apply'), {
            'start_date': start.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'leave_type': 'ANNUAL',
            'reason': 'Family vacation to Kerala',
            'additional_notes': 'Handover notes provided to reception'
        })
        self.assertEqual(response.status_code, 302)

        leave = TherapistLeave.objects.filter(therapist=self.therapist1, start_date=start).first()
        self.assertIsNotNone(leave)
        self.assertEqual(leave.leave_type, 'ANNUAL')
        self.assertEqual(leave.reason, 'Family vacation to Kerala')
        self.assertEqual(leave.additional_notes, 'Handover notes provided to reception')

    def test_02_therapist_cannot_submit_application_for_another_therapist(self):
        """2. Therapist cannot submit an application for another therapist (bound to auth user)."""
        from django.utils import timezone
        today = timezone.localdate()
        start = today + timedelta(days=10)
        end = today + timedelta(days=12)

        # Logged in as Therapist 1
        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:leave_apply'), {
            'start_date': start.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'leave_type': 'CASUAL',
            'reason': 'Personal time off'
        })

        # Must be assigned to therapist 1, never therapist 2
        self.assertTrue(TherapistLeave.objects.filter(therapist=self.therapist1, start_date=start).exists())
        self.assertFalse(TherapistLeave.objects.filter(therapist=self.therapist2, start_date=start).exists())

    def test_03_new_application_receives_pending_status(self):
        """3. New application receives PENDING status."""
        from django.utils import timezone
        today = timezone.localdate()
        start = today + timedelta(days=3)
        end = today + timedelta(days=4)

        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:leave_apply'), {
            'start_date': start.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'leave_type': 'SICK',
            'reason': 'Medical checkup'
        })

        leave = TherapistLeave.objects.get(therapist=self.therapist1, start_date=start)
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.PENDING)

    def test_04_pending_leave_does_not_affect_therapist_availability(self):
        """4. Pending leave does not affect therapist availability."""
        from datetime import time
        from django.utils import timezone
        from appointments.services import is_therapist_available

        today = timezone.localdate()
        leave_date = today + timedelta(days=2)

        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=leave_date,
            end_date=leave_date,
            status=TherapistLeave.LeaveStatus.PENDING,
            reason='Pending family event'
        )

        self.therapist1.sync_availability_status()
        self.assertEqual(self.therapist1.status, TherapistStatus.AVAILABLE)

        # Check availability service for the pending leave date
        avail, reason = is_therapist_available(
            self.therapist1,
            leave_date,
            time(10, 0),
            time(11, 0),
            self.service
        )
        self.assertTrue(avail, f"Pending leave should not block availability: {reason}")

    def test_05_admin_can_approve_pending_application(self):
        """5. Admin can approve a pending application."""
        from django.utils import timezone
        today = timezone.localdate()
        start = today + timedelta(days=5)
        end = today + timedelta(days=6)

        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=start,
            end_date=end,
            status=TherapistLeave.LeaveStatus.PENDING,
            reason='Annual leave request'
        )

        self.client.force_login(self.admin_user)
        response = self.client.post(reverse('therapists:leave_approve', args=[leave.pk]), {
            'admin_remarks': 'Approved by Admin Director',
            'confirm_conflicts': 'true'
        })
        self.assertEqual(response.status_code, 302)

        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.APPROVED)
        self.assertEqual(leave.approved_by, self.admin_user)
        self.assertIsNotNone(leave.approved_at)
        self.assertEqual(leave.admin_remarks, 'Approved by Admin Director')

    def test_06_approved_leave_changes_availability_appropriately(self):
        """6. Approved leave changes availability appropriately."""
        from datetime import time
        from django.utils import timezone
        from appointments.services import is_therapist_available

        today = timezone.localdate()

        # Approved leave covering today
        leave_today = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today,
            end_date=today + timedelta(days=1),
            status=TherapistLeave.LeaveStatus.APPROVED,
            reason='Sick leave today'
        )
        self.therapist1.sync_availability_status()
        self.assertEqual(self.therapist1.status, TherapistStatus.ON_LEAVE)

        # Not available on today
        avail, reason = is_therapist_available(
            self.therapist1,
            today,
            time(10, 0),
            time(11, 0),
            self.service
        )
        self.assertFalse(avail)
        self.assertIn("leave", reason.lower())

    def test_07_rejected_leave_does_not_affect_availability(self):
        """7. Rejected leave does not affect availability."""
        from datetime import time
        from django.utils import timezone
        from appointments.services import is_therapist_available

        today = timezone.localdate()
        leave_date = today + timedelta(days=4)

        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=leave_date,
            end_date=leave_date,
            status=TherapistLeave.LeaveStatus.PENDING,
            reason='Requested off'
        )

        self.client.force_login(self.admin_user)
        response = self.client.post(reverse('therapists:leave_reject', args=[leave.pk]), {
            'admin_remarks': 'Staff shortage on this day'
        })
        self.assertEqual(response.status_code, 302)

        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.REJECTED)
        self.assertEqual(leave.rejected_by, self.admin_user)
        self.assertIsNotNone(leave.rejected_at)
        self.assertEqual(leave.admin_remarks, 'Staff shortage on this day')

        # Therapist is available on this date
        avail, reason = is_therapist_available(
            self.therapist1,
            leave_date,
            time(10, 0),
            time(11, 0),
            self.service
        )
        self.assertTrue(avail, f"Rejected leave should not block therapist: {reason}")

    def test_08_therapist_cannot_approve_or_reject_their_own_application(self):
        """8. Therapist cannot approve or reject their own application."""
        from django.utils import timezone
        today = timezone.localdate()
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today + timedelta(days=2),
            end_date=today + timedelta(days=3),
            status=TherapistLeave.LeaveStatus.PENDING
        )

        self.client.force_login(self.t1_user)
        # Attempt to approve
        resp_app = self.client.post(reverse('therapists:leave_approve', args=[leave.pk]))
        self.assertEqual(resp_app.status_code, 302)
        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.PENDING)

        # Attempt to reject
        resp_rej = self.client.post(reverse('therapists:leave_reject', args=[leave.pk]))
        self.assertEqual(resp_rej.status_code, 302)
        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.PENDING)

    def test_09_staff_cannot_approve_or_reject_leave(self):
        """9. Staff cannot approve or reject leave."""
        from django.utils import timezone
        today = timezone.localdate()
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today + timedelta(days=2),
            end_date=today + timedelta(days=3),
            status=TherapistLeave.LeaveStatus.PENDING
        )

        self.client.force_login(self.staff_user)
        resp = self.client.post(reverse('therapists:leave_approve', args=[leave.pk]))
        self.assertEqual(resp.status_code, 302)
        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.PENDING)

    def test_10_approved_leave_blocks_new_appointment_assignments(self):
        """10. Approved leave blocks new appointment assignments."""
        from datetime import time
        from django.utils import timezone
        from django.core.exceptions import ValidationError
        from appointments.services import book_appointment_with_items

        today = timezone.localdate()
        leave_date = today + timedelta(days=3)

        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=leave_date,
            end_date=leave_date,
            status=TherapistLeave.LeaveStatus.APPROVED
        )

        with self.assertRaises(ValidationError):
            book_appointment_with_items(
                customer=self.customer,
                appt_date=leave_date,
                start_time_str='10:00',
                items_payload=[{'service_id': self.service.id, 'therapist_id': self.therapist1.id}],
                created_by=self.staff_user
            )

    def test_11_pending_leave_does_not_block_appointment_assignments(self):
        """11. Pending leave does not block appointment assignments."""
        from django.utils import timezone
        from appointments.services import book_appointment_with_items

        today = timezone.localdate()
        leave_date = today + timedelta(days=4)

        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=leave_date,
            end_date=leave_date,
            status=TherapistLeave.LeaveStatus.PENDING
        )

        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=leave_date,
            start_time_str='10:00',
            items_payload=[{'service_id': self.service.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user
        )
        self.assertIsNotNone(appt.id)

    def test_12_existing_confirmed_appointments_are_not_automatically_cancelled(self):
        """12. Existing confirmed appointments are not automatically cancelled when leave is approved."""
        from datetime import time
        from django.utils import timezone
        from appointments.services import book_appointment_with_items
        from appointments.models import AppointmentStatus

        today = timezone.localdate()
        appt_date = today + timedelta(days=5)

        # Pre-existing appointment
        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=appt_date,
            start_time_str='11:00',
            items_payload=[{'service_id': self.service.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user,
            status=AppointmentStatus.CONFIRMED
        )

        # Leave application created and approved
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=appt_date,
            end_date=appt_date,
            status=TherapistLeave.LeaveStatus.PENDING
        )

        self.client.force_login(self.admin_user)
        self.client.post(reverse('therapists:leave_approve', args=[leave.pk]), {
            'confirm_conflicts': 'true'
        })

        appt.refresh_from_db()
        self.assertEqual(appt.status, AppointmentStatus.CONFIRMED)
        item = appt.items.first()
        self.assertEqual(item.status, AppointmentStatus.CONFIRMED)

    def test_13_conflicting_appointments_generate_admin_warning(self):
        """13. Conflicting appointments generate an admin warning review screen before approval."""
        from datetime import time
        from django.utils import timezone
        from appointments.services import book_appointment_with_items
        from appointments.models import AppointmentStatus

        today = timezone.localdate()
        appt_date = today + timedelta(days=6)

        appt = book_appointment_with_items(
            customer=self.customer,
            appt_date=appt_date,
            start_time_str='14:00',
            items_payload=[{'service_id': self.service.id, 'therapist_id': self.therapist1.id}],
            created_by=self.staff_user,
            status=AppointmentStatus.CONFIRMED
        )

        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=appt_date,
            end_date=appt_date,
            status=TherapistLeave.LeaveStatus.PENDING
        )

        # Attempt approval without confirm_conflicts
        self.client.force_login(self.admin_user)
        response = self.client.post(reverse('therapists:leave_approve', args=[leave.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Active Appointment Conflicts Detected")
        self.assertContains(response, f"#{appt.booking_reference}")
        self.assertContains(response, "Sunita Menon")

        # Leave remains pending until explicitly confirmed
        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.PENDING)

    def test_14_early_return_continues_to_work_correctly(self):
        """14. Early return continues to work correctly."""
        from datetime import time
        from django.utils import timezone
        from appointments.services import is_therapist_available

        today = timezone.localdate()
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today,
            end_date=today + timedelta(days=3),
            status=TherapistLeave.LeaveStatus.APPROVED
        )
        self.therapist1.sync_availability_status()
        self.assertEqual(self.therapist1.status, TherapistStatus.ON_LEAVE)

        # Therapist returns early
        self.client.force_login(self.t1_user)
        resp = self.client.post(reverse('therapists:early_return'))
        self.assertEqual(resp.status_code, 302)

        self.therapist1.refresh_from_db()
        self.assertEqual(self.therapist1.status, TherapistStatus.AVAILABLE)

        leave.refresh_from_db()
        self.assertTrue(leave.is_early_return)
        self.assertEqual(leave.early_return_date, today)

        # Therapist is now available
        avail, reason = is_therapist_available(
            self.therapist1,
            today,
            time(10, 0),
            time(11, 0),
            self.service
        )
        self.assertTrue(avail, f"Therapist should be available after early return: {reason}")

    def test_15_leave_history_and_audit_information_preserved(self):
        """15. Leave history and audit information are preserved."""
        from django.utils import timezone
        today = timezone.localdate()
        start = today + timedelta(days=7)
        end = today + timedelta(days=9)

        # Apply
        self.client.force_login(self.t1_user)
        self.client.post(reverse('therapists:leave_apply'), {
            'start_date': start.strftime('%Y-%m-%d'),
            'end_date': end.strftime('%Y-%m-%d'),
            'leave_type': 'ANNUAL',
            'reason': 'Family pilgrimage'
        })
        leave = TherapistLeave.objects.get(therapist=self.therapist1, start_date=start)
        self.assertEqual(leave.applied_by, self.t1_user)
        self.assertEqual(leave.original_start_date, start)
        self.assertEqual(leave.original_end_date, end)

        # Approve
        self.client.force_login(self.admin_user)
        self.client.post(reverse('therapists:leave_approve', args=[leave.pk]), {
            'admin_remarks': 'Have a blessed trip.',
            'confirm_conflicts': 'true'
        })
        leave.refresh_from_db()
        self.assertEqual(leave.approved_by, self.admin_user)
        self.assertIsNotNone(leave.approved_at)
        self.assertEqual(leave.admin_remarks, 'Have a blessed trip.')
        self.assertEqual(leave.duration_days, 3)

        # Therapist can view history on dashboard
        self.client.force_login(self.t1_user)
        dash_resp = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, "My Leave Applications")
        self.assertContains(dash_resp, "Family pilgrimage")
        self.assertContains(dash_resp, "Have a blessed trip.")
        self.assertContains(dash_resp, "Approved")

    def test_16_therapist_can_cancel_pending_application(self):
        """16. Therapist can cancel their own pending application."""
        from django.utils import timezone
        today = timezone.localdate()
        leave = TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=today + timedelta(days=8),
            end_date=today + timedelta(days=9),
            status=TherapistLeave.LeaveStatus.PENDING,
            applied_by=self.t1_user
        )

        self.client.force_login(self.t1_user)
        resp = self.client.post(reverse('therapists:leave_cancel', args=[leave.pk]))
        self.assertEqual(resp.status_code, 302)

        leave.refresh_from_db()
        self.assertEqual(leave.status, TherapistLeave.LeaveStatus.CANCELLED)

    def test_17_overlapping_leave_validation(self):
        """17. Overlapping active leave requests for the same therapist are rejected."""
        from django.utils import timezone
        today = timezone.localdate()
        start = today + timedelta(days=10)
        end = today + timedelta(days=15)

        TherapistLeave.objects.create(
            therapist=self.therapist1,
            start_date=start,
            end_date=end,
            status=TherapistLeave.LeaveStatus.PENDING
        )

        self.client.force_login(self.t1_user)
        resp = self.client.post(reverse('therapists:leave_apply'), {
            'start_date': (today + timedelta(days=12)).strftime('%Y-%m-%d'),
            'end_date': (today + timedelta(days=18)).strftime('%Y-%m-%d'),
            'leave_type': 'CASUAL',
            'reason': 'Overlapping request'
        })
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context['form'].has_error('start_date'))
        self.assertIn("overlapping", resp.context['form'].errors['start_date'][0].lower())





