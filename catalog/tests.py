from decimal import Decimal
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from accounts.models import Role
from catalog.models import Category, Service, Package


class CatalogTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(username='adm', password='pwd')
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        self.category = Category.objects.create(name='Massages')
        self.service1 = Service.objects.create(
            name='Swedish Massage',
            category=self.category,
            description='Relaxing full body',
            duration_minutes=60,
            original_price=Decimal('1500.00'),
            offer_price=Decimal('1200.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )
        self.service2 = Service.objects.create(
            name='Facial Rejuvenation',
            category=self.category,
            description='Herbal facial',
            duration_minutes=30,
            original_price=Decimal('800.00'),
            offer_price=Decimal('600.00'),
            tax_percentage=Decimal('18.00'),
            is_active=True
        )

    def test_service_calculations(self):
        self.assertEqual(self.service1.discount_amount, Decimal('300.00'))
        self.assertEqual(self.service1.discount_percent, Decimal('20.0'))
        self.assertEqual(self.service1.tax_amount, Decimal('216.00'))
        self.assertEqual(self.service1.total_price_with_tax, Decimal('1416.00'))
        self.assertTrue(self.service1.service_code.startswith('SRV-'))

    def test_package_calculations(self):
        package = Package.objects.create(
            name='Relaxation Duo',
            description='Combo of Massage and Facial',
            package_price=Decimal('1500.00'),
            validity_days=30,
            is_active=True
        )
        package.services.add(self.service1, self.service2)
        self.assertEqual(package.total_duration_minutes, 90)
        self.assertEqual(package.original_price_sum, Decimal('1800.00'))
        self.assertEqual(package.package_discount, Decimal('300.00'))

    def test_admin_service_creation(self):
        self.client.force_login(self.admin_user)
        response = self.client.post(reverse('catalog:service_create'), {
            'name': 'Deep Tissue Therapy',
            'category': self.category.id,
            'description': 'Intense pressure treatment',
            'duration_minutes': 60,
            'original_price': '2000.00',
            'offer_price': '1600.00',
            'tax_percentage': '18.00',
            'is_active': True,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Service.objects.filter(name='Deep Tissue Therapy').exists())
