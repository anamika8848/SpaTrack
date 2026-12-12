from datetime import datetime
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.db.models.functions import Lower
from django.core.paginator import Paginator
from django.utils import timezone
from django.views.decorators.http import require_POST
from accounts.decorators import customer_required, staff_or_admin_required
from .models import Customer, CustomerStatus
from .forms import CustomerForm


@staff_or_admin_required
def customer_list_view(request):
    """Searchable, filterable client registry for staff and admin with A-Z alphabetical ordering and pagination."""
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    gender_filter = request.GET.get('gender', '').strip()

    customers_qs = Customer.objects.all()

    if query:
        customers_qs = customers_qs.filter(
            Q(first_name__icontains=query) |
            Q(last_name__icontains=query) |
            Q(phone__icontains=query) |
            Q(email__icontains=query) |
            Q(customer_code__icontains=query)
        )

    if status_filter:
        customers_qs = customers_qs.filter(status=status_filter)

    if gender_filter:
        customers_qs = customers_qs.filter(gender=gender_filter)

    # Ascending alphabetical order A-Z by customer full name (first_name, last_name) case-insensitively
    customers_qs = customers_qs.order_by(Lower('first_name'), Lower('last_name'), 'customer_code')

    total_count = customers_qs.count()

    paginator = Paginator(customers_qs, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'customers': page_obj,
        'page_obj': page_obj,
        'query': query,
        'status_filter': status_filter,
        'gender_filter': gender_filter,
        'total_count': total_count,
    }
    return render(request, 'customers/customer_list.html', context)


@staff_or_admin_required
def customer_create_view(request):
    """Add a new walk-in or phone-booking customer."""
    if request.method == 'POST':
        form = CustomerForm(request.POST)
        if form.is_valid():
            customer = form.save()
            messages.success(request, f"Client {customer.full_name} ({customer.customer_code}) registered successfully!")
            return redirect('customers:detail', pk=customer.pk)
    else:
        form = CustomerForm()

    return render(request, 'customers/customer_form.html', {'form': form, 'title': 'Add New Client'})


@staff_or_admin_required
def customer_edit_view(request, pk):
    """Edit client details."""
    customer = get_object_or_404(Customer, pk=pk)
    if request.method == 'POST':
        form = CustomerForm(request.POST, instance=customer)
        if form.is_valid():
            customer = form.save()
            messages.success(request, f"Client details for {customer.full_name} updated successfully.")
            return redirect('customers:detail', pk=customer.pk)
    else:
        form = CustomerForm(instance=customer)

    return render(request, 'customers/customer_form.html', {
        'form': form,
        'customer': customer,
        'title': f'Edit Client: {customer.full_name}'
    })


@staff_or_admin_required
def customer_detail_view(request, pk):
    """View client profile, treatment history, and invoices."""
    customer = get_object_or_404(Customer, pk=pk)
    
    # Appointments and Invoices
    appointments = []
    invoices = []
    try:
        from appointments.models import Appointment
        appointments = Appointment.objects.filter(customer=customer).order_by('-appointment_date', '-start_time')
    except Exception:
        pass

    try:
        from billing.models import Invoice
        invoices = Invoice.objects.filter(customer=customer).order_by('-invoice_date', '-created_at', '-id')
    except Exception:
        pass

    context = {
        'customer': customer,
        'appointments': appointments,
        'invoices': invoices,
    }
    return render(request, 'customers/customer_detail.html', context)


@staff_or_admin_required
def customer_toggle_status_view(request, pk):
    """Activate or deactivate a client profile."""
    customer = get_object_or_404(Customer, pk=pk)
    is_active = not (customer.status == CustomerStatus.ACTIVE)
    customer.status = CustomerStatus.ACTIVE if is_active else CustomerStatus.INACTIVE
    customer.save(update_fields=['status'])

    # Sync active status with linked User and Profile
    if customer.user:
        profile = getattr(customer.user, 'profile', None)
        if profile and profile.is_active_status != is_active:
            profile.is_active_status = is_active
            profile._skip_customer_sync = True
            profile.save(update_fields=['is_active_status'])
        if customer.user.is_active != is_active:
            customer.user.is_active = is_active
            customer.user._skip_customer_sync = True
            customer.user.save(update_fields=['is_active'])

    msg = f"Client {customer.full_name} has been reactivated." if is_active else f"Client {customer.full_name} has been deactivated."
    messages.info(request, msg)
    return redirect('customers:list')


@staff_or_admin_required
@require_POST
def customer_generate_account_view(request, pk):
    """Generate or link a portal login account for a customer."""
    customer = get_object_or_404(Customer, pk=pk)
    if customer.user:
        messages.info(request, f"Customer already has an active portal account ({customer.user.username}).")
    else:
        from .services import create_user_for_customer
        user, raw_password, created = create_user_for_customer(customer)
        messages.success(
            request,
            f"Portal Account Generated for {customer.full_name} ({customer.customer_code}) — "
            f"Username: {user.username} | Initial Password: {raw_password}"
        )
    next_url = request.POST.get('next')
    if next_url:
        return redirect(next_url)
    return redirect('customers:detail', pk=customer.pk)


@customer_required
def customer_portal_view(request):
    """Dedicated client portal for online self-service."""
    profile = getattr(request.user, 'profile', None)
    today = timezone.localdate()

    upcoming_appointments = []
    past_appointments = []
    my_invoices = []

    try:
        from appointments.models import Appointment
        # Look up by user or linked customer
        upcoming_appointments = Appointment.objects.filter(
            customer__user=request.user,
            appointment_date__gte=today
        ).select_related('customer', 'invoice').prefetch_related('items__therapist', 'items__service', 'invoice__payments').order_by('appointment_date', 'start_time')[:10]

        past_appointments = Appointment.objects.filter(
            customer__user=request.user,
            appointment_date__lt=today
        ).select_related('customer', 'invoice').prefetch_related('items__therapist', 'items__service', 'invoice__payments').order_by('-appointment_date', '-start_time')[:10]
    except Exception:
        pass

    try:
        from billing.models import Invoice
        my_invoices = Invoice.objects.filter(customer__user=request.user).order_by('-invoice_date', '-created_at', '-id')[:5]
    except Exception:
        pass

    context = {
        'profile': profile,
        'upcoming_appointments': upcoming_appointments,
        'past_appointments': past_appointments,
        'my_invoices': my_invoices,
    }
    return render(request, 'customers/portal.html', context)


@customer_required
@require_POST
def customer_cancel_appointment_view(request, pk):
    """Allow customer to cancel their own appointment subject to configured cancellation window."""
    from appointments.models import Appointment, AppointmentStatus
    from spa_settings.models import SpaSettings

    appointment = get_object_or_404(
        Appointment.objects.select_related('customer__user'),
        pk=pk,
        customer__user=request.user
    )

    if appointment.status in [AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED]:
        messages.warning(request, f"This booking is already marked as {appointment.get_status_display().lower()}.")
        return redirect('customers:portal')

    # Check spa cancellation rules
    settings_obj = SpaSettings.get_settings()
    if not settings_obj.allow_customer_cancellation:
        messages.error(request, "Online self-cancellations are currently restricted. Please call our sanctuary concierge.")
        return redirect('customers:portal')

    # Cancellation notice window check
    now = timezone.localtime()
    appt_dt = timezone.make_aware(datetime.combine(appointment.appointment_date, appointment.start_time))
    hours_remaining = (appt_dt - now).total_seconds() / 3600.0

    if hours_remaining < settings_obj.cancellation_notice_hours:
        messages.error(
            request,
            f"Bookings cannot be cancelled online within {settings_obj.cancellation_notice_hours} hours of scheduled time. "
            f"Please contact our concierge directly at {settings_obj.phone}."
        )
        return redirect('customers:portal')

    reason = request.POST.get('cancel_reason', 'Cancelled by customer via online portal.').strip()
    appointment.status = AppointmentStatus.CANCELLED
    appointment.notes = f"{appointment.notes or ''}\n[{now.strftime('%Y-%m-%d %H:%M')}] Client cancelled: {reason}".strip()
    appointment.save()

    # Update item statuses
    appointment.items.all().update(status=AppointmentStatus.CANCELLED)

    messages.success(request, f"Booking #{appointment.booking_reference} has been cancelled successfully.")
    return redirect('customers:portal')
