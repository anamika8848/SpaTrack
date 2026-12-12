import re
from decimal import Decimal
from django import forms
from django.utils import timezone
from .models import Payment, PaymentMethod


def luhn_checksum_is_valid(card_number_str):
    """Verifies card number using the standard Luhn checksum algorithm."""
    clean_digits = [int(c) for c in card_number_str if c.isdigit()]
    if len(clean_digits) < 13 or len(clean_digits) > 19:
        return False
    checksum = 0
    reverse_digits = clean_digits[::-1]
    for i, digit in enumerate(reverse_digits):
        if i % 2 == 1:
            doubled = digit * 2
            checksum += doubled - 9 if doubled > 9 else doubled
        else:
            checksum += digit
    return checksum % 10 == 0


class CardPaymentDemoForm(forms.Form):
    """
    Interactive Simulated Card Payment Form for Academic/Project Demo.
    Collects Cardholder Name, Card Number, Expiry Date (MM/YY) and CVV.
    All fields start completely empty. Sensitive card details are validated in-memory
    and NEVER stored in the database.
    """
    cardholder_name = forms.CharField(
        max_length=100,
        required=True,
        error_messages={'required': 'Cardholder name is required.'},
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Name on Card',
            'autocomplete': 'off',
            'id': 'id_cardholder_name'
        })
    )
    card_number = forms.CharField(
        max_length=23,
        required=True,
        error_messages={'required': 'Card number is required.'},
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '•••• •••• •••• ••••',
            'autocomplete': 'off',
            'id': 'id_card_number',
            'maxlength': '23'
        })
    )
    expiry_date = forms.CharField(
        max_length=7,
        required=True,
        error_messages={'required': 'Expiry date is required.'},
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'MM/YY',
            'autocomplete': 'off',
            'id': 'id_expiry_date',
            'maxlength': '5'
        })
    )
    cvv = forms.CharField(
        max_length=10,
        required=True,
        error_messages={
            'required': 'CVV is required.',
            'max_length': 'CVV must be 3 or 4 digits.'
        },
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': '•••',
            'autocomplete': 'off',
            'id': 'id_cvv',
            'maxlength': '4'
        })
    )

    def clean_cardholder_name(self):
        name = self.cleaned_data.get('cardholder_name', '').strip()
        if not name:
            raise forms.ValidationError("Cardholder name is required.")
        if len(name) < 2:
            raise forms.ValidationError("Cardholder name must be at least 2 characters.")
        if not re.match(r"^[A-Za-z\s\.\-']+$", name):
            raise forms.ValidationError("Cardholder name must accept alphabetic characters and spaces only.")
        return name

    def clean_card_number(self):
        raw_number = self.cleaned_data.get('card_number', '')
        clean_num = re.sub(r'[\s\-]', '', raw_number)
        if not clean_num:
            raise forms.ValidationError("Card number is required.")
        if not clean_num.isdigit():
            raise forms.ValidationError("Card number must accept numeric input only.")
        if len(clean_num) < 13 or len(clean_num) > 19:
            raise forms.ValidationError("Card number must be between 13 and 19 digits.")
        if not luhn_checksum_is_valid(clean_num):
            raise forms.ValidationError("Invalid card number (failed Luhn checksum validation).")
        return clean_num

    def clean_expiry_date(self):
        raw_exp = self.cleaned_data.get('expiry_date', '').strip()
        if not raw_exp:
            raise forms.ValidationError("Expiry date is required.")
        match = re.match(r"^(0[1-9]|1[0-2])\s*/\s*(\d{2}|\d{4})$", raw_exp)
        if not match:
            raise forms.ValidationError("Expiry date must follow MM/YY format (e.g. 12/28).")
        month = int(match.group(1))
        year_str = match.group(2)
        year = int(year_str) + 2000 if len(year_str) == 2 else int(year_str)

        now = timezone.now()
        current_year = now.year
        current_month = now.month

        if year < current_year or (year == current_year and month < current_month):
            raise forms.ValidationError("Card has expired. Expiry date cannot be in the past.")
        return f"{month:02d}/{year % 100:02d}"

    def clean_cvv(self):
        raw_cvv = self.cleaned_data.get('cvv', '').strip()
        if not raw_cvv:
            raise forms.ValidationError("CVV is required.")
        if not raw_cvv.isdigit():
            raise forms.ValidationError("CVV must accept numeric input only.")
        if len(raw_cvv) not in (3, 4):
            raise forms.ValidationError("CVV must be 3 or 4 digits.")
        return raw_cvv


class PaymentRecordForm(forms.ModelForm):
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Amount in ₹', 'step': '0.01'})
    )
    payment_method = forms.ChoiceField(
        choices=PaymentMethod.choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    transaction_reference = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'UPI UTR, Card Auth Code, Cheque Ref'})
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Payment notes / receipt memo'})
    )

    class Meta:
        model = Payment
        fields = ['amount', 'payment_method', 'transaction_reference', 'notes']
