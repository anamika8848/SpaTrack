import json
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from accounts.decorators import admin_required, staff_or_admin_required
from .services import get_admin_dashboard_metrics, get_staff_dashboard_metrics


@admin_required
def admin_dashboard_view(request):
    """
    Primary administrative executive dashboard with analytics, revenue KPIs,
    and operations controls.
    """
    from therapists.models import Therapist, TherapistLeave
    metrics = get_admin_dashboard_metrics()
    
    therapists_qs = list(Therapist.objects.select_related('user', 'user__profile').all().order_by('therapist_code'))
    for t in therapists_qs:
        t.sync_availability_status()

    # Therapist Leave Approval Requests
    leave_status_filter = request.GET.get('leave_status', '').strip().upper()
    all_leaves_qs = TherapistLeave.objects.select_related(
        'therapist', 'therapist__user', 'applied_by', 'approved_by', 'rejected_by'
    ).all().order_by('-created_at')

    leave_counts = {
        'all': all_leaves_qs.count(),
        'pending': all_leaves_qs.filter(status=TherapistLeave.LeaveStatus.PENDING).count(),
        'approved': all_leaves_qs.filter(status=TherapistLeave.LeaveStatus.APPROVED).count(),
        'rejected': all_leaves_qs.filter(status=TherapistLeave.LeaveStatus.REJECTED).count(),
        'cancelled': all_leaves_qs.filter(status=TherapistLeave.LeaveStatus.CANCELLED).count(),
    }

    if leave_status_filter in [TherapistLeave.LeaveStatus.PENDING, TherapistLeave.LeaveStatus.APPROVED, TherapistLeave.LeaveStatus.REJECTED, TherapistLeave.LeaveStatus.CANCELLED]:
        leave_requests = all_leaves_qs.filter(status=leave_status_filter)
    else:
        leave_requests = all_leaves_qs

    # JSON formatted chart payloads for frontend Chart.js rendering
    chart_payload = {
        'daily_labels': metrics['chart_daily_labels'],
        'daily_values': metrics['chart_daily_values'],
        'status_labels': list(metrics['status_distribution'].keys()),
        'status_values': list(metrics['status_distribution'].values()),
    }

    context = {
        'metrics': metrics,
        'therapists_roster': therapists_qs,
        'leave_requests': leave_requests,
        'leave_counts': leave_counts,
        'selected_leave_status': leave_status_filter,
        'chart_payload_json': json.dumps(chart_payload),
    }
    return render(request, 'dashboard/admin_dashboard.html', context)


@staff_or_admin_required
def staff_dashboard_view(request):
    """
    Front-desk staff reception console for daily appointments, walk-in bookings,
    and client check-ins.
    """
    from therapists.models import Therapist, TherapistStatus
    from appointments.models import Appointment, AppointmentItem, AppointmentStatus
    from django.db.models import Q

    today = timezone.localdate()
    metrics = get_staff_dashboard_metrics()

    # Search filter for appointment queue
    search_q = request.GET.get('q', '').strip()
    if search_q:
        filtered_appts = Appointment.objects.filter(
            Q(customer__first_name__icontains=search_q) |
            Q(customer__last_name__icontains=search_q) |
            Q(customer__phone__icontains=search_q) |
            Q(booking_reference__icontains=search_q) |
            Q(items__service__name__icontains=search_q)
        ).select_related('customer', 'customer__user').prefetch_related('items', 'items__therapist').distinct().order_by('-appointment_date', '-start_time', '-id')[:20]
        metrics['recent_appointments'] = list(filtered_appts)

    status_filter = request.GET.get('status', '').strip().upper()
    therapists_qs = list(Therapist.objects.select_related('user', 'user__profile').prefetch_related('qualified_services').all().order_by('therapist_code'))
    for t in therapists_qs:
        t.sync_availability_status()

    # Filter if requested
    if status_filter:
        filtered_therapists = [t for t in therapists_qs if t.status == status_filter]
    else:
        filtered_therapists = therapists_qs

    # Detect therapists on break/offline who have active appointments today
    alert_therapists = []
    for t in therapists_qs:
        if t.status in [TherapistStatus.ON_BREAK, TherapistStatus.OFFLINE]:
            has_appts = AppointmentItem.objects.filter(
                therapist=t,
                appointment__appointment_date=today
            ).exclude(status__in=[AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED]).exists()
            if has_appts:
                alert_therapists.append(t)

    context = {
        'metrics': metrics,
        'search_query': search_q,
        'therapists_roster': filtered_therapists,
        'all_therapists_count': len(therapists_qs),
        'selected_status': status_filter,
        'alert_therapists': alert_therapists,
        'available_count': sum(1 for t in therapists_qs if t.status == TherapistStatus.AVAILABLE),
        'break_count': sum(1 for t in therapists_qs if t.status == TherapistStatus.ON_BREAK),
        'offline_count': sum(1 for t in therapists_qs if t.status == TherapistStatus.OFFLINE),
        'leave_count': sum(1 for t in therapists_qs if t.status == TherapistStatus.ON_LEAVE),
    }
    return render(request, 'dashboard/staff_dashboard.html', context)
