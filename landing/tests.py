from decimal import Decimal
from urllib.parse import urlencode, quote
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from accounts.models import Profile, Role
from catalog.models import Category, Service, Package


class LandingPageViewTests(TestCase):
    def setUp(self):
        self.client = Client()

        # Create Category, Services, Package
        self.category = Category.objects.create(name='Therapeutic Massages', description='Body treatments')
        self.service1 = Service.objects.create(
            category=self.category,
            name='Swedish Relaxation Massage',
            description='Relaxing full body massage',
            duration_minutes=60,
            original_price=Decimal('2500.00'),
            offer_price=Decimal('2200.00'),
            is_active=True
        )
        self.service2 = Service.objects.create(
            category=self.category,
            name='Inactive Treatment',
            description='Archived treatment',
            duration_minutes=45,
            original_price=Decimal('1500.00'),
            offer_price=Decimal('1500.00'),
            is_active=False
        )

        self.package = Package.objects.create(
            name='Blissful Glow Ritual',
            description='Combined luxury package',
            package_price=Decimal('3500.00'),
            is_active=True
        )
        self.package.services.add(self.service1)

        # Users for role testing
        # 1. Customer
        self.customer_user = User.objects.create_user(username='customer_test', password='password123')
        self.customer_user.profile.role = Role.CUSTOMER
        self.customer_user.profile.save()

        # 2. Staff
        self.staff_user = User.objects.create_user(username='staff_test', password='password123', is_staff=True)
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

        # 3. Admin
        self.admin_user = User.objects.create_user(username='admin_test', password='password123', is_staff=True, is_superuser=True)
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        # 4. Therapist
        self.therapist_user = User.objects.create_user(username='therapist_test', password='password123')
        self.therapist_user.profile.role = Role.THERAPIST
        self.therapist_user.profile.save()

    # Scenario 1: Guest clicks Book Appointment -> Login page
    def test_scenario_1_guest_clicks_book_appointment_redirects_to_login(self):
        """Unauthenticated visitor clicking general 'Book Appointment' must redirect to login."""
        dispatch_url = reverse('landing:book_dispatch')
        response = self.client.get(dispatch_url)
        self.assertEqual(response.status_code, 302)
        expected_target = reverse('appointments:online_booking')
        expected_login = reverse('accounts:login') + f"?{urlencode({'next': expected_target})}"
        self.assertEqual(response.url, expected_login)

    # Scenario 2: Guest clicks Book Now on a service -> Login page preserving service
    def test_scenario_2_guest_clicks_book_now_service_redirects_to_login(self):
        """Unauthenticated visitor clicking 'Book Now' on a service must redirect to login preserving service id."""
        dispatch_url = reverse('landing:book_dispatch') + f"?service={self.service1.id}"
        response = self.client.get(dispatch_url)
        self.assertEqual(response.status_code, 302)
        expected_target = reverse('appointments:online_booking') + f"?service={self.service1.id}"
        expected_login = reverse('accounts:login') + f"?{urlencode({'next': expected_target})}"
        self.assertEqual(response.url, expected_login)

    # Scenario 3: Guest clicks Book Package -> Login page preserving package
    def test_scenario_3_guest_clicks_book_package_redirects_to_login(self):
        """Unauthenticated visitor clicking 'Book Package' must redirect to login preserving package id."""
        dispatch_url = reverse('landing:book_dispatch') + f"?package={self.package.id}"
        response = self.client.get(dispatch_url)
        self.assertEqual(response.status_code, 302)
        expected_target = reverse('appointments:online_booking') + f"?package={self.package.id}"
        expected_login = reverse('accounts:login') + f"?{urlencode({'next': expected_target})}"
        self.assertEqual(response.url, expected_login)

    # Scenario 4: Customer logs in -> Customer booking page with service preselected
    def test_scenario_4_customer_logs_in_reaches_customer_booking(self):
        """Customer logging in with next parameter must land on customer online booking with preserved service."""
        target_booking = reverse('appointments:online_booking') + f"?service={self.service1.id}"
        response = self.client.post(reverse('accounts:login'), {
            'username': 'customer_test',
            'password': 'password123',
            'next': target_booking
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, target_booking)

    # Customer registration flow preserves service
    def test_customer_registration_redirects_to_online_booking(self):
        """New customer registration must log in and redirect directly to customer online booking."""
        target_booking = reverse('appointments:online_booking') + f"?service={self.service1.id}"
        response = self.client.post(reverse('accounts:register'), {
            'first_name': 'Meera',
            'last_name': 'Nair',
            'username': 'meera_new',
            'email': 'meera@example.com',
            'phone': '+91 98888 77777',
            'gender': 'F',
            'date_of_birth': '1995-05-15',
            'address': '108 Wellness Ave',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!',
            'next': target_booking
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, target_booking)

    # Scenario 5: Staff logs in and clicks Book Now -> Staff booking page
    def test_scenario_5_staff_clicks_book_now_routes_to_staff_booking(self):
        """Logged-in staff clicking Book Now must route to receptionist appointment creation (/appointments/create/)."""
        self.client.login(username='staff_test', password='password123')
        dispatch_url = reverse('landing:book_dispatch') + f"?service={self.service1.id}"
        response = self.client.get(dispatch_url)
        self.assertEqual(response.status_code, 302)
        expected_target = reverse('appointments:create') + f"?service={self.service1.id}"
        self.assertEqual(response.url, expected_target)

    # Staff logging in with customer booking next_url is automatically routed to staff booking
    def test_staff_login_with_booking_next_routes_to_staff_booking(self):
        """Staff logging in when next was set to customer booking is translated to staff booking console."""
        target_booking = reverse('appointments:online_booking') + f"?package={self.package.id}"
        response = self.client.post(reverse('accounts:login'), {
            'username': 'staff_test',
            'password': 'password123',
            'next': target_booking
        })
        self.assertEqual(response.status_code, 302)
        expected_target = reverse('appointments:create') + f"?package={self.package.id}"
        self.assertEqual(response.url, expected_target)

    # Scenario 6: Admin logs in and clicks Book Now -> Admin/receptionist booking page
    def test_scenario_6_admin_clicks_book_now_routes_to_admin_staff_booking(self):
        """Logged-in admin clicking Book Now must route to receptionist appointment creation (/appointments/create/)."""
        self.client.login(username='admin_test', password='password123')
        dispatch_url = reverse('landing:book_dispatch') + f"?service={self.service1.id}"
        response = self.client.get(dispatch_url)
        self.assertEqual(response.status_code, 302)
        expected_target = reverse('appointments:create') + f"?service={self.service1.id}"
        self.assertEqual(response.url, expected_target)

    # Scenario 7: Therapist clicks Book Now -> Therapist dashboard
    def test_scenario_7_therapist_clicks_book_now_blocked_and_redirects_to_dashboard(self):
        """Logged-in therapist clicking Book Now cannot book client appointments; routed to therapist dashboard."""
        self.client.login(username='therapist_test', password='password123')
        dispatch_url = reverse('landing:book_dispatch') + f"?service={self.service1.id}"
        response = self.client.get(dispatch_url, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Practitioner accounts cannot book client appointments directly')

    # Logged-in Customer direct dispatcher tests
    def test_customer_clicks_book_appointment_general_routes_to_online_booking(self):
        """Logged-in customer clicking general 'Book Appointment' must route directly to customer online booking."""
        self.client.login(username='customer_test', password='password123')
        response = self.client.get(reverse('landing:book_dispatch'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('appointments:online_booking'))

    def test_customer_clicks_book_now_service_routes_to_online_booking_with_param(self):
        """Logged-in customer clicking 'Book Now' on a service must route to online booking preserving service."""
        self.client.login(username='customer_test', password='password123')
        response = self.client.get(reverse('landing:book_dispatch') + f"?service={self.service1.id}")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('appointments:online_booking') + f"?service={self.service1.id}")

    def test_customer_clicks_book_package_routes_to_online_booking_with_param(self):
        """Logged-in customer clicking 'Book Package' must route to online booking preserving package."""
        self.client.login(username='customer_test', password='password123')
        response = self.client.get(reverse('landing:book_dispatch') + f"?package={self.package.id}")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('appointments:online_booking') + f"?package={self.package.id}")

    def test_customer_login_with_staff_booking_url_safely_translated(self):
        """If a customer logs in with next pointing to staff appointment creation, translate to customer online booking."""
        response = self.client.post(reverse('accounts:login'), {
            'username': 'customer_test',
            'password': 'password123',
            'next': reverse('appointments:create') + f"?service={self.service1.id}"
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('appointments:online_booking') + f"?service={self.service1.id}")

    def test_therapist_login_with_booking_next_routes_to_dashboard(self):
        """If a therapist logs in with next pointing to online booking, translate to therapist dashboard."""
        response = self.client.post(reverse('accounts:login'), {
            'username': 'therapist_test',
            'password': 'password123',
            'next': reverse('appointments:online_booking') + f"?service={self.service1.id}"
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Practitioner accounts cannot book client appointments directly')

    def test_open_redirect_prevention(self):
        """Malicious external next URLs must be rejected and fall back safely to dashboard/portal."""
        response = self.client.post(reverse('accounts:login'), {
            'username': 'customer_test',
            'password': 'password123',
            'next': 'https://malicious-external-site.com/steal-data'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('customers:portal'))

    def test_all_landing_page_booking_buttons_route_to_dispatcher(self):
        """Verify all booking CTAs on the landing page link to landing:book_dispatch."""
        response = self.client.get(reverse('landing:home'))
        self.assertEqual(response.status_code, 200)
        dispatch_url = reverse('landing:book_dispatch')
        # Check navbar button
        self.assertContains(response, f'href="{dispatch_url}"')
        # Check hero button
        self.assertContains(response, f'href="{dispatch_url}"')
        # Check service card button
        self.assertContains(response, f'href="{dispatch_url}?service={self.service1.id}"')
        # Check package card button
        self.assertContains(response, f'href="{dispatch_url}?package={self.package.id}"')

    def test_landing_page_accessible_without_auth(self):
        """Landing page should open without authentication with status code 200."""
        response = self.client.get(reverse('landing:home'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'landing/index.html')
        self.assertContains(response, 'Relax, Rejuvenate &amp; Rediscover Yourself')

    def test_dynamic_services_and_packages_display(self):
        """Active services and packages should render dynamically; inactive ones should not."""
        response = self.client.get(reverse('landing:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Swedish Relaxation Massage')
        self.assertContains(response, 'Blissful Glow Ritual')
        self.assertNotContains(response, 'Inactive Treatment')

    def test_contact_form_submission(self):
        """Contact form submission should redirect back with a success message."""
        response = self.client.post(reverse('landing:home'), {
            'contact_form': '1',
            'name': 'Pooja Hegde',
            'email': 'pooja@example.com',
            'phone': '9876543210',
            'message': 'Inquiring about weekend bridal appointments.'
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Thank you, Pooja Hegde! Your wellness inquiry has been received.')

    def test_landing_navbar_unauthenticated_displays_login_and_register_no_logout(self):
        """Unauthenticated visitor navbar must display Login and Register buttons, and no Logout button."""
        response = self.client.get(reverse('landing:home'))
        self.assertEqual(response.status_code, 200)

        login_url = reverse('accounts:login')
        register_url = reverse('accounts:register')
        logout_url = reverse('accounts:logout')

        # Verify Login and Register links are present
        self.assertContains(response, f'href="{login_url}"')
        self.assertContains(response, 'Login')
        self.assertContains(response, f'href="{register_url}"')
        self.assertContains(response, 'Register')

        # Verify Logout is NOT present on the landing page
        self.assertNotContains(response, f'href="{logout_url}"')
        self.assertNotContains(response, 'Log Out')

    def test_landing_navbar_authenticated_removes_logout(self):
        """Authenticated user on landing page sees Dashboard and no Logout button."""
        self.client.login(username='customer_test', password='password123')
        response = self.client.get(reverse('landing:home'))
        self.assertEqual(response.status_code, 200)

        dashboard_url = reverse('accounts:role_redirect')
        logout_url = reverse('accounts:logout')

        # Dashboard redirect button must be present
        self.assertContains(response, f'href="{dashboard_url}"')
        self.assertContains(response, 'Dashboard')

        # Logout button must NOT be present
        self.assertNotContains(response, f'href="{logout_url}"')
        self.assertNotContains(response, 'Log Out')
