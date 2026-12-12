import json
from datetime import date, datetime, timedelta, time
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.core.exceptions import ValidationError

from accounts.decorators import staff_or_admin_required, customer_required
from customers.models import Customer, get_valid_appointment_customers
from catalog.models import Category, Service, Package
from therapists.models import Therapist, TherapistStatus
from .models import Appointment, AppointmentItem, AppointmentStatus, AppointmentSource
from .services import (
    is_therapist_available,
    get_available_therapists_for_service,
    generate_available_time_slots,
    book_appointment_with_items,
    resolve_therapist_schedule,
)
from .forms import AppointmentStatusForm, QuickCustomerForm


@staff_or_admin_required
def appointment_calendar_view(request):
    """
    Professional Appointment Calendar with:
    - Day view, Week view, Month view
    - Date picker and today/prev/next navigation
    - Filters: therapist, status, customer search
    - Therapist-wise appointment columns
    """
    view_type = request.GET.get('view', 'day').lower()  # 'day', 'week', 'month'
    date_str = request.GET.get('date', '').strip()
    therapist_filter = request.GET.get('therapist', '').strip()
    status_filter = request.GET.get('status', '').strip()
    search_q = request.GET.get('q', '').strip()

    if date_str:
        try:
            current_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            current_date = timezone.localdate()
    else:
        current_date = timezone.localdate()

    # Prev / Next navigation dates
    if view_type == 'day':
        prev_date = current_date - timedelta(days=1)
        next_date = current_date + timedelta(days=1)
    elif view_type == 'week':
        # Start on Monday of the week
        start_of_week = current_date - timedelta(days=current_date.weekday())
        prev_date = start_of_week - timedelta(days=7)
        next_date = start_of_week + timedelta(days=7)
    else:  # month
        prev_date = (current_date.replace(day=1) - timedelta(days=1)).replace(day=1)
        next_date = (current_date.replace(day=28) + timedelta(days=4)).replace(day=1)

    # Base Query
    appointments_qs = Appointment.objects.select_related('customer', 'created_by').prefetch_related('items__therapist', 'items__service')

    if status_filter:
        appointments_qs = appointments_qs.filter(status=status_filter)

    if therapist_filter:
        appointments_qs = appointments_qs.filter(items__therapist_id=therapist_filter).distinct()

    if search_q:
        appointments_qs = appointments_qs.filter(
            Q(customer__first_name__icontains=search_q) |
            Q(customer__last_name__icontains=search_q) |
            Q(customer__phone__icontains=search_q) |
            Q(booking_reference__icontains=search_q)
        )

    # Date-range filtering according to view
    calendar_days = []
    if view_type == 'day':
        appointments = appointments_qs.filter(appointment_date=current_date).order_by('start_time')
    elif view_type == 'week':
        start_of_week = current_date - timedelta(days=current_date.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        appointments = appointments_qs.filter(appointment_date__range=[start_of_week, end_of_week]).order_by('appointment_date', 'start_time')
        for i in range(7):
            d = start_of_week + timedelta(days=i)
            calendar_days.append({
                'date': d,
                'is_today': (d == timezone.localdate()),
                'day_name': d.strftime('%a'),
                'day_num': d.day,
                'appts': [a for a in appointments if a.appointment_date == d]
            })
    else:  # month view
        start_of_month = current_date.replace(day=1)
        # approximate 31 days
        next_m = (start_of_month.replace(day=28) + timedelta(days=4)).replace(day=1)
        end_of_month = next_m - timedelta(days=1)
        appointments = appointments_qs.filter(appointment_date__range=[start_of_month, end_of_month]).order_by('appointment_date', 'start_time')

    therapists = Therapist.objects.filter(status=TherapistStatus.AVAILABLE)

    context = {
        'view_type': view_type,
        'current_date': current_date,
        'prev_date': prev_date,
        'next_date': next_date,
        'today_date': timezone.localdate(),
        'appointments': appointments if view_type != 'week' else [],
        'calendar_days': calendar_days,
        'therapists': therapists,
        'selected_therapist': therapist_filter,
        'status_filter': status_filter,
        'search_q': search_q,
        'status_choices': AppointmentStatus.choices,
    }
    return render(request, 'appointments/appointment_calendar.html', context)


@staff_or_admin_required
def appointment_create_view(request):
    """
    Staff / Reception Walk-in & Phone Booking console:
    - Customer selection / fast registration
    - Services & Packages catalog selection
    - Specific therapist or Any Available per service
    - Dynamic calculation of subtotal, tax, discounts, duration
    - Real-time time slot availability verification
    """
    if request.method == 'POST':
        try:
            customer_id = request.POST.get('customer_id')
            appt_date_str = request.POST.get('appointment_date')
            start_time_str = request.POST.get('start_time')
            source = request.POST.get('source', AppointmentSource.WALK_IN)
            notes = request.POST.get('notes', '')
            is_simultaneous = request.POST.get('is_simultaneous') == 'true'

            # Items payload JSON
            items_json = request.POST.get('items_payload', '[]')
            items_payload = json.loads(items_json)

            customer = get_valid_appointment_customers().filter(id=customer_id).first()
            if not customer:
                raise ValidationError("Please select a valid registered or walk-in client.")
            appt_date = datetime.strptime(appt_date_str, '%Y-%m-%d').date()

            appointment = book_appointment_with_items(
                customer=customer,
                appt_date=appt_date,
                start_time_str=start_time_str,
                items_payload=items_payload,
                source=source,
                created_by=request.user,
                notes=notes,
                is_simultaneous=is_simultaneous,
                status=AppointmentStatus.PENDING
            )
            assigned_summary = ", ".join(f"{item.service.name}: {item.therapist.full_name} ({item.therapist.therapist_code})" for item in appointment.items.all())
            messages.success(request, f"Appointment #{appointment.booking_reference} successfully created for {customer.full_name} on {appt_date} at {appointment.start_time.strftime('%H:%M')}.")
            return redirect('appointments:detail', pk=appointment.pk)
        except ValidationError as e:
            msg = e.messages[0] if hasattr(e, 'messages') and e.messages else str(e)
            messages.error(request, f"Booking Error: {msg}")
        except Exception as e:
            messages.error(request, f"Booking Error: {str(e)}")

    customers = get_valid_appointment_customers()
    categories = Category.objects.filter(is_active=True).prefetch_related('services')
    services = Service.objects.filter(is_active=True).select_related('category')
    packages = Package.objects.filter(is_active=True).prefetch_related('services')
    Therapist.sync_all_statuses()
    therapists = Therapist.objects.filter(status=TherapistStatus.AVAILABLE).prefetch_related('qualified_services')

    context = {
        'customers': customers,
        'categories': categories,
        'services': services,
        'packages': packages,
        'therapists': therapists,
        'today_date': timezone.localdate().strftime('%Y-%m-%d'),
        'default_start_time': '10:00',
        'preselected_service_id': request.GET.get('service', ''),
        'preselected_package_id': request.GET.get('package', ''),
    }
    return render(request, 'appointments/appointment_form.html', context)


@customer_required
def online_booking_view(request):
    """Customer self-service online appointment booking flow."""
    profile = getattr(request.user, 'profile', None)
    customer = Customer.objects.filter(user=request.user).first()
    if not customer and profile:
        customer = Customer.objects.create(
            user=request.user,
            first_name=request.user.first_name or request.user.username,
            last_name=request.user.last_name or '',
            phone=profile.phone or '+91 99999 88888',
            email=request.user.email
        )

    if request.method == 'POST':
        try:
            appt_date_str = request.POST.get('appointment_date')
            start_time_str = request.POST.get('start_time')
            notes = request.POST.get('notes', '')
            items_json = request.POST.get('items_payload', '[]')
            items_payload = json.loads(items_json)

            appt_date = datetime.strptime(appt_date_str, '%Y-%m-%d').date()

            appointment = book_appointment_with_items(
                customer=customer,
                appt_date=appt_date,
                start_time_str=start_time_str,
                items_payload=items_payload,
                source=AppointmentSource.ONLINE,
                created_by=request.user,
                notes=notes,
                status=AppointmentStatus.PENDING
            )
            assigned_summary = ", ".join(f"{item.service.name}: {item.therapist.full_name} ({item.therapist.therapist_code})" for item in appointment.items.all())
            messages.success(request, f"Your booking #{appointment.booking_reference} has been placed for {appt_date} at {appointment.start_time.strftime('%H:%M')}! Please complete payment to confirm your appointment.")
            return redirect('billing:payment', appointment_id=appointment.id)
        except ValidationError as e:
            msg = e.messages[0] if hasattr(e, 'messages') and e.messages else str(e)
            messages.error(request, f"Booking Error: {msg}")
        except Exception as e:
            messages.error(request, f"Booking Error: {str(e)}")

    categories = Category.objects.filter(is_active=True)
    services = Service.objects.filter(is_active=True).select_related('category')
    packages = Package.objects.filter(is_active=True).prefetch_related('services')
    Therapist.sync_all_statuses()
    therapists = Therapist.objects.filter(status=TherapistStatus.AVAILABLE).prefetch_related('qualified_services')

    context = {
        'customer': customer,
        'categories': categories,
        'services': services,
        'packages': packages,
        'therapists': therapists,
        'today_date': (timezone.localdate() + timedelta(days=1)).strftime('%Y-%m-%d'),
        'preselected_service_id': request.GET.get('service', ''),
        'preselected_package_id': request.GET.get('package', ''),
    }
    return render(request, 'appointments/online_booking.html', context)


@login_required
def appointment_detail_view(request, pk):
    """View details of a booking, assigned treatments, and update status."""
    appointment = get_object_or_404(
        Appointment.objects.select_related('customer', 'created_by').prefetch_related('items__service', 'items__therapist'),
        pk=pk
    )

    # Permission check: customer can only view their own
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_customer and appointment.customer.user != request.user:
        messages.error(request, "You are not authorized to view this booking.")
        return redirect('customers:portal')

    # Permission check: therapist can only view bookings assigned to them
    if profile and profile.is_therapist:
        if not appointment.items.filter(therapist__user=request.user).exists():
            messages.error(request, "You are not authorized to view this booking.")
            return redirect('therapists:dashboard')

    status_form = AppointmentStatusForm(instance=appointment)

    # Check if an invoice already exists for this appointment
    has_invoice = False
    invoice_obj = None
    try:
        from billing.models import Invoice
        invoice_obj = Invoice.objects.filter(appointment=appointment).first()
        has_invoice = (invoice_obj is not None)
    except Exception:
        pass

    context = {
        'appointment': appointment,
        'items': appointment.items.all(),
        'status_form': status_form,
        'has_invoice': has_invoice,
        'invoice': invoice_obj,
    }
    return render(request, 'appointments/appointment_detail.html', context)


@staff_or_admin_required
@require_POST
def appointment_update_status_view(request, pk):
    """Update status of an appointment (e.g. COMPLETED, IN_PROGRESS, CANCELLED)."""
    appointment = get_object_or_404(Appointment, pk=pk)
    new_status = request.POST.get('status')
    notes = request.POST.get('notes', '')

    if new_status in AppointmentStatus.values:
        appointment.status = new_status
        if notes:
            appointment.notes = f"{appointment.notes}\n[{timezone.now().strftime('%Y-%m-%d %H:%M')}] {notes}".strip()
        appointment.save()

        # Update all items status to match
        appointment.items.all().update(status=new_status)
        messages.success(request, f"Appointment status updated to '{appointment.get_status_display()}'.")

    return redirect('appointments:detail', pk=appointment.pk)


# ==============================================================================
# AJAX / REST Endpoints for Dynamic Booking Form
# ==============================================================================

def api_check_availability(request):
    """
    JSON endpoint:
    GET params:
      - date: YYYY-MM-DD
      - services: comma-separated service IDs (e.g. 1,2,3)
      - simultaneous: true/false
      - start_time: HH:MM (optional, to resolve exact schedule and therapist assignments)
      - assigned_therapists: comma-separated therapist IDs or 'ANY' (optional)
    Returns:
      - slots: list of available start times
      - therapists_by_service: available qualified therapists for each service
      - schedule: detailed timing and assigned therapists per service (when start_time is provided)
    """
    date_str = request.GET.get('date')
    services_str = request.GET.get('services', '')
    simultaneous = request.GET.get('simultaneous', 'false').lower() == 'true'
    start_time_str = request.GET.get('start_time', '').strip()
    assigned_therapists_str = request.GET.get('assigned_therapists', '').strip()

    if not date_str or not services_str:
        return JsonResponse({'slots': [], 'error': 'Date and services are required.'})

    try:
        appt_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        return JsonResponse({'slots': [], 'error': 'Invalid date format.'})

    srv_ids = [int(sid) for sid in services_str.split(',') if sid.strip().isdigit()]
    services = list(Service.objects.filter(id__in=srv_ids))
    if not services:
        return JsonResponse({'slots': [], 'error': 'No valid services found.'})

    # Prepare services data list preserving selected order
    services_data = []
    for sid in srv_ids:
        srv = next((s for s in services if s.id == sid), None)
        if srv:
            services_data.append({'service': srv, 'duration': srv.duration_minutes})

    available_slots = generate_available_time_slots(appt_date, services_data, is_simultaneous=simultaneous)

    # For each service, find list of qualified therapists (general catalog qualification)
    Therapist.sync_all_statuses()
    therapists_map = {}
    for srv in services:
        qualified = Therapist.objects.filter(status=TherapistStatus.AVAILABLE, qualified_services=srv)
        therapists_map[srv.id] = [
            {
                'id': t.id,
                'name': t.full_name,
                'code': t.therapist_code,
                'experience': t.experience_years,
                'specialization': t.specialization,
                'phone': t.phone or '',
            }
            for t in qualified
        ]

    # If start_time is supplied, compute detailed per-treatment schedule and assignments
    schedule_data = []
    if start_time_str:
        req_therapists = []
        if assigned_therapists_str:
            req_therapists = [t.strip() for t in assigned_therapists_str.split(',')]

        schedule_res = resolve_therapist_schedule(
            services_data=services_data,
            appt_date=appt_date,
            start_time_input=start_time_str,
            is_simultaneous=simultaneous,
            requested_therapists=req_therapists
        )

        for item in schedule_res:
            assigned_t = item['assigned_therapist']
            assigned_dict = None
            if assigned_t:
                assigned_dict = {
                    'id': assigned_t.id,
                    'name': assigned_t.full_name,
                    'code': assigned_t.therapist_code,
                    'specialization': assigned_t.specialization,
                    'experience': assigned_t.experience_years,
                    'phone': assigned_t.phone or '',
                    'status': 'Confirmed & Available',
                }

            eligible_list = [
                {
                    'id': t.id,
                    'name': t.full_name,
                    'code': t.therapist_code,
                    'specialization': t.specialization,
                    'experience': t.experience_years,
                    'phone': t.phone or '',
                }
                for t in item['eligible_therapists']
            ]

            schedule_data.append({
                'index': item['index'],
                'service_id': item['service_id'],
                'service_name': item['service_name'],
                'duration': item['duration'],
                'start_time': item['start_time'].strftime('%H:%M'),
                'end_time': item['end_time'].strftime('%H:%M'),
                'assigned_therapist': assigned_dict,
                'eligible_therapists': eligible_list,
                'assignment_status': item['assignment_status'],
                'error': item['error'],
            })

    total_duration = max((s['duration'] for s in services_data), default=0) if simultaneous else sum(s['duration'] for s in services_data)

    return JsonResponse({
        'slots': available_slots,
        'therapists_by_service': therapists_map,
        'schedule': schedule_data,
        'total_duration': total_duration,
        'is_simultaneous': simultaneous,
    })


@staff_or_admin_required
@require_POST
def api_quick_add_customer(request):
    """Quickly register a walk-in guest via modal without leaving appointment form."""
    form = QuickCustomerForm(request.POST)
    if form.is_valid():
        phone = form.cleaned_data['phone']
        if Customer.objects.filter(phone=phone).exists():
            return JsonResponse({'success': False, 'error': 'Client with this phone number already exists.'})
        cust = form.save()
        return JsonResponse({
            'success': True,
            'customer': {
                'id': cust.id,
                'name': cust.full_name,
                'phone': cust.phone,
                'code': cust.customer_code,
            }
        })
    else:
        errors = [f"{field}: {err[0]}" for field, err in form.errors.items()]
        return JsonResponse({'success': False, 'error': ', '.join(errors)})
