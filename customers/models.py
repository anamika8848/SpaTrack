from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from accounts.models import Profile, Role, Gender


class CustomerStatus(models.TextChoices):
    ACTIVE = 'ACTIVE', 'Active'
    INACTIVE = 'INACTIVE', 'Inactive'


class CustomerQuerySet(models.QuerySet):
    def valid_for_appointments(self):
        """
        Returns only valid customer records for appointment booking:
        - Includes customers with linked portal accounts with Role.CUSTOMER (non-staff, non-admin, non-therapist)
        - Includes walk-in customers created by staff/admin who have no portal user accounts (user__isnull=True)
        - Excludes therapist accounts (by role THERAPIST, OneToOne therapist_record, or therapist phone)
        - Excludes staff accounts (is_staff=True or role STAFF)
        - Excludes admin accounts (is_superuser=True or role ADMIN)
        """
        from accounts.models import Role
        from therapists.models import Therapist
        from django.contrib.auth.models import User
        from django.db.models import Q

        therapist_user_ids = Therapist.objects.values_list('user_id', flat=True)
        therapist_phones = Therapist.objects.exclude(phone__isnull=True).exclude(phone='').values_list('phone', flat=True)
        staff_admin_user_ids = User.objects.filter(
            Q(is_staff=True) | Q(is_superuser=True) | Q(profile__role__in=[Role.STAFF, Role.ADMIN])
        ).values_list('id', flat=True)

        return self.filter(
            status=CustomerStatus.ACTIVE
        ).filter(
            Q(user__isnull=True) | (
                Q(user__profile__role=Role.CUSTOMER) &
                Q(user__is_staff=False) &
                Q(user__is_superuser=False) &
                Q(user__therapist_record__isnull=True)
            )
        ).exclude(
            user__profile__role__in=[Role.THERAPIST, Role.STAFF, Role.ADMIN]
        ).exclude(
            user__therapist_record__isnull=False
        ).exclude(
            user__is_staff=True
        ).exclude(
            user__is_superuser=True
        ).exclude(
            user_id__in=therapist_user_ids
        ).exclude(
            user_id__in=staff_admin_user_ids
        ).exclude(
            phone__in=therapist_phones
        ).distinct().order_by('first_name', 'last_name')


def get_valid_appointment_customers():
    """Helper returning the active, valid client queryset for appointment booking."""
    return Customer.objects.valid_for_appointments()


class Customer(models.Model):
    customer_code = models.CharField(max_length=20, unique=True, editable=False)
    user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='customer_record')
    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60, blank=True, default='')
    phone = models.CharField(max_length=20, unique=True, db_index=True)
    email = models.EmailField(blank=True, null=True)
    gender = models.CharField(max_length=5, choices=Gender.choices, blank=True, null=True)
    date_of_birth = models.DateField(blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=10, choices=CustomerStatus.choices, default=CustomerStatus.ACTIVE)
    notes = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = CustomerQuerySet.as_manager()

    class Meta:
        verbose_name = 'Customer'
        verbose_name_plural = 'Customers'
        ordering = ['first_name', 'last_name', 'customer_code']

    def __str__(self):
        return f"{self.full_name} ({self.customer_code})"

    @property
    def full_name(self):
        if self.last_name:
            return f"{self.first_name} {self.last_name}".strip()
        return self.first_name

    def ensure_user_account(self, raw_password=None):
        """Ensure this customer has a linked Django User account."""
        if self.user:
            return self.user, None, False
        from .services import create_user_for_customer
        return create_user_for_customer(self, raw_password=raw_password)

    def save(self, *args, **kwargs):
        if not self.customer_code:
            # Generate sequential customer code: CUST-0001, CUST-0002...
            last_cust = Customer.objects.order_by('-id').first()
            next_id = (last_cust.id + 1) if last_cust else 1
            self.customer_code = f"CUST-{next_id:04d}"
        super().save(*args, **kwargs)


@receiver(post_save, sender=Profile)
def sync_customer_on_profile_save(sender, instance, created, **kwargs):
    """If a User with Role.CUSTOMER is created, automatically create/link their Customer record."""
    if getattr(instance, '_skip_customer_sync', False) or (instance.user and getattr(instance.user, '_skip_customer_sync', False)):
        return
    if instance.role == Role.CUSTOMER and instance.user:
        user = instance.user
        cust = getattr(user, 'customer_record', None)
        if not cust:
            cust = Customer.objects.filter(user=user).first()
        if not cust and instance.phone:
            # Check if there is an unlinked customer with this phone
            cust = Customer.objects.filter(user__isnull=True, phone=instance.phone).first()
            if cust:
                cust.user = user
                cust.save(update_fields=['user'])

        if not cust:
            phone = instance.phone or f"+91-{user.id:08d}"
            if Customer.objects.filter(phone=phone).exists():
                phone = f"+91-{user.id:08d}"
                suffix = 0
                while Customer.objects.filter(phone=phone).exists():
                    suffix += 1
                    phone = f"+91-{user.id:06d}{suffix:02d}"

            cust, created_cust = Customer.objects.get_or_create(
                user=user,
                defaults={
                    'first_name': user.first_name or user.username,
                    'last_name': user.last_name or '',
                    'phone': phone,
                    'email': user.email or None,
                    'gender': instance.gender,
                    'date_of_birth': instance.date_of_birth,
                    'address': instance.address,
                    'status': CustomerStatus.ACTIVE if instance.is_active_status else CustomerStatus.INACTIVE,
                }
            )
        else:
            created_cust = False

        if not created_cust:
            cust.first_name = user.first_name or cust.first_name
            cust.last_name = user.last_name or cust.last_name
            if instance.phone and not Customer.objects.filter(phone=instance.phone).exclude(pk=cust.pk).exists():
                cust.phone = instance.phone
            cust.email = user.email or cust.email
            cust.gender = instance.gender or cust.gender
            cust.date_of_birth = instance.date_of_birth or cust.date_of_birth
            cust.address = instance.address or cust.address
            cust.status = CustomerStatus.ACTIVE if instance.is_active_status else CustomerStatus.INACTIVE
            cust.save()
