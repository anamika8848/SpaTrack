import re
from django.db import transaction
from django.contrib.auth.models import User
from accounts.models import Profile, Role
from customers.models import Customer, CustomerStatus


def generate_customer_username(customer):
    """
    Generate unique username for a customer based on full name:
    Lowercase, stripped of spaces and special characters (e.g., 'Rahul Sharma' -> 'rahulsharma').
    Collision safe: append numeric suffix ('rahulsharma1', 'rahulsharma2', etc.).
    """
    full_name = customer.full_name if hasattr(customer, 'full_name') else f"{getattr(customer, 'first_name', '')} {getattr(customer, 'last_name', '')}"
    base = re.sub(r'[^a-zA-Z0-9]', '', (full_name or '').lower())

    if not base:
        # Fallback to customer code without dashes or 'cust'
        code = getattr(customer, 'customer_code', '') or ''
        base = re.sub(r'[^a-zA-Z0-9]', '', code.lower())

    if not base:
        base = "customer"

    # Check case-insensitive collision against existing User usernames
    if not User.objects.filter(username__iexact=base).exists():
        return base

    suffix = 1
    while True:
        candidate = f"{base}{suffix}"
        if not User.objects.filter(username__iexact=candidate).exists():
            return candidate
        suffix += 1


def create_user_for_customer(customer, raw_password=None):
    """
    Create a Django User and Profile with Role.CUSTOMER for a Customer,
    and link customer.user to this user.
    Returns (user, raw_password, created).
    """
    if customer.user:
        return customer.user, None, False

    username = generate_customer_username(customer)
    password = raw_password or f"{username}123"

    with transaction.atomic():
        user = User(
            username=username,
            first_name=customer.first_name or '',
            last_name=customer.last_name or '',
            email=customer.email or '',
            is_active=(customer.status == CustomerStatus.ACTIVE),
        )
        user.set_password(password)
        # Suppress automatic customer creation from profile post_save signal
        user._skip_customer_sync = True
        user.save()

        profile, _ = Profile.objects.get_or_create(user=user)
        profile.role = Role.CUSTOMER
        # Only assign phone if not already used on another profile
        if customer.phone and not Profile.objects.filter(phone=customer.phone).exclude(pk=profile.pk).exists():
            profile.phone = customer.phone
        profile.gender = customer.gender
        profile.date_of_birth = customer.date_of_birth
        profile.address = customer.address
        profile.is_active_status = (customer.status == CustomerStatus.ACTIVE)
        profile._skip_customer_sync = True
        profile.save()

        customer.user = user
        customer.save(update_fields=['user'])

    return user, password, True


def link_all_unlinked_customers():
    """
    Find all Customer records where user_id IS NULL and link them to newly
    created Django User accounts and Profile records.
    Returns list of dicts with details of created accounts.
    """
    unlinked = Customer.objects.filter(user__isnull=True).order_by('id')
    created_accounts = []
    for cust in unlinked:
        user, raw_password, created = create_user_for_customer(cust)
        if created:
            created_accounts.append({
                'customer_id': cust.id,
                'customer_code': cust.customer_code,
                'full_name': cust.full_name,
                'username': user.username,
                'initial_password': raw_password,
            })
    return created_accounts
