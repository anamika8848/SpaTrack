import csv
from datetime import datetime, timedelta, date
from decimal import Decimal
from django.db.models import Sum, Count, Q, Avg
from django.utils import timezone
from django.http import HttpResponse

from billing.models import Invoice, Payment, InvoiceStatus, PaymentStatus
from appointments.models import Appointment, AppointmentStatus, AppointmentSource, AppointmentItem
from therapists.models import Therapist
from customers.models import Customer
from purchases.models import Purchase
from expenses.models import Expense


def get_date_range_from_request(request):
    """Parse start and end dates from GET parameters or default to current month."""
    period = request.GET.get('period', 'this_month')
    start_str = request.GET.get('start_date', '').strip()
    end_str = request.GET.get('end_date', '').strip()

    today = timezone.localdate()

    if start_str and end_str:
        try:
            start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_str, '%Y-%m-%d').date()
            return start_date, end_date, 'custom'
        except ValueError:
            pass

    if period == 'today':
        return today, today, 'today'
    elif period == 'yesterday':
        yest = today - timedelta(days=1)
        return yest, yest, 'yesterday'
    elif period == 'this_week':
        start = today - timedelta(days=today.weekday())
        return start, today, 'this_week'
    elif period == 'last_30_days':
        return today - timedelta(days=30), today, 'last_30_days'
    elif period == 'this_month':
        start = today.replace(day=1)
        return start, today, 'this_month'
    elif period == 'this_year':
        start = today.replace(month=1, day=1)
        return start, today, 'this_year'
    else:
        # Default this month
        start = today.replace(day=1)
        return start, today, 'this_month'


def get_sales_analytics(start_date, end_date):
    """Aggregate sales, invoices, and collected revenue."""
    invoices = Invoice.objects.filter(invoice_date__range=[start_date, end_date])
    payments = Payment.objects.filter(payment_date__date__range=[start_date, end_date])

    total_invoiced = invoices.aggregate(s=Sum('grand_total'))['s'] or Decimal('0.00')
    total_tax = invoices.aggregate(s=Sum('total_tax'))['s'] or Decimal('0.00')
    total_collected = payments.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
    invoice_count = invoices.count()
    paid_invoices_count = invoices.filter(payment_status='PAID').count()
    partial_invoices_count = invoices.filter(payment_status='PARTIAL').count()
    pending_invoices_count = invoices.filter(payment_status='PENDING').count()

    # Daily revenue timeline for Chart.js
    current = start_date
    daily_timeline = []
    # If range is under 60 days, show daily points; else show monthly
    delta_days = (end_date - start_date).days
    if delta_days <= 60:
        while current <= end_date:
            day_inv = invoices.filter(invoice_date=current).aggregate(s=Sum('grand_total'))['s'] or Decimal('0.00')
            day_coll = payments.filter(payment_date__date=current).aggregate(s=Sum('amount'))['s'] or Decimal('0.00')
            daily_timeline.append({
                'date': current.strftime('%d %b'),
                'invoiced': float(day_inv),
                'collected': float(day_coll)
            })
            current += timedelta(days=1)

    return {
        'total_invoiced': total_invoiced,
        'total_tax': total_tax,
        'total_collected': total_collected,
        'invoice_count': invoice_count,
        'paid_count': paid_invoices_count,
        'partial_count': partial_invoices_count,
        'pending_count': pending_invoices_count,
        'daily_timeline': daily_timeline,
    }


def get_profit_and_loss_summary(start_date, end_date):
    """
    Computes Net Profit = Collected Revenue - Purchases Total - Operating Expenses Total.
    """
    payments = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date]
    )
    collected_revenue = payments.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')

    purchases = Purchase.objects.filter(purchase_date__range=[start_date, end_date])
    total_purchases = purchases.aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')

    expenses = Expense.objects.filter(expense_date__range=[start_date, end_date])
    total_expenses = expenses.aggregate(s=Sum('amount'))['s'] or Decimal('0.00')

    total_cost = total_purchases + total_expenses
    net_profit = collected_revenue - total_cost
    margin_percent = round((net_profit / collected_revenue * 100), 1) if collected_revenue > Decimal('0.00') else Decimal('0.0')

    return {
        'collected_revenue': collected_revenue,
        'total_purchases': total_purchases,
        'total_expenses': total_expenses,
        'total_cost': total_cost,
        'net_profit': net_profit,
        'margin_percent': margin_percent,
    }


def get_appointment_analytics(start_date, end_date):
    """Aggregate appointment counts, status distribution, and booking sources."""
    appts = Appointment.objects.filter(appointment_date__range=[start_date, end_date])
    total = appts.count()
    completed = appts.filter(status=AppointmentStatus.COMPLETED).count()
    cancelled = appts.filter(status=AppointmentStatus.CANCELLED).count()
    confirmed = appts.filter(status=AppointmentStatus.CONFIRMED).count()
    no_show = appts.filter(status=AppointmentStatus.NO_SHOW).count()

    walkin = appts.filter(source=AppointmentSource.WALK_IN).count()
    online = appts.filter(source=AppointmentSource.ONLINE).count()
    phone = max(0, total - (walkin + online))

    completion_rate = round((completed / total * 100), 1) if total > 0 else 0.0

    return {
        'total': total,
        'completed': completed,
        'cancelled': cancelled,
        'confirmed': confirmed,
        'no_show': no_show,
        'walkin': walkin,
        'online': online,
        'phone': phone,
        'completion_rate': completion_rate,
    }


def get_therapist_performance_summary(start_date, end_date):
    """Therapist performance: appointments fulfilled, minutes served, revenue generated."""
    items = AppointmentItem.objects.filter(
        appointment__appointment_date__range=[start_date, end_date],
        status=AppointmentStatus.COMPLETED
    ).select_related('therapist', 'service')

    therapists = Therapist.objects.filter(status='AVAILABLE')
    results = []
    for t in therapists:
        t_items = items.filter(therapist=t)
        appt_count = t_items.count()
        mins_served = sum(i.duration_minutes for i in t_items)
        hours_served = round(mins_served / 60.0, 1)
        revenue = sum((i.total_price for i in t_items), Decimal('0.00'))
        results.append({
            'therapist': t,
            'completed_count': appt_count,
            'hours_served': hours_served,
            'revenue': revenue,
        })
    results.sort(key=lambda x: x['revenue'], reverse=True)
    return results


def export_queryset_to_csv(filename, headers, rows):
    """Generic CSV stream builder for accounting and business reporting."""
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="{filename}.csv"'
    writer = csv.writer(response)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return response
