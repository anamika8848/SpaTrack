from decimal import Decimal
from django.db import models, transaction
from django.contrib.auth.models import User
from django.utils import timezone


class Supplier(models.Model):
    name = models.CharField(max_length=150, unique=True)
    contact_person = models.CharField(max_length=100, blank=True, null=True)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    gstin = models.CharField(max_length=30, blank=True, null=True, verbose_name="GSTIN / Tax ID")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class PurchaseCategory(models.TextChoices):
    OILS_LOTIONS = 'OILS_LOTIONS', 'Essential Oils & Massage Lotions'
    SKINCARE = 'SKINCARE', 'Skincare & Facial Formulations'
    LINEN_APPAREL = 'LINEN_APPAREL', 'Linens, Robes & Towels'
    HYGIENE = 'HYGIENE', 'Sanitization & Disposables'
    EQUIPMENT = 'EQUIPMENT', 'Spa Equipment & Tools'
    CONSUMABLES = 'CONSUMABLES', 'Refreshments & Consumables'
    OTHER = 'OTHER', 'Other Supplies'


class PurchasePaymentStatus(models.TextChoices):
    PAID = 'PAID', 'Paid'
    PENDING = 'PENDING', 'Pending Payment'
    PARTIAL = 'PARTIAL', 'Partially Paid'


class Purchase(models.Model):
    purchase_code = models.CharField(max_length=30, unique=True, editable=False)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name='purchases')
    product_name = models.CharField(max_length=150, help_text="Name of product / material purchased")
    category = models.CharField(max_length=30, choices=PurchaseCategory.choices, default=PurchaseCategory.OILS_LOTIONS)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, help_text="Quantity purchased")
    unit = models.CharField(max_length=30, default="Bottles", help_text="e.g. Bottles, Litres, Kg, Pieces, Boxes")
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Cost per unit")
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, editable=False)
    purchase_date = models.DateField(default=timezone.localdate)
    supplier_invoice_number = models.CharField(max_length=50, blank=True, null=True, help_text="Supplier bill / invoice ref")
    payment_status = models.CharField(max_length=20, choices=PurchasePaymentStatus.choices, default=PurchasePaymentStatus.PAID)
    notes = models.TextField(blank=True, null=True)
    receipt_file = models.FileField(upload_to="purchases/receipts/", blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_purchases')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-purchase_date', '-id']

    def __str__(self):
        return f"{self.purchase_code} - {self.product_name} ({self.supplier.name})"

    def save(self, *args, **kwargs):
        # Auto-compute total amount
        if self.quantity and self.unit_price:
            self.total_amount = round(Decimal(str(self.quantity)) * Decimal(str(self.unit_price)), 2)
        else:
            self.total_amount = Decimal('0.00')

        if not self.purchase_code:
            current_year = timezone.localdate().year
            prefix = f"PUR-{current_year}-"
            with transaction.atomic():
                last_purchase = (
                    Purchase.objects.select_for_update()
                    .filter(purchase_code__startswith=prefix)
                    .order_by('-id')
                    .first()
                )
                if last_purchase:
                    try:
                        last_seq = int(last_purchase.purchase_code.split('-')[-1])
                        next_seq = last_seq + 1
                    except (ValueError, IndexError):
                        next_seq = 1
                else:
                    next_seq = 1
                self.purchase_code = f"{prefix}{next_seq:04d}"

        super().save(*args, **kwargs)
