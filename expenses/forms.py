from django import forms
from .models import Expense


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = [
            'title', 'category', 'amount', 'expense_date',
            'payment_method', 'vendor_or_payee', 'reference_number',
            'notes', 'receipt_file'
        ]
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Electricity Bill - April 2026'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': '0.00'}),
            'expense_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'payment_method': forms.Select(attrs={'class': 'form-select'}),
            'vendor_or_payee': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. BESCOM / Landlord'}),
            'reference_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Voucher / Transaction Reference'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Additional context'}),
            'receipt_file': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }
