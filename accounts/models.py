from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class Role(models.TextChoices):
    ADMIN = 'ADMIN', 'Admin'
    STAFF = 'STAFF', 'Staff'
    CUSTOMER = 'CUSTOMER', 'Customer'
    THERAPIST = 'THERAPIST', 'Therapist'


class Gender(models.TextChoices):
    MALE = 'M', 'Male'
    FEMALE = 'F', 'Female'
    OTHER = 'O', 'Other'


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    phone = models.CharField(max_length=20, blank=True, null=True, unique=True)
    gender = models.CharField(max_length=5, choices=Gender.choices, blank=True, null=True)
    date_of_birth = models.DateField(blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    profile_image = models.ImageField(upload_to='profiles/', blank=True, null=True)
    is_active_status = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"

    @property
    def full_name(self):
        full = self.user.get_full_name()
        return full if full else self.user.username

    @property
    def is_admin(self):
        return self.role == Role.ADMIN or self.user.is_superuser

    @property
    def is_staff_member(self):
        return self.role == Role.STAFF

    @property
    def is_staff_or_admin(self):
        return self.is_admin or self.is_staff_member

    @property
    def is_customer(self):
        return self.role == Role.CUSTOMER

    @property
    def is_therapist(self):
        return self.role == Role.THERAPIST


@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    if created:
        # If user is superuser, set role as ADMIN
        initial_role = Role.ADMIN if (instance.is_superuser or instance.is_staff) else Role.CUSTOMER
        Profile.objects.get_or_create(user=instance, defaults={'role': initial_role})
    else:
        if hasattr(instance, 'profile'):
            if getattr(instance, '_skip_customer_sync', False):
                instance.profile._skip_customer_sync = True
            instance.profile.save()
