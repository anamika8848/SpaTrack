from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from accounts.models import Profile, Role, Gender
from catalog.models import Service
from .models import Therapist, TherapistLeave, TherapistStatus


class TherapistForm(forms.ModelForm):
    first_name = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        max_length=50,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'})
    )
    username = forms.CharField(
        max_length=50,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Login Username'})
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'therapist@spatrack.com'})
    )
    password = forms.CharField(
        required=False,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Set password (leave empty if not changing)'})
    )
    phone = forms.CharField(
        max_length=20,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+91 98765 00000'})
    )
    gender = forms.ChoiceField(
        choices=[('', '-- Select Gender --')] + list(Gender.choices),
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    experience_years = forms.IntegerField(
        min_value=0,
        initial=2,
        widget=forms.NumberInput(attrs={'class': 'form-control'})
    )
    specialization = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Deep Tissue, Ayurvedic, Reflexology'})
    )
    bio = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Professional background and certifications'})
    )
    qualified_services = forms.ModelMultipleChoiceField(
        queryset=Service.objects.filter(is_active=True),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        required=False,
        help_text='Select all services this therapist is certified and qualified to perform.'
    )
    working_days = forms.CharField(
        initial='MON,TUE,WED,THU,FRI,SAT',
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'MON,TUE,WED,THU,FRI,SAT'})
    )
    shift_start_time = forms.TimeField(
        initial='09:00',
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'})
    )
    shift_end_time = forms.TimeField(
        initial='18:00',
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'})
    )
    break_start_time = forms.TimeField(
        initial='13:00',
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'})
    )
    break_end_time = forms.TimeField(
        initial='14:00',
        widget=forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'})
    )
    status = forms.ChoiceField(
        choices=TherapistStatus.choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = Therapist
        fields = [
            'phone', 'gender', 'experience_years', 'specialization', 'bio',
            'qualified_services', 'working_days', 'shift_start_time', 'shift_end_time',
            'break_start_time', 'break_end_time', 'status'
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and self.instance.user:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['username'].initial = self.instance.user.username
            self.fields['email'].initial = self.instance.user.email
            self.fields['username'].widget.attrs['readonly'] = True

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if not (self.instance and self.instance.pk):
            if User.objects.filter(username__iexact=username).exists():
                raise ValidationError("This username is already taken. Please choose another.")
        return username

    def save(self, commit=True):
        if not (self.instance and self.instance.pk):
            # -------------------------------------------------------
            # CREATION BRANCH
            # Setting profile.role = THERAPIST and saving it fires the
            # post_save signal (sync_therapist_on_profile_save) which
            # calls Therapist.objects.get_or_create(user=user, ...).
            # We must NOT call super().save() afterwards – that would
            # attempt a second INSERT and trigger IntegrityError 1062.
            # Instead we retrieve the signal-created instance and update
            # it with all submitted form values.
            # -------------------------------------------------------
            with transaction.atomic():
                user = User.objects.create_user(
                    username=self.cleaned_data['username'],
                    email=self.cleaned_data.get('email', ''),
                    first_name=self.cleaned_data.get('first_name', ''),
                    last_name=self.cleaned_data.get('last_name', ''),
                    password=self.cleaned_data.get('password') or 'therapist123',
                    is_staff=False,
                    is_superuser=False,
                )
                profile, _ = Profile.objects.get_or_create(user=user)
                profile.role = Role.THERAPIST
                profile.phone = self.cleaned_data.get('phone')
                profile.gender = self.cleaned_data.get('gender')
                # Saving the profile fires sync_therapist_on_profile_save
                # which runs get_or_create, so the Therapist row now exists.
                profile.save()

                # Retrieve the auto-created Therapist and populate all fields.
                therapist = Therapist.objects.get(user=user)
                therapist.phone = self.cleaned_data.get('phone') or ''
                therapist.gender = self.cleaned_data.get('gender') or ''
                therapist.experience_years = self.cleaned_data.get('experience_years', 2)
                therapist.specialization = self.cleaned_data.get('specialization', '')
                therapist.bio = self.cleaned_data.get('bio', '')
                therapist.working_days = self.cleaned_data.get('working_days', 'MON,TUE,WED,THU,FRI,SAT')
                therapist.shift_start_time = self.cleaned_data.get('shift_start_time', '09:00')
                therapist.shift_end_time = self.cleaned_data.get('shift_end_time', '18:00')
                therapist.break_start_time = self.cleaned_data.get('break_start_time', '13:00')
                therapist.break_end_time = self.cleaned_data.get('break_end_time', '14:00')
                therapist.status = self.cleaned_data.get('status', 'AVAILABLE')
                if commit:
                    therapist.save()
                    qualified = self.cleaned_data.get('qualified_services')
                    if qualified is not None:
                        therapist.qualified_services.set(qualified)
            return therapist
        else:
            therapist = super().save(commit=False)
            user = therapist.user
            user.first_name = self.cleaned_data.get('first_name', user.first_name)
            user.last_name = self.cleaned_data.get('last_name', user.last_name)
            user.email = self.cleaned_data.get('email', user.email)
            new_pass = self.cleaned_data.get('password')
            if new_pass:
                user.set_password(new_pass)
            user.save()

            if hasattr(user, 'profile'):
                user.profile.phone = self.cleaned_data.get('phone')
                user.profile.gender = self.cleaned_data.get('gender')
                user.profile.save()

            if commit:
                therapist.save()
                self.save_m2m()
            return therapist


class TherapistLeaveApplicationForm(forms.ModelForm):
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        label="Leave Start Date"
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        label="Leave End Date"
    )
    leave_type = forms.ChoiceField(
        choices=TherapistLeave.LeaveType.choices,
        widget=forms.Select(attrs={'class': 'form-select'}),
        label="Leave Type"
    )
    reason = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Please state the reason for your leave request...'}),
        label="Reason for Leave"
    )
    additional_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional notes or handover details...'}),
        label="Additional Notes (Optional)"
    )

    class Meta:
        model = TherapistLeave
        fields = ['start_date', 'end_date', 'leave_type', 'reason', 'additional_notes']

    def __init__(self, *args, therapist=None, **kwargs):
        self.therapist = therapist
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')

        if start and end:
            today = timezone.localdate()
            if start < today:
                self.add_error('start_date', "Leave start date cannot be in the past.")
            if end < start:
                self.add_error('end_date', "Leave end date cannot be earlier than start date.")

            if self.therapist and start >= today and end >= start:
                overlaps = TherapistLeave.objects.filter(
                    therapist=self.therapist,
                    status__in=[TherapistLeave.LeaveStatus.PENDING, TherapistLeave.LeaveStatus.APPROVED],
                    start_date__lte=end,
                    end_date__gte=start
                )
                if self.instance and self.instance.pk:
                    overlaps = overlaps.exclude(pk=self.instance.pk)
                if overlaps.exists():
                    overlap_item = overlaps.first()
                    status_lbl = overlap_item.get_status_display().lower()
                    self.add_error(
                        'start_date',
                        f"You already have an active/pending ({status_lbl}) leave application from "
                        f"{overlap_item.start_date.strftime('%d %b %Y')} to {overlap_item.end_date.strftime('%d %b %Y')} "
                        f"overlapping with this period."
                    )
        return cleaned_data


class TherapistLeaveForm(forms.ModelForm):
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'})
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'})
    )
    leave_type = forms.ChoiceField(
        choices=TherapistLeave.LeaveType.choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    reason = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Reason for leave record'})
    )
    additional_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional internal notes'})
    )
    admin_remarks = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Approval or administrative remarks'})
    )
    status = forms.ChoiceField(
        choices=TherapistLeave.LeaveStatus.choices,
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = TherapistLeave
        fields = ['start_date', 'end_date', 'leave_type', 'reason', 'additional_notes', 'admin_remarks', 'status']

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')
        if start and end and end < start:
            self.add_error('end_date', "End date cannot be prior to start date.")
        return cleaned_data
