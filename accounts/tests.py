from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from accounts.models import Profile, Role, Gender


class AccountRoleTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='testadmin',
            email='admin@test.com',
            password='password123'
        )
        self.customer_user = User.objects.create_user(
            username='testcustomer',
            email='customer@test.com',
            password='password123'
        )
        self.customer_user.profile.role = Role.CUSTOMER
        self.customer_user.profile.save()

    def test_profile_auto_created(self):
        """Test that Profile is automatically created on User creation via signal."""
        user = User.objects.create_user(username='newuser', password='password123')
        self.assertTrue(hasattr(user, 'profile'))
        self.assertEqual(user.profile.role, Role.CUSTOMER)

    def test_role_properties(self):
        """Verify role helper properties."""
        self.assertTrue(self.admin_user.profile.is_admin)
        self.assertFalse(self.admin_user.profile.is_customer)
        self.assertTrue(self.customer_user.profile.is_customer)
        self.assertFalse(self.customer_user.profile.is_admin)

    def test_login_flow(self):
        """Test authentication via login view."""
        response = self.client.post(reverse('accounts:login'), {
            'username': 'testcustomer',
            'password': 'password123'
        })
        # Should redirect to role destination
        self.assertEqual(response.status_code, 302)

    def test_customer_public_registration(self):
        """Test customer self-registration strictly assigns CUSTOMER role."""
        response = self.client.post(reverse('accounts:register'), {
            'username': 'johndoe',
            'first_name': 'John',
            'last_name': 'Doe',
            'email': 'johndoe@test.com',
            'phone': '+91 99999 11111',
            'gender': 'M',
            'date_of_birth': '1995-05-15',
            'address': '123 Palm Grove',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!',
        })
        self.assertEqual(response.status_code, 302)
        created_user = User.objects.get(username='johndoe')
        self.assertEqual(created_user.profile.role, Role.CUSTOMER)
        self.assertFalse(created_user.is_staff)
        self.assertFalse(created_user.is_superuser)

    def test_login_page_renders_back_to_home_button(self):
        """Login page must feature a prominent 'Back to Home' link pointing to landing:home."""
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)
        home_url = reverse('landing:home')
        self.assertContains(response, f'href="{home_url}"')
        self.assertContains(response, 'Back to Home')

    def test_register_page_renders_back_to_home_button(self):
        """Registration page must feature a prominent 'Back to Home' link pointing to landing:home."""
        response = self.client.get(reverse('accounts:register'))
        self.assertEqual(response.status_code, 200)
        home_url = reverse('landing:home')
        self.assertContains(response, f'href="{home_url}"')
        self.assertContains(response, 'Back to Home')
