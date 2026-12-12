import re
from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from accounts.models import Profile, Role, Gender


class TherapistStatus(models.TextChoices):
    AVAILABLE = 'AVAILABLE', 'Available'
    ON_BREAK = 'ON_BREAK', 'Taking a Break'
    OFFLINE = 'OFFLINE', 'Offline'
    ON_LEAVE = 'ON_LEAVE', 'On Leave'
    INACTIVE = 'INACTIVE', 'Inactive'


class Therapist(models.Model):
    therapist_code = models.CharField(max_length=20, unique=True, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='therapist_record')
    phone = models.CharField(max_length=20, blank=True, null=True)
    gender = models.CharField(max_length=5, choices=Gender.choices, blank=True, null=True)
    experience_years = models.PositiveIntegerField(default=2, help_text='Years of professional spa experience')
    specialization = models.CharField(max_length=200, help_text='e.g., Deep Tissue, Ayurvedic, Aromatherapy')
    bio = models.TextField(blank=True, null=True)
    qualified_services = models.ManyToManyField('catalog.Service', related_name='qualified_therapists', blank=True)
    working_days = models.CharField(
        max_length=100,
        default='MON,TUE,WED,THU,FRI,SAT',
        help_text='Comma-separated codes: MON,TUE,WED,THU,FRI,SAT,SUN'
    )
    shift_start_time = models.TimeField(default='09:00:00')
    shift_end_time = models.TimeField(default='18:00:00')
    break_start_time = models.TimeField(default='13:00:00')
    break_end_time = models.TimeField(default='14:00:00')
    status = models.CharField(max_length=15, choices=TherapistStatus.choices, default=TherapistStatus.AVAILABLE)
    status_updated_at = models.DateTimeField(default=timezone.now, help_text='Timestamp when availability status was last modified')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Therapist'
        verbose_name_plural = 'Therapists'
        ordering = ['therapist_code']

    def __str__(self):
        return f"{self.full_name} ({self.therapist_code})"

    @property
    def full_name(self):
        full = self.user.get_full_name()
        return full if full else self.user.username

    @property
    def status_badge_class(self):
        mapping = {
            TherapistStatus.AVAILABLE: 'badge-success-spa',
            TherapistStatus.ON_BREAK: 'badge-warning-spa',
            TherapistStatus.OFFLINE: 'badge-danger-spa',
            TherapistStatus.ON_LEAVE: 'badge-danger-spa',
        }
        return mapping.get(self.status, 'badge-spa')

    @property
    def status_color(self):
        mapping = {
            TherapistStatus.AVAILABLE: 'green',
            TherapistStatus.ON_BREAK: 'orange',
            TherapistStatus.OFFLINE: 'red',
            TherapistStatus.ON_LEAVE: 'red',
        }
        return mapping.get(self.status, 'gray')

    def is_working_on_day(self, day_code):
        """Check if therapist works on a given day code (e.g. MON, TUE)."""
        days = [d.strip().upper() for d in self.working_days.split(',')]
        return day_code.upper() in days

    def sync_availability_status(self):
        """
        Synchronizes live status with approved leaves covering today:
        - If therapist has an active approved leave today (not early returned), status becomes ON_LEAVE.
        - If therapist's status is ON_LEAVE but there is no active approved leave today, status becomes AVAILABLE.
        """
        today = timezone.localdate()
        active_leave = self.leaves.filter(
            status=TherapistLeave.LeaveStatus.APPROVED,
            start_date__lte=today,
            end_date__gte=today,
            is_early_return=False
        ).first()

        if active_leave:
            if self.status != TherapistStatus.ON_LEAVE:
                self.status = TherapistStatus.ON_LEAVE
                self.status_updated_at = timezone.now()
                self.save(update_fields=['status', 'status_updated_at'])
        elif self.status == TherapistStatus.ON_LEAVE:
            self.status = TherapistStatus.AVAILABLE
            self.status_updated_at = timezone.now()
            self.save(update_fields=['status', 'status_updated_at'])

    @classmethod
    def sync_all_statuses(cls):
        """Syncs all therapists live statuses with current leaves."""
        for t in cls.objects.all():
            t.sync_availability_status()

    def save(self, *args, **kwargs):
        if not self.therapist_code:
            max_num = 0
            existing_codes = Therapist.objects.values_list('therapist_code', flat=True)
            for code in existing_codes:
                if code:
                    digits = re.findall(r'\d+', code)
                    if digits:
                        try:
                            num = int(digits[-1])
                            if num > max_num:
                                max_num = num
                        except ValueError:
                            pass
            next_num = max_num + 1
            candidate = f"THER-{next_num:04d}"
            while Therapist.objects.filter(therapist_code=candidate).exists():
                next_num += 1
                candidate = f"THER-{next_num:04d}"
            self.therapist_code = candidate
        super().save(*args, **kwargs)


class TherapistLeave(models.Model):
    class LeaveStatus(models.TextChoices):
        APPROVED = 'APPROVED', 'Approved'
        PENDING = 'PENDING', 'Pending'
        REJECTED = 'REJECTED', 'Rejected'
        CANCELLED = 'CANCELLED', 'Cancelled'

    class LeaveType(models.TextChoices):
        CASUAL = 'CASUAL', 'Casual Leave'
        SICK = 'SICK', 'Sick / Medical Leave'
        ANNUAL = 'ANNUAL', 'Annual / Vacation'
        EMERGENCY = 'EMERGENCY', 'Emergency Leave'
        OTHER = 'OTHER', 'Other'

    therapist = models.ForeignKey(Therapist, on_delete=models.CASCADE, related_name='leaves')
    start_date = models.DateField()
    end_date = models.DateField()
    leave_type = models.CharField(max_length=20, choices=LeaveType.choices, default=LeaveType.CASUAL)
    reason = models.TextField(blank=True, null=True)
    additional_notes = models.TextField(blank=True, null=True, help_text='Optional additional applicant notes')
    admin_remarks = models.TextField(blank=True, null=True, help_text='Admin approval or rejection remarks')
    status = models.CharField(max_length=15, choices=LeaveStatus.choices, default=LeaveStatus.APPROVED)
    
    # Audit trail & early return fields
    applied_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='applied_leaves')
    created_by_admin = models.BooleanField(default=False, help_text='True if directly recorded by administrator')
    original_start_date = models.DateField(blank=True, null=True, help_text='Original leave start date')
    original_end_date = models.DateField(blank=True, null=True, help_text='Original approved leave end date')
    early_return_date = models.DateField(blank=True, null=True, help_text='Actual date therapist returned early')
    early_return_at = models.DateTimeField(blank=True, null=True, help_text='Timestamp of early return')
    is_early_return = models.BooleanField(default=False)
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_leaves')
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='rejected_leaves')
    rejected_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Therapist Leave'
        verbose_name_plural = 'Therapist Leaves'
        ordering = ['-created_at', '-start_date']

    def __str__(self):
        return f"{self.therapist.full_name}: {self.start_date} to {self.end_date} ({self.status})"

    @property
    def duration_days(self):
        if self.start_date and self.end_date:
            return (self.end_date - self.start_date).days + 1
        return 0

    @property
    def status_badge_class(self):
        mapping = {
            self.LeaveStatus.PENDING: 'bg-warning text-dark',
            self.LeaveStatus.APPROVED: 'bg-success text-white',
            self.LeaveStatus.REJECTED: 'bg-danger text-white',
            self.LeaveStatus.CANCELLED: 'bg-secondary text-white',
        }
        return mapping.get(self.status, 'bg-secondary text-white')

    def save(self, *args, **kwargs):
        if not self.original_start_date and self.start_date:
            self.original_start_date = self.start_date
        if not self.original_end_date and self.end_date:
            self.original_end_date = self.end_date
        super().save(*args, **kwargs)
        if self.therapist_id:
            self.therapist.sync_availability_status()


@receiver(post_save, sender=Profile)
def sync_therapist_on_profile_save(sender, instance, created, **kwargs):
    """When a User with Role.THERAPIST is created or saved, ensure Therapist record exists."""
    if instance.role == Role.THERAPIST and instance.user:
        Therapist.objects.get_or_create(
            user=instance.user,
            defaults={
                'phone': instance.phone or '',
                'gender': instance.gender,
                'specialization': 'General Wellness & Massage Therapies',
            }
        )
