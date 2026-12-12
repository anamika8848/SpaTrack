from datetime import timedelta
from decimal import Decimal
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone

from purchases.models import Supplier, Purchase, PurchaseCategory, PurchasePaymentStatus
from expenses.models import Expense, ExpenseCategory, ExpensePaymentMethod
from spa_settings.models import SpaSettings


class Command(BaseCommand):
    help = 'Seeds initial demo suppliers, purchases, operating expenses, and spa settings.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding Phase 6: Purchases, Expenses, Reports & Spa Settings...")

        admin_user = User.objects.filter(is_superuser=True).first() or User.objects.first()
        today = timezone.localdate()

        # 1. Global Spa Settings
        settings_obj = SpaSettings.get_settings()
        settings_obj.spa_name = "SpaTrack Luxury Wellness & Spa"
        settings_obj.phone = "+91 80 2345 6789"
        settings_obj.email = "concierge@spatrack.com"
        settings_obj.address = "108 Lotus Pavilion, Wellness Boulevard, Bangalore, Karnataka - 560001"
        settings_obj.gstin = "29AABCU9603R1ZM"
        settings_obj.opening_hours = "Monday – Saturday: 9:00 AM – 6:00 PM (Sunday by VIP appointment)"
        settings_obj.save()
        self.stdout.write(self.style.SUCCESS("✓ Global Spa Settings initialized."))

        # 2. Suppliers
        s1, _ = Supplier.objects.get_or_create(
            name="Himalayan Botanicals & Oils Ltd.",
            defaults={
                'contact_person': 'Rajeshwar Sen',
                'phone': '+91 98450 11223',
                'email': 'orders@himalayanbotanicals.com',
                'address': '42 Pine Valley, Dehradun, Uttarakhand',
                'gstin': '05AABCH1234D1ZP',
                'is_active': True,
            }
        )
        s2, _ = Supplier.objects.get_or_create(
            name="AyurVeda Organics & Formulations",
            defaults={
                'contact_person': 'Dr. Malini Sharma',
                'phone': '+91 98450 22334',
                'email': 'concierge@ayurvedaorganics.in',
                'address': '12 Spice Garden Road, Kochi, Kerala',
                'gstin': '32AABCA5678E1ZQ',
                'is_active': True,
            }
        )
        s3, _ = Supplier.objects.get_or_create(
            name="Serenity Spa Linens & Disposables",
            defaults={
                'contact_person': 'Karan Malhotra',
                'phone': '+91 98450 33445',
                'email': 'sales@serenitylinens.com',
                'address': '88 Textile Park, Coimbatore, Tamil Nadu',
                'gstin': '33AABCS9012F1ZR',
                'is_active': True,
            }
        )
        self.stdout.write(self.style.SUCCESS("✓ Demo Suppliers created."))

        # 3. Purchases
        purchases_data = [
            {
                'supplier': s1,
                'product_name': 'Cold-Pressed Lavender & Eucalyptus Massage Oils (1000ml)',
                'category': PurchaseCategory.OILS_LOTIONS,
                'quantity': Decimal('15'),
                'unit': 'Bottles',
                'unit_price': Decimal('850.00'),
                'purchase_date': today - timedelta(days=12),
                'supplier_invoice_number': 'HB-2026-089',
                'payment_status': PurchasePaymentStatus.PAID,
            },
            {
                'supplier': s2,
                'product_name': 'Organic Kumkumadi & Sandalwood Radiance Facial Creams',
                'category': PurchaseCategory.SKINCARE,
                'quantity': Decimal('20'),
                'unit': 'Jars',
                'unit_price': Decimal('650.00'),
                'purchase_date': today - timedelta(days=8),
                'supplier_invoice_number': 'AV-5421',
                'payment_status': PurchasePaymentStatus.PAID,
            },
            {
                'supplier': s3,
                'product_name': 'Egyptian Cotton Bath Robes & Linen Treatment Sheets',
                'category': PurchaseCategory.LINEN_APPAREL,
                'quantity': Decimal('25'),
                'unit': 'Sets',
                'unit_price': Decimal('750.00'),
                'purchase_date': today - timedelta(days=4),
                'supplier_invoice_number': 'SL-9932',
                'payment_status': PurchasePaymentStatus.PAID,
            },
            {
                'supplier': s1,
                'product_name': 'Herbal Diffuser Aromatic Essential Oil Blends',
                'category': PurchaseCategory.OILS_LOTIONS,
                'quantity': Decimal('30'),
                'unit': 'Bottles',
                'unit_price': Decimal('400.00'),
                'purchase_date': today - timedelta(days=1),
                'supplier_invoice_number': 'HB-2026-104',
                'payment_status': PurchasePaymentStatus.PAID,
            },
        ]

        for pdata in purchases_data:
            Purchase.objects.get_or_create(
                supplier=pdata['supplier'],
                product_name=pdata['product_name'],
                purchase_date=pdata['purchase_date'],
                defaults={**pdata, 'created_by': admin_user}
            )
        self.stdout.write(self.style.SUCCESS("✓ Demo Purchases created."))

        # 4. Operating Expenses
        expenses_data = [
            {
                'title': 'Spa Sanctuary Commercial Lease Rent',
                'category': ExpenseCategory.RENT,
                'amount': Decimal('65000.00'),
                'expense_date': today.replace(day=1),
                'payment_method': ExpensePaymentMethod.NET_BANKING,
                'vendor_or_payee': 'Lotus Properties Pvt Ltd',
                'reference_number': 'NEFT-RENT-001',
            },
            {
                'title': 'Monthly Electricity & Central HVAC Utility Bill',
                'category': ExpenseCategory.ELECTRICITY,
                'amount': Decimal('8450.00'),
                'expense_date': today - timedelta(days=10),
                'payment_method': ExpensePaymentMethod.UPI,
                'vendor_or_payee': 'BESCOM Karnataka',
                'reference_number': 'UPI-UTIL-9021',
            },
            {
                'title': 'Weekly Deep Sanitization & Air Filter Servicing',
                'category': ExpenseCategory.MAINTENANCE,
                'amount': Decimal('4200.00'),
                'expense_date': today - timedelta(days=6),
                'payment_method': ExpensePaymentMethod.CARD,
                'vendor_or_payee': 'CleanAir Technologies',
                'reference_number': 'CARD-9844',
            },
            {
                'title': 'Digital Wellness Advertising & Local SEO Campaign',
                'category': ExpenseCategory.MARKETING,
                'amount': Decimal('7500.00'),
                'expense_date': today - timedelta(days=3),
                'payment_method': ExpensePaymentMethod.NET_BANKING,
                'vendor_or_payee': 'Google Ads India',
                'reference_number': 'INV-GGL-8812',
            },
            {
                'title': 'Organic Green Tea, Detox Infusions & Welcome Refreshments',
                'category': ExpenseCategory.PRODUCTS_SUPPLIES,
                'amount': Decimal('3100.00'),
                'expense_date': today - timedelta(days=2),
                'payment_method': ExpensePaymentMethod.CASH,
                'vendor_or_payee': 'Nature Basket Foods',
                'reference_number': 'CASH-REC-104',
            },
        ]

        for edata in expenses_data:
            Expense.objects.get_or_create(
                title=edata['title'],
                expense_date=edata['expense_date'],
                defaults={**edata, 'created_by': admin_user}
            )
        self.stdout.write(self.style.SUCCESS("✓ Demo Expenses created."))
        self.stdout.write(self.style.SUCCESS("Phase 6 seed completed successfully!"))
