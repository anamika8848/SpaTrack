from datetime import date, datetime, time, timedelta
from decimal import Decimal
from django.db import transaction
from django.db.models import Count, Q
from django.core.exceptions import ValidationError
from customers.models import Customer, CustomerStatus, get_valid_appointment_customers
from catalog.models import Service, Package
from therapists.models import Therapist, TherapistLeave, TherapistStatus
from .models import Appointment, AppointmentItem, AppointmentStatus, AppointmentSource

DAY_CODE_MAP = {
    0: 'MON',
    1: 'TUE',
    2: 'WED',
    3: 'THU',
    4: 'FRI',
    5: 'SAT',
    6: 'SUN',
}


def add_minutes_to_time(base_time, minutes):
    """Add duration in minutes to a datetime.time object."""
    dt = datetime.combine(date.today(), base_time) + timedelta(minutes=minutes)
    return dt.time()


def time_to_minutes(t):
    """Convert a datetime.time or 'HH:MM'/'HH:MM:SS' string to minutes from midnight."""
    if isinstance(t, str):
        parts = t.split(':')
        return int(parts[0]) * 60 + int(parts[1])
    return t.hour * 60 + t.minute


def times_overlap(start1, end1, start2, end2):
    """True if time range 1 overlaps with time range 2."""
    s1, e1 = time_to_minutes(start1), time_to_minutes(end1)
    s2, e2 = time_to_minutes(start2), time_to_minutes(end2)
    return max(s1, s2) < min(e1, e2)


def is_therapist_available(therapist, appt_date, start_time, end_time, service=None, exclude_item_id=None):
    """
    Validates whether a therapist can take an appointment slot on a given date:
    1. Active status
    2. Qualified for service (if service is provided)
    3. Works on that day of week
    4. Within shift start & end hours
    5. Does not overlap with lunch break
    6. Not on leave on that date
    7. No conflicting active appointment item
    """
    # 1. Status
    if therapist.status != TherapistStatus.AVAILABLE:
        if therapist.status == TherapistStatus.ON_BREAK:
            return False, "Therapist is currently taking a break."
        elif therapist.status == TherapistStatus.OFFLINE:
            return False, "Therapist is currently offline."
        elif therapist.status == TherapistStatus.ON_LEAVE:
            return False, "Therapist is currently on leave."
        return False, "Therapist is currently inactive or unavailable."

    # 2. Service Qualification
    if service and not therapist.qualified_services.filter(id=service.id).exists():
        return False, f"Therapist {therapist.full_name} is not certified/qualified for {service.name}."

    # 3. Working Day Check
    day_code = DAY_CODE_MAP.get(appt_date.weekday())
    if not therapist.is_working_on_day(day_code):
        return False, f"Therapist does not work on {day_code}."

    # 4. Shift Hours Check
    slot_start_m = time_to_minutes(start_time)
    slot_end_m = time_to_minutes(end_time)
    shift_start_m = time_to_minutes(therapist.shift_start_time)
    shift_end_m = time_to_minutes(therapist.shift_end_time)

    if slot_start_m < shift_start_m or slot_end_m > shift_end_m:
        return False, f"Slot is outside working shift ({therapist.shift_start_time.strftime('%H:%M')} - {therapist.shift_end_time.strftime('%H:%M')})."

    # 5. Break Hours Check
    if times_overlap(start_time, end_time, therapist.break_start_time, therapist.break_end_time):
        return False, f"Slot conflicts with lunch break ({therapist.break_start_time.strftime('%H:%M')} - {therapist.break_end_time.strftime('%H:%M')})."

    # 6. Leaves Check
    active_leaves = TherapistLeave.objects.filter(
        therapist=therapist,
        start_date__lte=appt_date,
        end_date__gte=appt_date,
        status=TherapistLeave.LeaveStatus.APPROVED
    )
    for l in active_leaves:
        if l.is_early_return and l.early_return_date and appt_date >= l.early_return_date:
            continue
        return False, "Therapist is on scheduled leave on this date."

    # 7. Conflicting Appointments Check
    conflicts_qs = AppointmentItem.objects.filter(
        therapist=therapist,
        appointment__appointment_date=appt_date
    ).exclude(status=AppointmentStatus.CANCELLED)

    if exclude_item_id:
        conflicts_qs = conflicts_qs.exclude(id=exclude_item_id)

    # Clean up expired unpaid holds (older than 30 mins with no cash selected)
    from django.utils import timezone as dj_timezone
    cutoff = dj_timezone.now() - timedelta(minutes=30)
    for item in conflicts_qs:
        appt = item.appointment
        if appt.status == AppointmentStatus.PENDING and appt.created_at and appt.created_at < cutoff:
            if not appt.is_cash_payment_selected:
                appt.status = AppointmentStatus.CANCELLED
                appt.notes = f"{appt.notes or ''}\n[{dj_timezone.now().strftime('%Y-%m-%d %H:%M')}] System: Cancelled due to payment timeout (30m).".strip()
                appt.save(update_fields=['status', 'notes'])
                appt.items.all().update(status=AppointmentStatus.CANCELLED)
                continue

        if times_overlap(start_time, end_time, item.start_time, item.end_time):
            return False, f"Therapist has a conflicting appointment ({item.start_time.strftime('%H:%M')} - {item.end_time.strftime('%H:%M')})."

    return True, "Available"


def get_available_therapists_for_service(service, appt_date, start_time, end_time, exclude_item_id=None):
    """Returns a list of qualified therapists who are fully available for this slot."""
    Therapist.sync_all_statuses()
    qualified = Therapist.objects.filter(
        status=TherapistStatus.AVAILABLE,
        qualified_services=service
    ).distinct()

    available = []
    for therapist in qualified:
        ok, _ = is_therapist_available(therapist, appt_date, start_time, end_time, service, exclude_item_id)
        if ok:
            available.append(therapist)
    return available


def find_best_therapist_for_service(service, appt_date, start_time, end_time, exclude_therapist_ids=None):
    """
    Automatic Assignment Strategy:
    1. Filter available qualified therapists.
    2. Fair distribution: choose the therapist with fewest appointments on that date.
    """
    available_therapists = get_available_therapists_for_service(service, appt_date, start_time, end_time)
    if exclude_therapist_ids:
        available_therapists = [t for t in available_therapists if t.id not in exclude_therapist_ids]

    if not available_therapists:
        return None

    # Sort by appointment count on this date (fair distribution)
    therapist_ids = [t.id for t in available_therapists]
    counts = AppointmentItem.objects.filter(
        therapist_id__in=therapist_ids,
        appointment__appointment_date=appt_date
    ).exclude(status=AppointmentStatus.CANCELLED).values('therapist_id').annotate(total=Count('id'))

    count_map = {row['therapist_id']: row['total'] for row in counts}

    # Pick therapist with minimum bookings and deterministic tie-breaker
    best_therapist = min(
        available_therapists,
        key=lambda t: (count_map.get(t.id, 0), t.therapist_code or '', t.id)
    )
    return best_therapist


def generate_available_time_slots(appt_date, services_data, business_open=time(9, 0), business_close=time(18, 0), interval_minutes=30, is_simultaneous=False):
    """
    Generates bookable start times on appt_date for the given list of services.
    services_data: list of dicts [{'service': Service_obj, 'duration': 60, ...}]
    """
    if not services_data:
        total_duration = 30
    elif is_simultaneous:
        total_duration = max((s['duration'] for s in services_data), default=30)
    else:
        total_duration = sum(s['duration'] for s in services_data)

    curr_time = business_open
    available_slots = []

    while True:
        end_time = add_minutes_to_time(curr_time, total_duration)
        if time_to_minutes(end_time) > time_to_minutes(business_close):
            break

        slot_possible = True
        if is_simultaneous:
            # Simultaneous: All services run concurrently starting at curr_time.
            # Distinct qualified therapists must be available for each service.
            assigned_therapist_ids = set()
            for s_info in services_data:
                srv = s_info['service']
                step_end = add_minutes_to_time(curr_time, s_info['duration'])
                avail_t = get_available_therapists_for_service(srv, appt_date, curr_time, step_end)
                remaining = [t for t in avail_t if t.id not in assigned_therapist_ids]
                if not remaining:
                    slot_possible = False
                    break
                assigned_therapist_ids.add(remaining[0].id)
        else:
            # Sequential: One service after another
            step_start = curr_time
            for s_info in services_data:
                srv = s_info['service']
                step_end = add_minutes_to_time(step_start, s_info['duration'])
                avail_t = get_available_therapists_for_service(srv, appt_date, step_start, step_end)
                if not avail_t:
                    slot_possible = False
                    break
                step_start = step_end

        if slot_possible:
            available_slots.append(curr_time.strftime('%H:%M'))

        next_m = time_to_minutes(curr_time) + interval_minutes
        if next_m >= time_to_minutes(business_close):
            break
        curr_time = time(next_m // 60, next_m % 60)

    return available_slots


def resolve_therapist_schedule(services_data, appt_date, start_time_input, is_simultaneous=False, requested_therapists=None):
    """
    Calculates exact timings, available therapists, and assigned therapist for each treatment.
    Used by interactive UI and booking validation to provide real-time updates.
    """
    if isinstance(start_time_input, str):
        st_parts = start_time_input.split(':')
        base_start = time(int(st_parts[0]), int(st_parts[1]))
    else:
        base_start = start_time_input

    schedule = []
    current_step_start = base_start
    assigned_records = []

    for idx, s_info in enumerate(services_data):
        srv = s_info['service'] if isinstance(s_info, dict) else s_info
        duration = srv.duration_minutes

        if is_simultaneous:
            step_start = base_start
            step_end = add_minutes_to_time(base_start, duration)
        else:
            step_start = current_step_start
            step_end = add_minutes_to_time(current_step_start, duration)
            current_step_start = step_end

        # Overlapping therapists already scheduled in earlier items of this same appointment
        overlapping_ids = {
            rec['therapist_id'] for rec in assigned_records
            if times_overlap(step_start, step_end, rec['start_time'], rec['end_time'])
        }

        # Available therapists from DB for this slot
        all_avail = get_available_therapists_for_service(srv, appt_date, step_start, step_end)
        # Eligible therapists exclude those assigned to concurrent treatments in this booking
        eligible_therapists = [t for t in all_avail if t.id not in overlapping_ids]

        req_id = None
        if requested_therapists and idx < len(requested_therapists):
            req_id = requested_therapists[idx]

        chosen = None
        assignment_status = "Auto-Assigned"
        error_msg = None

        if req_id and str(req_id).isdigit():
            target_id = int(req_id)
            matched = next((t for t in eligible_therapists if t.id == target_id), None)
            if matched:
                chosen = matched
                assignment_status = "Manually Selected"
            else:
                if target_id in overlapping_ids:
                    error_msg = "Therapist is already assigned to a simultaneous treatment at this time."
                else:
                    target_obj = Therapist.objects.filter(id=target_id).first()
                    if target_obj:
                        _, reason = is_therapist_available(target_obj, appt_date, step_start, step_end, srv)
                        error_msg = f"Therapist {target_obj.full_name} is unavailable: {reason}"
                    else:
                        error_msg = "Requested therapist was not found."
                # Fall back to best eligible therapist
                chosen = find_best_therapist_for_service(srv, appt_date, step_start, step_end, exclude_therapist_ids=overlapping_ids)
                if chosen:
                    assignment_status = "Auto-Assigned (Fallback)"
        else:
            chosen = find_best_therapist_for_service(srv, appt_date, step_start, step_end, exclude_therapist_ids=overlapping_ids)

        if chosen:
            assigned_records.append({
                'therapist_id': chosen.id,
                'start_time': step_start,
                'end_time': step_end,
            })
        elif not error_msg:
            error_msg = f"No qualified therapist is available between {step_start.strftime('%H:%M')} and {step_end.strftime('%H:%M')}."

        schedule.append({
            'index': idx,
            'service': srv,
            'service_id': srv.id,
            'service_name': srv.name,
            'duration': duration,
            'start_time': step_start,
            'end_time': step_end,
            'eligible_therapists': eligible_therapists,
            'assigned_therapist': chosen,
            'assignment_status': assignment_status,
            'error': error_msg,
        })

    return schedule


@transaction.atomic
def book_appointment_with_items(customer, appt_date, start_time_str, items_payload, source=AppointmentSource.WALK_IN, created_by=None, notes="", is_simultaneous=False, status=AppointmentStatus.PENDING):
    """
    Critical Booking Engine with Database Transactions and Concurrency Locking.
    items_payload: list of dicts:
      [
        {
          'service_id': 1,
          'therapist_id': 2 or 'ANY',
          'package_id': None,
          'notes': ''
        }, ...
      ]
    """
    if isinstance(start_time_str, str):
        st_parts = start_time_str.split(':')
        base_start_time = time(int(st_parts[0]), int(st_parts[1]))
    else:
        base_start_time = start_time_str

    # Validate customer
    if not customer:
        raise ValidationError("Valid client selection is required.")

    if customer.user:
        if hasattr(customer.user, 'therapist_record'):
            raise ValidationError("Therapist accounts cannot be selected as clients for appointments.")
        if hasattr(customer.user, 'profile') and customer.user.profile.role in ['THERAPIST', 'STAFF', 'ADMIN']:
            raise ValidationError(f"Accounts with role '{customer.user.profile.get_role_display()}' cannot be selected as clients.")
        if customer.user.is_staff or customer.user.is_superuser:
            raise ValidationError("Staff and administrator accounts cannot be selected as clients.")

    if not items_payload:
        raise ValidationError("At least one spa treatment service must be selected.")

    # Calculate sequential start and end times
    prepared_items = []
    current_step_start = base_start_time

    for idx, item_data in enumerate(items_payload, start=1):
        service = Service.objects.select_related('category').get(id=item_data['service_id'])
        duration = service.duration_minutes
        
        if is_simultaneous:
            step_start = base_start_time
            step_end = add_minutes_to_time(base_start_time, duration)
        else:
            step_start = current_step_start
            step_end = add_minutes_to_time(current_step_start, duration)
            current_step_start = step_end

        # Overlapping therapists already assigned in earlier items of this same booking
        overlapping_ids = [
            p['therapist'].id for p in prepared_items
            if times_overlap(step_start, step_end, p['start_time'], p['end_time'])
        ]

        requested_therapist_id = item_data.get('therapist_id')
        chosen_therapist = None

        if requested_therapist_id and str(requested_therapist_id).isdigit():
            # OPTION A: SPECIFIC THERAPIST
            req_id_int = int(requested_therapist_id)
            chosen_therapist = Therapist.objects.select_for_update().get(id=req_id_int)
            if req_id_int in overlapping_ids:
                raise ValidationError(f"Therapist {chosen_therapist.full_name} is already assigned to another simultaneous treatment at this time.")
            avail, reason = is_therapist_available(chosen_therapist, appt_date, step_start, step_end, service)
            if not avail:
                raise ValidationError(f"Therapist {chosen_therapist.full_name} is unavailable for {service.name} ({step_start.strftime('%H:%M')} - {step_end.strftime('%H:%M')}): {reason}")
        else:
            # OPTION B: ANY AVAILABLE THERAPIST (Automatic Assignment)
            chosen_therapist = find_best_therapist_for_service(service, appt_date, step_start, step_end, exclude_therapist_ids=overlapping_ids)
            if not chosen_therapist:
                raise ValidationError(f"No qualified therapist is available for {service.name} between {step_start.strftime('%H:%M')} and {step_end.strftime('%H:%M')}. Please choose another time slot.")

        # Snapshots
        orig_price = service.original_price
        offer_price = service.offer_price
        discount = service.discount_amount
        tax_pct = service.tax_percentage
        tax_amt = service.tax_amount
        final_price = service.total_price_with_tax

        package_obj = None
        if item_data.get('package_id'):
            package_obj = Package.objects.filter(id=item_data['package_id']).first()

        prepared_items.append({
            'sequence_order': idx,
            'service': service,
            'package': package_obj,
            'therapist': chosen_therapist,
            'start_time': step_start,
            'end_time': step_end,
            'duration_minutes': duration,
            'original_price': orig_price,
            'offer_price': offer_price,
            'discount': discount,
            'tax_percentage': tax_pct,
            'tax_amount': tax_amt,
            'final_price': final_price,
            'notes': item_data.get('notes', ''),
        })

    # Total appointment time span
    overall_start = prepared_items[0]['start_time']
    overall_end = prepared_items[-1]['end_time'] if not is_simultaneous else max((item['end_time'] for item in prepared_items), key=lambda t: time_to_minutes(t))

    appointment = Appointment.objects.create(
        customer=customer,
        source=source,
        status=status,
        appointment_date=appt_date,
        start_time=overall_start,
        end_time=overall_end,
        notes=notes,
        created_by=created_by
    )

    for p in prepared_items:
        AppointmentItem.objects.create(
            appointment=appointment,
            service=p['service'],
            package=p['package'],
            therapist=p['therapist'],
            sequence_order=p['sequence_order'],
            start_time=p['start_time'],
            end_time=p['end_time'],
            duration_minutes=p['duration_minutes'],
            original_price=p['original_price'],
            offer_price=p['offer_price'],
            discount=p['discount'],
            tax_percentage=p['tax_percentage'],
            tax_amount=p['tax_amount'],
            final_price=p['final_price'],
            status=status,
            notes=p['notes'],
        )

    appointment.recalculate_totals()
    return appointment
