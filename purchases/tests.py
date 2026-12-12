from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from accounts.models import Profile, Role
from purchases.models import Supplier, Purchase, PurchaseCategory, PurchasePaymentStatus


class PurchaseModuleTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(username='admin_pur', password='password123', is_staff=True, is_superuser=True)
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

        self.supplier = Supplier.objects.create(
            name='Himalayan Essences Ltd',
            phone='+91 98765 00001',
            email='vendor@himalayan.com'
        )

    def test_purchase_auto_code_and_total_calculation(self):
        """Sequential purchase code (PUR-YYYY-0001) and total_amount calculation."""
        p = Purchase.objects.create(
            supplier=self.supplier,
            product_name='Pure Lavender Oil',
            category=PurchaseCategory.OILS_LOTIONS,
            quantity=Decimal('10'),
            unit_price=Decimal('500.00'),
            created_by=self.admin_user
        )
        self.assertTrue(p.purchase_code.startswith('PUR-'))
        self.assertEqual(p.total_amount, Decimal('5000.00'))

    def test_purchase_create_view(self):
        """Staff/Admin can record a purchase via the web form."""
        self.client.login(username='admin_pur', password='password123')
        response = self.client.post(reverse('purchases:create'), {
            'supplier': self.supplier.id,
            'product_name': 'Ayurvedic Massage Cream',
            'category': PurchaseCategory.SKINCARE,
            'quantity': '5',
            'unit': 'Jars',
            'unit_price': '400.00',
            'purchase_date': '2026-11-18',
            'payment_status': PurchasePaymentStatus.PAID,
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Purchase.objects.filter(product_name='Ayurvedic Massage Cream').exists())

    def test_supplier_create_view(self):
        """Registering a new supplier via form."""
        self.client.login(username='admin_pur', password='password123')
        response = self.client.post(reverse('purchases:supplier_create'), {
            'name': 'Kerala Herbal Co.',
            'contact_person': 'Ravi',
            'phone': '+91 99887 76655',
            'email': 'ravi@keralaherbal.in',
            'is_active': True,
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Supplier.objects.filter(name='Kerala Herbal Co.').exists())
