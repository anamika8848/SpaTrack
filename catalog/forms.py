from django import forms
from .models import Category, Service, Package


class CategoryForm(forms.ModelForm):
    name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Category Name'})
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Category Description'})
    )
    icon = forms.CharField(
        initial='bi-flower1',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. bi-heart-pulse, bi-flower1'})
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )

    class Meta:
        model = Category
        fields = ['name', 'description', 'icon', 'is_active']


class ServiceForm(forms.ModelForm):
    category = forms.ModelChoiceField(
        queryset=Category.objects.filter(is_active=True),
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Service Name'})
    )
    description = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Detailed treatment description'})
    )
    duration_minutes = forms.IntegerField(
        min_value=5,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 60'})
    )
    original_price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'MRP in ₹'})
    )
    offer_price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Offer Price in ₹'})
    )
    tax_percentage = forms.DecimalField(
        max_digits=5,
        decimal_places=2,
        initial=18.00,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': '18.00'})
    )
    image = forms.ImageField(
        required=False,
        widget=forms.FileInput(attrs={'class': 'form-control'})
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )

    class Meta:
        model = Service
        fields = [
            'category', 'name', 'description', 'duration_minutes',
            'original_price', 'offer_price', 'tax_percentage', 'image', 'is_active'
        ]


class PackageForm(forms.ModelForm):
    name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Package Name'})
    )
    description = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Package experience description'})
    )
    services = forms.ModelMultipleChoiceField(
        queryset=Service.objects.filter(is_active=True),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'})
    )
    package_price = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Special Package Price in ₹'})
    )
    validity_days = forms.IntegerField(
        initial=30,
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control'})
    )
    image = forms.ImageField(
        required=False,
        widget=forms.FileInput(attrs={'class': 'form-control'})
    )
    is_active = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )

    class Meta:
        model = Package
        fields = [
            'name', 'description', 'services', 'package_price',
            'validity_days', 'image', 'is_active'
        ]
