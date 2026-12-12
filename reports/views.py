from decimal import Decimal
from django.shortcuts import render
from django.db.models import Sum, Count, Max
from accounts.decorators import admin_required
from billing.models import Invoice, Payment
from appointments.models import Appointment
from customers.models import Customer
from .services import (
    get_date_range_from_request,
    get_sales_analytics,
    get_profit_and_loss_summary,
    get_appointment_analytics,
    get_therapist_performance_summary,
    export_queryset_to_csv,
)


@admin_required
def reports_overview_view(request):
    """Executive Reports & Analytics Hub."""
    start_date, end_date, period = get_date_range_from_request(request)

    sales_data = get_sales_analytics(start_date, end_date)
    pnl_data = get_profit_and_loss_summary(start_date, end_date)
    appt_data = get_appointment_analytics(start_date, end_date)
    therapist_data = get_therapist_performance_summary(start_date, end_date)

    context = {
        'start_date': start_date,
        'end_date': end_date,
        'period': period,
        'sales': sales_data,
        'pnl': pnl_data,
        'appointments': appt_data,
        'therapists': therapist_data,
    }
    return render(request, 'reports/overview.html', context)


@admin_required
def sales_report_view(request):
    """Sales, invoice, and payment transaction reporting with CSV export."""
    start_date, end_date, period = get_date_range_from_request(request)

    invoices = (
        Invoice.objects.filter(invoice_date__range=[start_date, end_date])
        .select_related('customer', 'appointment')
        .order_by('-invoice_date', '-id')
    )

    if request.GET.get('export') == 'csv':
        headers = ['Invoice Number', 'Date', 'Customer Code', 'Customer Name', 'Subtotal', 'Tax Amount', 'Total Amount', 'Paid Amount', 'Status']
        rows = [
            [
                inv.invoice_number,
                inv.invoice_date.strftime('%Y-%m-%d'),
                inv.customer.customer_code,
                inv.customer.full_name,
                float(inv.subtotal),
                float(inv.total_tax),
                float(inv.grand_total),
                float(inv.paid_amount),
                inv.get_payment_status_display()
            ]
            for inv in invoices
        ]
        return export_queryset_to_csv(f"sales_report_{start_date}_{end_date}", headers, rows)

    sales_data = get_sales_analytics(start_date, end_date)
    context = {
        'invoices': invoices,
        'sales': sales_data,
        'start_date': start_date,
        'end_date': end_date,
        'period': period,
    }
    return render(request, 'reports/sales_report.html', context)


@admin_required
def profit_loss_report_view(request):
    """Profit & Loss Statement (Revenue vs Purchases vs Expenses)."""
    start_date, end_date, period = get_date_range_from_request(request)
    pnl = get_profit_and_loss_summary(start_date, end_date)

    if request.GET.get('export') == 'csv':
        headers = ['Statement Metric', 'Amount (INR)']
        rows = [
            ['Total Collected Revenue', float(pnl['collected_revenue'])],
            ['Product & Supplies Procurement Cost', float(pnl['total_purchases'])],
            ['Operating Expenses & Overheads', float(pnl['total_expenses'])],
            ['Total Costs & Expenses', float(pnl['total_cost'])],
            ['Net Operating Profit', float(pnl['net_profit'])],
            ['Profit Margin Percentage', f"{pnl['margin_percent']}%"],
        ]
        return export_queryset_to_csv(f"profit_loss_statement_{start_date}_{end_date}", headers, rows)

    context = {
        'pnl': pnl,
        'start_date': start_date,
        'end_date': end_date,
        'period': period,
    }
    return render(request, 'reports/profit_loss.html', context)


@admin_required
def appointment_report_view(request):
    """Appointment analytics and booking log."""
    start_date, end_date, period = get_date_range_from_request(request)
    appts = (
        Appointment.objects.filter(appointment_date__range=[start_date, end_date])
        .select_related('customer')
        .order_by('-appointment_date', '-start_time')
    )

    if request.GET.get('export') == 'csv':
        headers = ['Booking Ref', 'Date', 'Time', 'Customer', 'Phone', 'Source', 'Status', 'Total Price']
        rows = [
            [
                a.booking_reference,
                a.appointment_date.strftime('%Y-%m-%d'),
                a.start_time.strftime('%H:%M'),
                a.customer.full_name,
                a.customer.phone,
                a.get_source_display(),
                a.get_status_display(),
                float(a.grand_total)
            ]
            for a in appts
        ]
        return export_queryset_to_csv(f"appointment_report_{start_date}_{end_date}", headers, rows)

    analytics = get_appointment_analytics(start_date, end_date)
    context = {
        'appointments': appts,
        'analytics': analytics,
        'start_date': start_date,
        'end_date': end_date,
        'period': period,
    }
    return render(request, 'reports/appointment_report.html', context)


@admin_required
def therapist_performance_view(request):
    """Practitioner performance and utilization analytics."""
    start_date, end_date, period = get_date_range_from_request(request)
    therapists_perf = get_therapist_performance_summary(start_date, end_date)

    if request.GET.get('export') == 'csv':
        headers = ['Therapist Code', 'Therapist Name', 'Completed Treatments', 'Total Hours Served', 'Attributed Revenue (INR)']
        rows = [
            [
                tp['therapist'].therapist_code,
                tp['therapist'].full_name,
                tp['completed_count'],
                tp['hours_served'],
                float(tp['revenue'])
            ]
            for tp in therapists_perf
        ]
        return export_queryset_to_csv(f"therapist_performance_{start_date}_{end_date}", headers, rows)

    context = {
        'therapists_perf': therapists_perf,
        'start_date': start_date,
        'end_date': end_date,
        'period': period,
    }
    return render(request, 'reports/therapist_report.html', context)


@admin_required
def customer_report_view(request):
    """Customer acquisition, frequency, and lifetime spend analysis."""
    start_date, end_date, period = get_date_range_from_request(request)

    # Customers with their appointment count and total spent
    customers_qs = (
        Customer.objects.filter(is_active=True)
        .annotate(
            total_bookings=Count('appointments', filter=Q(appointments__appointment_date__range=[start_date, end_date])),
            period_spend=Sum('invoices__grand_total', filter=Q(invoices__invoice_date__range=[start_date, end_date])),
            last_booking_date=Max('appointments__appointment_date')
        )
        .order_by('-period_spend')
    )

    if request.GET.get('export') == 'csv':
        headers = ['Customer Code', 'Name', 'Phone', 'Email', 'Bookings in Period', 'Period Spend (INR)', 'Last Booking']
        rows = [
            [
                c.customer_code,
                c.full_name,
                c.phone,
                c.email or '',
                c.total_bookings,
                float(c.period_spend or Decimal('0.00')),
                c.last_booking_date.strftime('%Y-%m-%d') if c.last_booking_date else 'Never'
            ]
            for c in customers_qs
        ]
        return export_queryset_to_csv(f"customer_analytics_{start_date}_{end_date}", headers, rows)

    context = {
        'customers': customers_qs[:50],  # Top 50 in period
        'total_clients': Customer.objects.filter(is_active=True).count(),
        'start_date': start_date,
        'end_date': end_date,
        'period': period,
    }
    return render(request, 'reports/customer_report.html', context)
