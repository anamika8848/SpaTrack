from django import forms
from .models import Appointment, AppointmentStatus, AppointmentSource
from customers.models import Customer, get_valid_appointment_customers


class AppointmentCreateForm(forms.ModelForm):
    """Staff/Admin Appointment Creation Form with strictly filtered client selection."""
    customer = forms.ModelChoiceField(
        queryset=Customer.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'customerSelect'}),
        empty_label='-- Choose Existing Client --',
        required=True
    )

    class Meta:
        model = Appointment
        fields = ['customer', 'appointment_date', 'start_time', 'notes']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['customer'].queryset = get_valid_appointment_customers()


AppointmentBookingForm = AppointmentCreateForm


class AppointmentStatusForm(forms.ModelForm):
    status = forms.ChoiceField(
        choices=AppointmentStatus.choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional operational or treatment progress notes'})
    )

    class Meta:
        model = Appointment
        fields = ['status', 'notes']


class QuickCustomerForm(forms.ModelForm):
    first_name = forms.CharField(
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'})
    )
    phone = forms.CharField(
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 98765 00000'})
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'client@example.com'})
    )

    class Meta:
        model = Customer
        fields = ['first_name', 'last_name', 'phone', 'email']

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '').strip()
        from therapists.models import Therapist
        if Therapist.objects.filter(phone=phone).exists():
            raise forms.ValidationError("This phone number belongs to a practitioner and cannot be used for a client.")
        return phone
