from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from accounts.models import Profile, Role
from expenses.models import Expense, ExpenseCategory, ExpensePaymentMethod


class ExpenseModuleTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_user(username='admin_exp', password='password123', is_staff=True, is_superuser=True)
        self.admin_user.profile.role = Role.ADMIN
        self.admin_user.profile.save()

    def test_expense_auto_code_generation(self):
        """Sequential code generation (EXP-YYYY-0001)."""
        exp = Expense.objects.create(
            title='Monthly Broadband Internet',
            category=ExpenseCategory.SOFTWARE,
            amount=Decimal('2500.00'),
            payment_method=ExpensePaymentMethod.UPI,
            created_by=self.admin_user
        )
        self.assertTrue(exp.expense_code.startswith('EXP-'))

    def test_expense_create_and_list_views(self):
        """Record and list an operating expense."""
        self.client.login(username='admin_exp', password='password123')
        response = self.client.post(reverse('expenses:create'), {
            'title': 'A/C Duct Cleaning & Servicing',
            'category': ExpenseCategory.MAINTENANCE,
            'amount': '3500.00',
            'expense_date': '2026-11-18',
            'payment_method': ExpensePaymentMethod.CASH,
            'vendor_or_payee': 'CoolAir Systems',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Expense.objects.filter(title='A/C Duct Cleaning & Servicing').exists())

    def test_expense_filter_view(self):
        """Filter expenses by category."""
        Expense.objects.create(title='Rent Nov', category=ExpenseCategory.RENT, amount=Decimal('50000.00'), created_by=self.admin_user)
        Expense.objects.create(title='Power Nov', category=ExpenseCategory.ELECTRICITY, amount=Decimal('8000.00'), created_by=self.admin_user)

        self.client.login(username='admin_exp', password='password123')
        response = self.client.get(reverse('expenses:list') + '?category=RENT')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Rent Nov')
        self.assertNotContains(response, 'Power Nov')
