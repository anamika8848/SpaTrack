from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from accounts.models import Profile, Role
from spa_settings.models import SpaSettings


class SpaSettingsTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(username='admin_set', password='password123', is_staff=True, is_superuser=True)
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        self.staff_user = User.objects.create_user(username='staff_set', password='password123')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

    def test_singleton_spa_settings_creation(self):
        """Only one singleton SpaSettings instance should exist."""
        s1 = SpaSettings.get_settings()
        s2 = SpaSettings.get_settings()
        self.assertEqual(s1.pk, 1)
        self.assertEqual(s2.pk, 1)
        self.assertEqual(SpaSettings.objects.count(), 1)

    def test_admin_can_update_settings(self):
        """Admin can access and update the spa business configuration."""
        self.client.login(username='admin_set', password='password123')
        response = self.client.post(reverse('spa_settings:manage'), {
            'spa_name': 'SpaTrack Imperial Retreat',
            'tagline': 'Transcendence and Equilibrium',
            'phone': '+91 80 9999 8888',
            'email': 'luxury@spatrack.com',
            'address': '500 Imperial Palace Road, Bangalore',
            'gstin': '29ABCDE1234F1Z5',
            'opening_hours': '9 AM - 9 PM',
            'appointment_interval_minutes': 45,
            'default_tax_rate': '18.00',
            'invoice_prefix': 'SPA',
            'currency_symbol': '₹',
            'cancellation_notice_hours': 6,
            'allow_customer_cancellation': True,
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        settings_obj = SpaSettings.get_settings()
        self.assertEqual(settings_obj.spa_name, 'SpaTrack Imperial Retreat')
        self.assertEqual(settings_obj.invoice_prefix, 'SPA')

    def test_staff_cannot_access_settings(self):
        """Staff members should be restricted from managing global spa business settings."""
        self.client.login(username='staff_set', password='password123')
        response = self.client.get(reverse('spa_settings:manage'))
        self.assertEqual(response.status_code, 302)
