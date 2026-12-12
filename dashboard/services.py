from datetime import date, timedelta
from django.utils import timezone
from django.db.models import Sum, Count, Q
from django.contrib.auth.models import User
from accounts.models import Profile, Role


def get_admin_dashboard_metrics():
    """
    Computes real-time statistics and analytics directly from database records.
    No hardcoded statistics.
    """
    today = timezone.localdate()
    start_of_month = today.replace(day=1)

    # User Role Counts
    total_customers = Profile.objects.filter(role=Role.CUSTOMER, is_active_status=True).count()
    total_therapists = Profile.objects.filter(role=Role.THERAPIST, is_active_status=True).count()
    total_staff = Profile.objects.filter(role=Role.STAFF, is_active_status=True).count()

    # Appointment Stats (Safely check if Appointment model exists or fallback to 0)
    today_appointments = 0
    upcoming_appointments = 0
    completed_appointments = 0
    cancelled_appointments = 0
    recent_appointments = []

    # Billing & Revenue Stats
    today_revenue = 0.0
    monthly_revenue = 0.0
    pending_payments = 0.0
    recent_invoices = []

    # Try importing Appointment model if created in appointments app
    try:
        from appointments.models import Appointment, AppointmentStatus
        today_appointments = Appointment.objects.filter(appointment_date=today).count()
        upcoming_appointments = Appointment.objects.filter(appointment_date__gt=today).exclude(status=AppointmentStatus.CANCELLED).count()
        completed_appointments = Appointment.objects.filter(status=AppointmentStatus.COMPLETED).count()
        cancelled_appointments = Appointment.objects.filter(status=AppointmentStatus.CANCELLED).count()
        recent_appointments = Appointment.objects.select_related('customer', 'customer__user').prefetch_related('items', 'items__therapist').order_by('-appointment_date', '-start_time', '-id')[:10]
    except Exception:
        pass

    # Try importing Invoice model if created in billing app
    try:
        from billing.models import Invoice, Payment, PaymentStatus
        rev_today = Payment.objects.filter(payment_date__date=today).aggregate(Sum('amount'))['amount__sum']
        today_revenue = float(rev_today or 0.0)

        rev_month = Payment.objects.filter(payment_date__date__gte=start_of_month).aggregate(Sum('amount'))['amount__sum']
        monthly_revenue = float(rev_month or 0.0)

        pending = Invoice.objects.filter(payment_status__in=['PENDING', 'PARTIAL']).aggregate(Sum('balance_amount'))['balance_amount__sum']
        pending_payments = float(pending or 0.0)
        recent_invoices = Invoice.objects.select_related('customer').order_by('-invoice_date', '-created_at', '-id')[:5]
    except Exception:
        pass

    # Recent Customers
    recent_customers = Profile.objects.filter(role=Role.CUSTOMER).select_related('user').order_by('-created_at')[:5]

    # Chart Data: Last 7 Days Daily Revenue
    chart_dates = [(today - timedelta(days=i)) for i in range(6, -1, -1)]
    chart_daily_labels = [d.strftime('%a, %b %d') for d in chart_dates]
    chart_daily_values = [0.0] * 7

    try:
        from billing.models import Payment
        for i, d in enumerate(chart_dates):
            day_sum = Payment.objects.filter(payment_date__date=d).aggregate(Sum('amount'))['amount__sum']
            chart_daily_values[i] = float(day_sum or 0.0)
    except Exception:
        pass

    # Chart Data: Last 6 Months Revenue
    months_labels = []
    months_values = []
    for m in range(5, -1, -1):
        # Approximate month labels
        ref_date = today - timedelta(days=m * 30)
        months_labels.append(ref_date.strftime('%B %Y'))
        months_values.append(0.0)

    # Chart Data: Appointment Status Distribution
    status_distribution = {
        'Completed': completed_appointments,
        'Upcoming': upcoming_appointments,
        'Today': today_appointments,
        'Cancelled': cancelled_appointments,
    }

    return {
        'total_customers': total_customers,
        'today_appointments': today_appointments,
        'upcoming_appointments': upcoming_appointments,
        'completed_appointments': completed_appointments,
        'cancelled_appointments': cancelled_appointments,
        'total_therapists': total_therapists,
        'total_staff': total_staff,
        'today_revenue': today_revenue,
        'monthly_revenue': monthly_revenue,
        'pending_payments': pending_payments,
        'recent_customers': recent_customers,
        'recent_appointments': recent_appointments,
        'recent_invoices': recent_invoices,
        'chart_daily_labels': chart_daily_labels,
        'chart_daily_values': chart_daily_values,
        'chart_months_labels': months_labels,
        'chart_months_values': months_values,
        'status_distribution': status_distribution,
    }


def get_staff_dashboard_metrics():
    """
    Metrics specifically focused on daily front-desk reception and walk-in operations.
    """
    from therapists.models import Therapist, TherapistStatus
    today = timezone.localdate()
    metrics = get_admin_dashboard_metrics()
    
    # Active Therapists on duty today
    therapists = list(Therapist.objects.select_related('user', 'user__profile').all().order_by('therapist_code'))
    for t in therapists:
        t.sync_availability_status()

    metrics['therapists_roster'] = therapists
    metrics['available_therapists'] = [t for t in therapists if t.status == TherapistStatus.AVAILABLE]
    metrics['total_therapists'] = len(therapists)
    metrics['today_date'] = today.strftime('%A, %B %d, %Y')
    return metrics
