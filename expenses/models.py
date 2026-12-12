from decimal import Decimal
from django.db import models, transaction
from django.contrib.auth.models import User
from django.utils import timezone


class ExpenseCategory(models.TextChoices):
    RENT = 'RENT', 'Premises Rent'
    ELECTRICITY = 'ELECTRICITY', 'Electricity & Utilities'
    SALARIES = 'SALARIES', 'Staff & Therapist Salaries'
    MAINTENANCE = 'MAINTENANCE', 'Facility Repairs & Maintenance'
    PRODUCTS_SUPPLIES = 'PRODUCTS_SUPPLIES', 'Operating Supplies & Consumables'
    MARKETING = 'MARKETING', 'Advertising & Marketing'
    SOFTWARE = 'SOFTWARE', 'Software & Technology Subscriptions'
    TAXES = 'TAXES', 'Government Taxes & Professional Fees'
    OTHER = 'OTHER', 'Miscellaneous Expenses'


class ExpensePaymentMethod(models.TextChoices):
    CASH = 'CASH', 'Cash'
    UPI = 'UPI', 'UPI / QR Transfer'
    CARD = 'CARD', 'Credit / Debit Card'
    NET_BANKING = 'NET_BANKING', 'Bank Transfer (NEFT/RTGS/IMPS)'
    CHEQUE = 'CHEQUE', 'Cheque'


class Expense(models.Model):
    expense_code = models.CharField(max_length=30, unique=True, editable=False)
    title = models.CharField(max_length=150, help_text="Brief description e.g. Monthly Spa Rent - June")
    category = models.CharField(max_length=30, choices=ExpenseCategory.choices, default=ExpenseCategory.OTHER)
    amount = models.DecimalField(max_digits=12, decimal_places=2, help_text="Expense amount in INR")
    expense_date = models.DateField(default=timezone.localdate)
    payment_method = models.CharField(max_length=30, choices=ExpensePaymentMethod.choices, default=ExpensePaymentMethod.NET_BANKING)
    vendor_or_payee = models.CharField(max_length=150, blank=True, null=True, help_text="Payee, landlord or company name")
    reference_number = models.CharField(max_length=50, blank=True, null=True, help_text="Transaction ID / Voucher No.")
    notes = models.TextField(blank=True, null=True)
    receipt_file = models.FileField(upload_to="expenses/receipts/", blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_expenses')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-expense_date', '-id']

    def __str__(self):
        return f"{self.expense_code} - {self.title} (₹{self.amount})"

    def save(self, *args, **kwargs):
        if not self.expense_code:
            current_year = timezone.localdate().year
            prefix = f"EXP-{current_year}-"
            with transaction.atomic():
                last_exp = (
                    Expense.objects.select_for_update()
                    .filter(expense_code__startswith=prefix)
                    .order_by('-id')
                    .first()
                )
                if last_exp:
                    try:
                        last_seq = int(last_exp.expense_code.split('-')[-1])
                        next_seq = last_seq + 1
                    except (ValueError, IndexError):
                        next_seq = 1
                else:
                    next_seq = 1
                self.expense_code = f"{prefix}{next_seq:04d}"

        super().save(*args, **kwargs)
