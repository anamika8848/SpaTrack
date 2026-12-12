from django import forms
from .models import SpaSettings


class SpaSettingsForm(forms.ModelForm):
    class Meta:
        model = SpaSettings
        fields = [
            'spa_name', 'tagline', 'logo', 'phone', 'email', 'address',
            'gstin', 'opening_hours', 'appointment_interval_minutes',
            'default_tax_rate', 'invoice_prefix', 'currency_symbol',
            'cancellation_notice_hours', 'allow_customer_cancellation'
        ]
        widgets = {
            'spa_name': forms.TextInput(attrs={'class': 'form-control'}),
            'tagline': forms.TextInput(attrs={'class': 'form-control'}),
            'logo': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'gstin': forms.TextInput(attrs={'class': 'form-control'}),
            'opening_hours': forms.TextInput(attrs={'class': 'form-control'}),
            'appointment_interval_minutes': forms.NumberInput(attrs={'class': 'form-control'}),
            'default_tax_rate': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'invoice_prefix': forms.TextInput(attrs={'class': 'form-control'}),
            'currency_symbol': forms.TextInput(attrs={'class': 'form-control'}),
            'cancellation_notice_hours': forms.NumberInput(attrs={'class': 'form-control'}),
            'allow_customer_cancellation': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
