from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from accounts.models import Profile, Role
from dashboard.services import get_admin_dashboard_metrics, get_staff_dashboard_metrics


class DashboardViewTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Admin User
        self.admin_user = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.com',
            password='pass123'
        )
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        # Staff User
        self.staff_user = User.objects.create_user(
            username='staff_test',
            email='staff@test.com',
            password='pass123'
        )
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # Therapist User
        self.therapist_user = User.objects.create_user(
            username='therapist_test',
            email='therapist@test.com',
            password='pass123'
        )
        self.therapist_user.profile.role = Role.THERAPIST
        self.therapist_user.profile.save()

        # Customer User
        self.customer_user = User.objects.create_user(
            username='customer_test',
            email='customer@test.com',
            password='pass123'
        )
        self.customer_user.profile.role = Role.CUSTOMER
        self.customer_user.profile.save()

    def test_admin_dashboard_access(self):
        # Admin can access
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('dashboard:admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Executive Dashboard")

        # Customer cannot access admin dashboard
        self.client.force_login(self.customer_user)
        response = self.client.get(reverse('dashboard:admin_dashboard'))
        self.assertEqual(response.status_code, 302)

    def test_staff_dashboard_access(self):
        # Staff can access
        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('dashboard:staff_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reception Console")

        # Admin can also access staff dashboard
        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('dashboard:staff_dashboard'))
        self.assertEqual(response.status_code, 200)

        # Customer cannot access staff dashboard
        self.client.force_login(self.customer_user)
        response = self.client.get(reverse('dashboard:staff_dashboard'))
        self.assertEqual(response.status_code, 302)

    def test_staff_dashboard_manage_appointment_queue_button(self):
        """Each appointment row in Today's Appointment Queue must have its own Manage button linking to appointments:detail."""
        from datetime import time
        from decimal import Decimal
        from django.utils import timezone
        from customers.models import Customer
        from catalog.models import Category, Service
        from therapists.models import Therapist, TherapistStatus
        from appointments.models import Appointment, AppointmentItem, AppointmentStatus, AppointmentSource

        cat = Category.objects.create(name="Wellness & Massages")
        srv = Service.objects.create(
            name="Deep Tissue Massage",
            category=cat,
            duration_minutes=60,
            original_price=Decimal("2000.00"),
            offer_price=Decimal("1800.00"),
            is_active=True
        )

        u_therapist = User.objects.create_user(username="therapist_anita", password="pwd")
        therapist = Therapist.objects.create(
            user=u_therapist,
            phone="+91 91111 22222",
            specialization="Deep Tissue",
            experience_years=4,
            status=TherapistStatus.AVAILABLE
        )
        therapist.qualified_services.add(srv)

        # Create two appointments for different customers: Rahul Sharma and Maya Patel
        rahul = Customer.objects.create(first_name="Rahul", last_name="Sharma", phone="+91 98888 11111", email="rahul@test.com")
        appt_rahul = Appointment.objects.create(
            customer=rahul,
            appointment_date=timezone.localdate(),
            start_time=time(10, 0),
            end_time=time(11, 0),
            source=AppointmentSource.WALK_IN,
            status=AppointmentStatus.CONFIRMED,
            created_by=self.staff_user
        )
        AppointmentItem.objects.create(
            appointment=appt_rahul,
            service=srv,
            therapist=therapist,
            sequence_order=1,
            start_time=time(10, 0),
            end_time=time(11, 0),
            duration_minutes=60,
            original_price=Decimal("2000.00"),
            offer_price=Decimal("1800.00"),
            final_price=Decimal("1800.00")
        )

        maya = Customer.objects.create(first_name="Maya", last_name="Patel", phone="+91 97777 22222", email="maya@test.com")
        appt_maya = Appointment.objects.create(
            customer=maya,
            appointment_date=timezone.localdate(),
            start_time=time(14, 0),
            end_time=time(15, 0),
            source=AppointmentSource.ONLINE,
            status=AppointmentStatus.PENDING,
            created_by=self.staff_user
        )
        AppointmentItem.objects.create(
            appointment=appt_maya,
            service=srv,
            therapist=therapist,
            sequence_order=1,
            start_time=time(14, 0),
            end_time=time(15, 0),
            duration_minutes=60,
            original_price=Decimal("2000.00"),
            offer_price=Decimal("1800.00"),
            final_price=Decimal("1800.00")
        )

        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('dashboard:staff_dashboard'))
        self.assertEqual(response.status_code, 200)

        rahul_manage_url = reverse('appointments:detail', args=[appt_rahul.pk])
        maya_manage_url = reverse('appointments:detail', args=[appt_maya.pk])

        # Verify each appointment row has its own correct Manage link
        self.assertContains(response, f'href="{rahul_manage_url}"')
        self.assertContains(response, f'href="{maya_manage_url}"')

        # Clicking Manage for Rahul Sharma opens Rahul Sharma's appointment details
        resp_rahul = self.client.get(rahul_manage_url)
        self.assertEqual(resp_rahul.status_code, 200)
        self.assertContains(resp_rahul, "Rahul Sharma")
        self.assertContains(resp_rahul, "+91 98888 11111")
        self.assertContains(resp_rahul, f"#{appt_rahul.booking_reference}")
        self.assertContains(resp_rahul, "Deep Tissue Massage")
        self.assertContains(resp_rahul, therapist.full_name)
        self.assertContains(resp_rahul, "Confirmed")

        # Clicking Manage for Maya Patel opens Maya Patel's appointment details
        resp_maya = self.client.get(maya_manage_url)
        self.assertEqual(resp_maya.status_code, 200)
        self.assertContains(resp_maya, "Maya Patel")
        self.assertContains(resp_maya, "+91 97777 22222")
        self.assertContains(resp_maya, f"#{appt_maya.booking_reference}")
        self.assertContains(resp_maya, "Deep Tissue Massage")
        self.assertContains(resp_maya, therapist.full_name)

    def test_customer_portal_access(self):
        # Customer can access
        self.client.force_login(self.customer_user)
        response = self.client.get(reverse('customers:portal'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Valued Spa Guest")

        # Staff cannot access customer portal
        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('customers:portal'))
        self.assertEqual(response.status_code, 302)

    def test_therapist_dashboard_access(self):
        # Therapist can access
        self.client.force_login(self.therapist_user)
        response = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Practitioner Workspace")

        # Customer cannot access therapist workspace
        self.client.force_login(self.customer_user)
        response = self.client.get(reverse('therapists:dashboard'))
        self.assertEqual(response.status_code, 302)

    def test_metrics_computation(self):
        metrics = get_admin_dashboard_metrics()
        self.assertIn('total_customers', metrics)
        self.assertIn('total_therapists', metrics)
        self.assertIn('today_revenue', metrics)
        self.assertIn('chart_daily_labels', metrics)
        self.assertEqual(metrics['total_customers'], 1)
        self.assertEqual(metrics['total_therapists'], 1)
        self.assertEqual(metrics['total_staff'], 1)

    def test_staff_dashboard_appointment_date_column_and_therapist_availability_layout(self):
        """Staff Dashboard must display Appointment Date column and Therapist Availability below appointment queue in full width."""
        from datetime import date, time
        from django.utils import timezone
        from customers.models import Customer
        from appointments.models import Appointment, AppointmentStatus
        from therapists.models import Therapist, TherapistStatus

        today = timezone.localdate()
        cust = Customer.objects.create(first_name="Pooja", last_name="Hegde", phone="+91 91234 88888")
        appt = Appointment.objects.create(
            customer=cust,
            appointment_date=today,
            start_time=time(14, 30),
            end_time=time(15, 30),
            total_duration_minutes=60,
            status=AppointmentStatus.CONFIRMED
        )

        t_user = User.objects.create_user(username="therapist_layout_test", password="pwd")
        therapist = Therapist.objects.create(
            user=t_user,
            phone="+91 93333 44444",
            specialization="Aromatherapy",
            status=TherapistStatus.AVAILABLE
        )

        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('dashboard:staff_dashboard'))
        self.assertEqual(response.status_code, 200)

        # Check for Appointment Date column header and formatted date
        self.assertContains(response, "<th>Appointment Date</th>")
        self.assertContains(response, "<th>Time</th>")
        formatted_date = today.strftime("%d %b %Y")
        self.assertContains(response, formatted_date)
        self.assertContains(response, "14:30")

        # Check Therapist Availability is full width and has all status filter options
        self.assertContains(response, "Therapist Availability")
        self.assertContains(response, "Available (")
        self.assertContains(response, "On Break (")
        self.assertContains(response, "Offline (")
        self.assertContains(response, "On Leave (")
        self.assertContains(response, therapist.full_name)
        self.assertContains(response, therapist.therapist_code)

    def test_admin_dashboard_recent_bookings_date_and_time_columns_and_ordering(self):
        """Admin Dashboard Recent Bookings must display Appointment Date column and be ordered newest date first, then newest time."""
        from datetime import date, time, timedelta
        from django.utils import timezone
        from customers.models import Customer
        from appointments.models import Appointment, AppointmentStatus

        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        yesterday = today - timedelta(days=1)

        cust = Customer.objects.create(first_name="Rishi", last_name="Kapoor", phone="+91 99887 55555")

        Appointment.objects.all().delete()
        # Older date
        appt_old = Appointment.objects.create(
            customer=cust,
            appointment_date=yesterday,
            start_time=time(10, 0),
            end_time=time(11, 0),
            status=AppointmentStatus.CONFIRMED
        )
        # Today earlier time
        appt_today_early = Appointment.objects.create(
            customer=cust,
            appointment_date=today,
            start_time=time(11, 0),
            end_time=time(12, 0),
            status=AppointmentStatus.CONFIRMED
        )
        # Today later time
        appt_today_late = Appointment.objects.create(
            customer=cust,
            appointment_date=today,
            start_time=time(16, 0),
            end_time=time(17, 0),
            status=AppointmentStatus.CONFIRMED
        )
        # Tomorrow (newest date)
        appt_tomorrow = Appointment.objects.create(
            customer=cust,
            appointment_date=tomorrow,
            start_time=time(9, 0),
            end_time=time(10, 0),
            status=AppointmentStatus.CONFIRMED
        )

        self.client.force_login(self.admin_user)
        response = self.client.get(reverse('dashboard:admin_dashboard'))
        self.assertEqual(response.status_code, 200)

        # Check table headers
        self.assertContains(response, "<th>Appointment Date</th>")
        self.assertContains(response, "<th>Time</th>")

        # Verify ordering in recent_appointments context:
        # Expected order: tomorrow (9:00), today (16:00), today (11:00), yesterday (10:00)
        recent_appts = list(response.context['metrics']['recent_appointments'])
        self.assertEqual(recent_appts[0].id, appt_tomorrow.id)
        self.assertEqual(recent_appts[1].id, appt_today_late.id)
        self.assertEqual(recent_appts[2].id, appt_today_early.id)
        self.assertEqual(recent_appts[3].id, appt_old.id)

