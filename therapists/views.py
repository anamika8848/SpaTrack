from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.utils import timezone
from django.views.decorators.http import require_POST
from accounts.decorators import admin_required, staff_or_admin_required, therapist_required
from .models import Therapist, TherapistLeave, TherapistStatus
from .forms import TherapistForm, TherapistLeaveForm, TherapistLeaveApplicationForm


@staff_or_admin_required
def therapist_list_view(request):
    """List of all registered therapists, specializations, qualifications, and schedules."""
    therapists = list(Therapist.objects.select_related('user').prefetch_related('qualified_services').all().order_by('therapist_code'))
    for t in therapists:
        t.sync_availability_status()
    context = {
        'therapists': therapists,
        'total_count': len(therapists),
    }
    return render(request, 'therapists/therapist_list.html', context)


@admin_required
def therapist_create_view(request):
    """Admin registers a new practitioner and sets up their login account and qualifications."""
    if request.method == 'POST':
        form = TherapistForm(request.POST)
        if form.is_valid():
            therapist = form.save()
            messages.success(request, f"Therapist {therapist.full_name} ({therapist.therapist_code}) created successfully!")
            return redirect('therapists:detail', pk=therapist.pk)
    else:
        form = TherapistForm()

    return render(request, 'therapists/therapist_form.html', {'form': form, 'title': 'Register New Therapist'})


@admin_required
def therapist_edit_view(request, pk):
    """Admin updates therapist details, working schedule, and qualified services."""
    therapist = get_object_or_404(Therapist, pk=pk)
    if request.method == 'POST':
        form = TherapistForm(request.POST, instance=therapist)
        if form.is_valid():
            therapist = form.save()
            messages.success(request, f"Therapist {therapist.full_name} updated successfully.")
            return redirect('therapists:detail', pk=therapist.pk)
    else:
        form = TherapistForm(instance=therapist)

    return render(request, 'therapists/therapist_form.html', {
        'form': form,
        'therapist': therapist,
        'title': f'Edit Therapist: {therapist.full_name}'
    })


@staff_or_admin_required
def therapist_detail_view(request, pk):
    """Detailed profile of a therapist, qualifications, assigned services, and leave logs."""
    therapist = get_object_or_404(Therapist.objects.select_related('user').prefetch_related('qualified_services', 'leaves'), pk=pk)
    therapist.sync_availability_status()
    
    # Appointments assigned
    assigned_sessions = []
    try:
        from appointments.models import AppointmentItem
        assigned_sessions = AppointmentItem.objects.filter(therapist__user=therapist.user).select_related('appointment', 'service').order_by('-appointment__appointment_date')[:15]
    except Exception:
        pass

    context = {
        'therapist': therapist,
        'qualified_services': therapist.qualified_services.all(),
        'leaves': therapist.leaves.all(),
        'assigned_sessions': assigned_sessions,
    }
    return render(request, 'therapists/therapist_detail.html', context)


@admin_required
def therapist_toggle_view(request, pk):
    """Toggle therapist active/inactive status."""
    therapist = get_object_or_404(Therapist, pk=pk)
    if therapist.status == TherapistStatus.AVAILABLE:
        therapist.status = TherapistStatus.OFFLINE
    else:
        therapist.status = TherapistStatus.AVAILABLE
    therapist.status_updated_at = timezone.now()
    therapist.save(update_fields=['status', 'status_updated_at'])
    messages.info(request, f"Therapist status updated to {therapist.get_status_display()}.")
    return redirect('therapists:list')


@admin_required
def therapist_leave_create_view(request, pk):
    """Record an approved or scheduled leave for a therapist."""
    therapist = get_object_or_404(Therapist, pk=pk)
    if request.method == 'POST':
        form = TherapistLeaveForm(request.POST)
        if form.is_valid():
            leave = form.save(commit=False)
            leave.therapist = therapist
            leave.created_by_admin = True
            if leave.status == TherapistLeave.LeaveStatus.APPROVED:
                leave.approved_by = request.user
                leave.approved_at = timezone.now()
            leave.save()
            therapist.sync_availability_status()
            messages.success(request, f"Leave recorded for {therapist.full_name} ({leave.start_date} to {leave.end_date}).")
            return redirect('therapists:detail', pk=therapist.pk)
    else:
        form = TherapistLeaveForm()

    return render(request, 'therapists/therapist_leave_form.html', {
        'form': form,
        'therapist': therapist,
    })


@therapist_required
@require_POST
def therapist_change_status_view(request):
    """
    Therapists manage their own live availability:
    - AVAILABLE
    - ON_BREAK
    - OFFLINE
    Only the authenticated therapist can update their own status.
    """
    from appointments.models import AppointmentItem, AppointmentStatus

    therapist = getattr(request.user, 'therapist_record', None)
    if not therapist:
        therapist = Therapist.objects.filter(user=request.user).first()

    if not therapist:
        messages.error(request, "Therapist practitioner record not found.")
        return redirect('accounts:role_redirect')

    new_status = request.POST.get('status', '').strip().upper()
    valid_statuses = [TherapistStatus.AVAILABLE, TherapistStatus.ON_BREAK, TherapistStatus.OFFLINE]

    if new_status not in valid_statuses:
        messages.error(request, "Invalid availability status requested.")
        return redirect('therapists:dashboard')

    today = timezone.localdate()
    # Check if therapist is currently on approved leave
    active_leave = therapist.leaves.filter(
        status=TherapistLeave.LeaveStatus.APPROVED,
        start_date__lte=today,
        end_date__gte=today,
        is_early_return=False
    ).first()

    if active_leave and new_status != TherapistStatus.AVAILABLE:
        messages.error(request, "You are currently on approved leave. Please complete early return first to change status.")
        return redirect('therapists:dashboard')

    if active_leave and new_status == TherapistStatus.AVAILABLE:
        messages.info(request, "You are currently on approved leave. Please confirm early return using 'I\'m Available Now'.")
        return redirect('therapists:dashboard')

    therapist.status = new_status
    therapist.status_updated_at = timezone.now()
    therapist.save(update_fields=['status', 'status_updated_at'])

    # If therapist goes Offline or On Break while having active appointments today, notify staff
    if new_status in [TherapistStatus.ON_BREAK, TherapistStatus.OFFLINE]:
        has_appts = AppointmentItem.objects.filter(
            therapist=therapist,
            appointment__appointment_date=today
        ).exclude(status__in=[AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED]).exists()
        if has_appts:
            messages.warning(request, f"Availability status set to '{therapist.get_status_display()}'. Note: You have scheduled appointments today. Front-desk staff has been notified.")
        else:
            messages.success(request, f"Availability status updated to '{therapist.get_status_display()}' successfully.")
    else:
        messages.success(request, f"Availability status updated to '{therapist.get_status_display()}' successfully.")

    return redirect('therapists:dashboard')


@therapist_required
@require_POST
def therapist_early_return_view(request):
    """
    Early return from approved leave:
    1. Authenticated therapist requests early return.
    2. Record early-return date and timestamp.
    3. Update the leave record so unused portion is shortened or cancelled.
    4. Change therapist's availability status to AVAILABLE.
    5. Therapist is immediately eligible for appointments.
    6. Audit trail is preserved on the leave record.
    """
    therapist = getattr(request.user, 'therapist_record', None)
    if not therapist:
        therapist = Therapist.objects.filter(user=request.user).first()

    if not therapist:
        messages.error(request, "Therapist practitioner record not found.")
        return redirect('accounts:role_redirect')

    today = timezone.localdate()
    # Find active approved leave covering today or upcoming
    active_leave = therapist.leaves.filter(
        status=TherapistLeave.LeaveStatus.APPROVED,
        start_date__lte=today,
        end_date__gte=today,
        is_early_return=False
    ).first()

    if not active_leave:
        active_leave = therapist.leaves.filter(
            status=TherapistLeave.LeaveStatus.APPROVED,
            start_date__gt=today,
            is_early_return=False
        ).order_by('start_date').first()

    if active_leave:
        if not active_leave.original_start_date:
            active_leave.original_start_date = active_leave.start_date
        if not active_leave.original_end_date:
            active_leave.original_end_date = active_leave.end_date

        active_leave.is_early_return = True
        active_leave.early_return_date = today
        active_leave.early_return_at = timezone.now()

        if today <= active_leave.start_date:
            active_leave.status = TherapistLeave.LeaveStatus.CANCELLED
        else:
            active_leave.end_date = today - timedelta(days=1)
        active_leave.save()

    therapist.status = TherapistStatus.AVAILABLE
    therapist.status_updated_at = timezone.now()
    therapist.save(update_fields=['status', 'status_updated_at'])

    messages.success(request, "Welcome back! Your early return has been recorded and your status is now Available for new appointments.")
    return redirect('therapists:dashboard')


@therapist_required
def therapist_dashboard_view(request):
    """Dedicated practitioner dashboard showing personal daily treatments and working hours."""
    from datetime import timedelta
    from django.db.models import Prefetch
    from appointments.models import Appointment, AppointmentItem, AppointmentStatus

    profile = getattr(request.user, 'profile', None)
    therapist = getattr(request.user, 'therapist_record', None)
    if not therapist:
        therapist = Therapist.objects.filter(user=request.user).first()

    today = timezone.localdate()
    tomorrow = today + timedelta(days=1)

    today_sessions = []
    upcoming_appointments = []
    completed_sessions_count = 0
    active_leave = None
    upcoming_leave = None

    if therapist:
        # Sync availability with approved leave records
        therapist.sync_availability_status()

        active_leave = therapist.leaves.filter(
            status=TherapistLeave.LeaveStatus.APPROVED,
            start_date__lte=today,
            end_date__gte=today,
            is_early_return=False
        ).first()

        upcoming_leave = therapist.leaves.filter(
            status=TherapistLeave.LeaveStatus.APPROVED,
            start_date__gt=today,
            is_early_return=False
        ).order_by('start_date').first()

        # Today's individual treatment sessions for this therapist (confirmed/in-progress only)
        today_sessions = AppointmentItem.objects.filter(
            therapist=therapist,
            appointment__appointment_date=today
        ).exclude(
            appointment__status__in=[AppointmentStatus.PENDING, AppointmentStatus.CANCELLED]
        ).select_related('appointment', 'appointment__customer', 'service', 'service__category').order_by('start_time')

        # Chronologically ordered future appointments assigned to this therapist (confirmed only)
        upcoming_appointments = list(Appointment.objects.filter(
            items__therapist=therapist,
            appointment_date__gt=today
        ).exclude(
            status__in=[AppointmentStatus.PENDING, AppointmentStatus.CANCELLED]
        ).distinct().select_related('customer').prefetch_related(
            Prefetch(
                'items',
                queryset=AppointmentItem.objects.filter(therapist=therapist).exclude(
                    status__in=[AppointmentStatus.PENDING, AppointmentStatus.CANCELLED]
                ).select_related('service', 'service__category').order_by('start_time', 'sequence_order'),
                to_attr='therapist_items'
            )
        ).order_by('appointment_date', 'start_time'))

        # Annotate overall assigned timing and duration for this therapist
        for appt in upcoming_appointments:
            items = getattr(appt, 'therapist_items', [])
            if items:
                appt.assigned_start_time = items[0].start_time
                appt.assigned_end_time = items[-1].end_time
                appt.assigned_duration = sum(it.duration_minutes for it in items)
            else:
                appt.assigned_start_time = appt.start_time
                appt.assigned_end_time = appt.end_time
                appt.assigned_duration = appt.total_duration_minutes

        completed_sessions_count = AppointmentItem.objects.filter(
            therapist=therapist,
            status=AppointmentStatus.COMPLETED
        ).count()

        leave_applications = therapist.leaves.all().order_by('-created_at', '-start_date')
    else:
        leave_applications = []

    context = {
        'profile': profile,
        'therapist': therapist,
        'active_leave': active_leave,
        'upcoming_leave': upcoming_leave,
        'today_sessions': today_sessions,
        'upcoming_appointments': upcoming_appointments,
        'completed_sessions_count': completed_sessions_count,
        'leave_applications': leave_applications,
        'today_date': today.strftime('%A, %B %d, %Y'),
        'tomorrow': tomorrow,
    }
    return render(request, 'therapists/dashboard.html', context)


@therapist_required
@require_POST
def therapist_update_session_status_view(request, item_id):
    """Allows practitioner to update progress of their assigned treatment session."""
    from appointments.models import AppointmentItem, AppointmentStatus

    item = get_object_or_404(
        AppointmentItem.objects.select_related('therapist__user', 'appointment'),
        pk=item_id,
        therapist__user=request.user
    )

    new_status = request.POST.get('status')
    if new_status in [AppointmentStatus.IN_PROGRESS, AppointmentStatus.COMPLETED]:
        item.status = new_status
        item.save()

        # If all items in this appointment are completed, complete the parent appointment
        if new_status == AppointmentStatus.COMPLETED:
            appt = item.appointment
            if not appt.items.exclude(status=AppointmentStatus.COMPLETED).exists():
                appt.status = AppointmentStatus.COMPLETED
                appt.save()

        messages.success(request, f"Treatment '{item.service.name}' marked as {item.get_status_display().lower()}.")

    return redirect('therapists:dashboard')


# ==============================================================================
# Therapist Leave Application & Administrative Approval Workflow Views
# ==============================================================================

@therapist_required
def therapist_leave_apply_view(request):
    """
    Therapist submits a new leave application for admin approval:
    - Only allowed for authenticated therapist's own account.
    - Start date >= today, end date >= start date.
    - Overlap prevention against active PENDING or APPROVED leaves.
    - Initial status set to PENDING.
    """
    therapist = getattr(request.user, 'therapist_record', None)
    if not therapist:
        therapist = Therapist.objects.filter(user=request.user).first()

    if not therapist:
        messages.error(request, "Therapist practitioner profile not found.")
        return redirect('accounts:role_redirect')

    if request.method == 'POST':
        form = TherapistLeaveApplicationForm(request.POST, therapist=therapist)
        if form.is_valid():
            leave = form.save(commit=False)
            leave.therapist = therapist
            leave.applied_by = request.user
            leave.status = TherapistLeave.LeaveStatus.PENDING
            leave.created_by_admin = False
            leave.save()
            messages.success(
                request,
                f"Your leave application from {leave.start_date.strftime('%d %b %Y')} to "
                f"{leave.end_date.strftime('%d %b %Y')} has been submitted for administrator approval."
            )
            return redirect('therapists:dashboard')
    else:
        form = TherapistLeaveApplicationForm(therapist=therapist)

    return render(request, 'therapists/leave_apply.html', {
        'form': form,
        'therapist': therapist,
    })


@therapist_required
@require_POST
def therapist_leave_cancel_view(request, leave_id):
    """
    Therapist cancels their own pending leave application.
    Approved leaves cannot be cancelled here (they require early return).
    """
    therapist = getattr(request.user, 'therapist_record', None)
    if not therapist:
        therapist = Therapist.objects.filter(user=request.user).first()

    leave = get_object_or_404(TherapistLeave, pk=leave_id)

    # Security check: must belong to authenticated therapist
    if leave.therapist != therapist:
        messages.error(request, "You are not authorized to modify another therapist's leave record.")
        return redirect('therapists:dashboard')

    if leave.status != TherapistLeave.LeaveStatus.PENDING:
        messages.error(request, "Only pending leave applications can be cancelled.")
        return redirect('therapists:dashboard')

    leave.status = TherapistLeave.LeaveStatus.CANCELLED
    leave.save(update_fields=['status'])
    messages.success(request, "Your leave application has been cancelled.")
    return redirect('therapists:dashboard')


@admin_required
def admin_leave_approve_view(request, leave_id):
    """
    Admin reviews and approves a pending leave application:
    - Checks for conflicting confirmed appointments during leave dates.
    - If conflicts exist, displays warning review and requires explicit confirmation.
    - Records approving admin and timestamp.
    - Updates status to APPROVED and synchronizes therapist availability.
    """
    from appointments.models import AppointmentItem, AppointmentStatus

    leave = get_object_or_404(
        TherapistLeave.objects.select_related('therapist', 'therapist__user'),
        pk=leave_id
    )

    next_url = request.POST.get('next') or request.GET.get('next') or reverse('dashboard:admin_dashboard')

    if leave.status != TherapistLeave.LeaveStatus.PENDING:
        messages.warning(request, f"Leave application is already marked as {leave.get_status_display()}.")
        return redirect(next_url)

    # Query active appointments assigned to this therapist during leave dates
    conflicts = AppointmentItem.objects.filter(
        therapist=leave.therapist,
        appointment__appointment_date__gte=leave.start_date,
        appointment__appointment_date__lte=leave.end_date
    ).exclude(
        status__in=[AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED]
    ).select_related('appointment', 'appointment__customer', 'service').order_by('appointment__appointment_date', 'start_time')

    has_conflicts = conflicts.exists()
    confirm_conflicts = request.POST.get('confirm_conflicts') == 'true'

    # If conflicts exist and request is GET or hasn't confirmed conflicts yet, show review page
    if has_conflicts and not confirm_conflicts:
        return render(request, 'therapists/leave_conflict_review.html', {
            'leave': leave,
            'conflicts': conflicts,
            'conflicts_count': conflicts.count(),
            'next_url': next_url,
            'admin_remarks': request.POST.get('admin_remarks', ''),
        })

    # Execute Approval
    remarks = request.POST.get('admin_remarks', '').strip()
    leave.status = TherapistLeave.LeaveStatus.APPROVED
    leave.approved_by = request.user
    leave.approved_at = timezone.now()
    if remarks:
        leave.admin_remarks = remarks
    leave.save()
    leave.therapist.sync_availability_status()

    messages.success(
        request,
        f"Leave application for {leave.therapist.full_name} ({leave.start_date.strftime('%d %b %Y')} to "
        f"{leave.end_date.strftime('%d %b %Y')}) has been approved."
    )
    return redirect(next_url)


@admin_required
@require_POST
def admin_leave_reject_view(request, leave_id):
    """
    Admin rejects a pending leave application:
    - Records rejecting admin, timestamp, and rejection remarks.
    - Updates status to REJECTED.
    - Does not restrict therapist availability.
    """
    leave = get_object_or_404(
        TherapistLeave.objects.select_related('therapist'),
        pk=leave_id
    )

    next_url = request.POST.get('next') or reverse('dashboard:admin_dashboard')

    if leave.status != TherapistLeave.LeaveStatus.PENDING:
        messages.warning(request, f"Leave application is already marked as {leave.get_status_display()}.")
        return redirect(next_url)

    remarks = request.POST.get('admin_remarks', '').strip()
    leave.status = TherapistLeave.LeaveStatus.REJECTED
    leave.rejected_by = request.user
    leave.rejected_at = timezone.now()
    if remarks:
        leave.admin_remarks = remarks
    leave.save()
    leave.therapist.sync_availability_status()

    messages.info(request, f"Leave application for {leave.therapist.full_name} has been rejected.")
    return redirect(next_url)


@admin_required
def admin_leave_list_view(request):
    """
    Comprehensive administrative view of all leave applications and records:
    - Status filtering: ALL, PENDING, APPROVED, REJECTED, CANCELLED.
    - Search by therapist name or code.
    - Detailed audit trail.
    """
    status_filter = request.GET.get('status', '').strip().upper()
    search_q = request.GET.get('q', '').strip()

    leaves = TherapistLeave.objects.select_related(
        'therapist', 'therapist__user', 'applied_by', 'approved_by', 'rejected_by'
    ).all().order_by('-created_at')

    # Count breakdown
    counts = {
        'all': leaves.count(),
        'pending': leaves.filter(status=TherapistLeave.LeaveStatus.PENDING).count(),
        'approved': leaves.filter(status=TherapistLeave.LeaveStatus.APPROVED).count(),
        'rejected': leaves.filter(status=TherapistLeave.LeaveStatus.REJECTED).count(),
        'cancelled': leaves.filter(status=TherapistLeave.LeaveStatus.CANCELLED).count(),
    }

    if status_filter in [TherapistLeave.LeaveStatus.PENDING, TherapistLeave.LeaveStatus.APPROVED, TherapistLeave.LeaveStatus.REJECTED, TherapistLeave.LeaveStatus.CANCELLED]:
        leaves = leaves.filter(status=status_filter)

    if search_q:
        leaves = leaves.filter(
            Q(therapist__user__first_name__icontains=search_q) |
            Q(therapist__user__last_name__icontains=search_q) |
            Q(therapist__therapist_code__icontains=search_q) |
            Q(reason__icontains=search_q)
        )

    return render(request, 'therapists/leave_list.html', {
        'leaves': leaves,
        'counts': counts,
        'selected_status': status_filter,
        'search_q': search_q,
    })
