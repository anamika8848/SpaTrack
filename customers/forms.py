from django import forms
from django.core.exceptions import ValidationError
from .models import Customer, CustomerStatus
from accounts.models import Gender


class CustomerForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=60,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        max_length=60,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'})
    )
    phone = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 98765 43210'})
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'client@example.com'})
    )
    gender = forms.ChoiceField(
        choices=[('', '-- Select Gender --')] + list(Gender.choices),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    date_of_birth = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'})
    )
    address = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Residential address'})
    )
    status = forms.ChoiceField(
        choices=CustomerStatus.choices,
        required=True,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Treatment preferences, allergies, or special notes'})
    )

    class Meta:
        model = Customer
        fields = [
            'first_name', 'last_name', 'phone', 'email', 'gender',
            'date_of_birth', 'address', 'status', 'notes'
        ]

    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        qs = Customer.objects.filter(phone=phone)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("A client with this phone number is already registered.")
        return phone

    def save(self, commit=True):
        customer = super().save(commit=commit)
        if commit and customer.user:
            from accounts.models import Profile
            user = customer.user
            updated_user_fields = []
            if user.first_name != customer.first_name:
                user.first_name = customer.first_name
                updated_user_fields.append('first_name')
            if user.last_name != customer.last_name:
                user.last_name = customer.last_name
                updated_user_fields.append('last_name')
            if user.email != (customer.email or ''):
                user.email = customer.email or ''
                updated_user_fields.append('email')
            is_active = (customer.status == CustomerStatus.ACTIVE)
            if user.is_active != is_active:
                user.is_active = is_active
                updated_user_fields.append('is_active')
            if updated_user_fields:
                user.save(update_fields=updated_user_fields)

            profile = getattr(user, 'profile', None)
            if profile:
                profile.gender = customer.gender
                profile.date_of_birth = customer.date_of_birth
                profile.address = customer.address
                profile.is_active_status = is_active
                if customer.phone and not Profile.objects.filter(phone=customer.phone).exclude(pk=profile.pk).exists():
                    profile.phone = customer.phone
                profile._skip_customer_sync = True
                profile.save()
        return customer
