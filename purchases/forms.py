from django import forms
from .models import Supplier, Purchase


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ['name', 'contact_person', 'phone', 'email', 'address', 'gstin', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Supplier or Vendor Name'}),
            'contact_person': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Point of contact'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 98765 43210'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'supplier@vendor.com'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Vendor physical address'}),
            'gstin': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Supplier GSTIN'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class PurchaseForm(forms.ModelForm):
    class Meta:
        model = Purchase
        fields = [
            'supplier', 'product_name', 'category', 'quantity', 'unit',
            'unit_price', 'purchase_date', 'supplier_invoice_number',
            'payment_status', 'notes', 'receipt_file'
        ]
        widgets = {
            'supplier': forms.Select(attrs={'class': 'form-select'}),
            'product_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Lavender Essential Oil (100ml)'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'quantity': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'id': 'purchaseQuantity'}),
            'unit': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Bottles, Litres, Kg, Sets'}),
            'unit_price': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'id': 'purchaseUnitPrice'}),
            'purchase_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'supplier_invoice_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Supplier Invoice / Bill No.'}),
            'payment_status': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional internal notes'}),
            'receipt_file': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }
