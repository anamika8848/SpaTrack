from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import staff_or_admin_required
from appointments.models import Appointment, AppointmentStatus
from appointments.services import is_therapist_available
from .models import Invoice, InvoiceItem, Payment, PaymentMethod, PaymentStatus
from .services import create_invoice_for_appointment, record_invoice_payment
from .pdf_generator import generate_invoice_pdf_response
from .forms import PaymentRecordForm, CardPaymentDemoForm


@staff_or_admin_required
def invoice_list_view(request):
    """List of all generated tax invoices with financial status filters and search."""
    status_filter = request.GET.get('status', '').strip()
    search_q = request.GET.get('q', '').strip()
    date_filter = request.GET.get('date', '').strip()

    invoices = Invoice.objects.select_related('customer', 'appointment').all().order_by('-invoice_date', '-created_at', '-id')

    if status_filter:
        invoices = invoices.filter(payment_status=status_filter)

    if date_filter:
        invoices = invoices.filter(invoice_date=date_filter)

    if search_q:
        invoices = invoices.filter(
            Q(invoice_number__icontains=search_q) |
            Q(customer_name__icontains=search_q) |
            Q(customer_phone__icontains=search_q) |
            Q(appointment__booking_reference__icontains=search_q)
        )

    # Aggregates
    totals = invoices.aggregate(
        total_billed=Sum('grand_total'),
        total_collected=Sum('paid_amount'),
        total_outstanding=Sum('balance_amount')
    )

    context = {
        'invoices': invoices,
        'status_filter': status_filter,
        'date_filter': date_filter,
        'search_q': search_q,
        'status_choices': PaymentStatus.choices,
        'total_billed': totals['total_billed'] or Decimal('0.00'),
        'total_collected': totals['total_collected'] or Decimal('0.00'),
        'total_outstanding': totals['total_outstanding'] or Decimal('0.00'),
    }
    return render(request, 'billing/invoice_list.html', context)


@staff_or_admin_required
def invoice_create_from_appointment_view(request, appointment_id):
    """Generates official tax invoice from a completed or fulfilled appointment."""
    appointment = get_object_or_404(
        Appointment.objects.prefetch_related('items__service', 'items__therapist'),
        pk=appointment_id
    )

    if hasattr(appointment, 'invoice') and appointment.invoice:
        messages.info(request, f"Invoice #{appointment.invoice.invoice_number} already exists.")
        return redirect('billing:invoice_detail', pk=appointment.invoice.pk)

    if request.method == 'POST':
        initial_amt = request.POST.get('initial_amount')
        initial_method = request.POST.get('payment_method', PaymentMethod.CASH)
        initial_ref = request.POST.get('transaction_reference', '')

        initial_payment = None
        if initial_amt:
            try:
                amt_dec = Decimal(initial_amt)
                if amt_dec > Decimal('0.00'):
                    initial_payment = {
                        'amount': amt_dec,
                        'method': initial_method,
                        'reference': initial_ref,
                    }
            except Exception:
                pass

        try:
            invoice = create_invoice_for_appointment(
                appointment=appointment,
                user=request.user,
                initial_payment_data=initial_payment
            )
            messages.success(request, f"Tax Invoice #{invoice.invoice_number} created successfully!")
            return redirect('billing:invoice_detail', pk=invoice.pk)
        except Exception as e:
            messages.error(request, f"Error generating invoice: {str(e)}")
            return redirect('appointments:detail', pk=appointment.pk)

    context = {
        'appointment': appointment,
        'payment_methods': PaymentMethod.choices,
    }
    return render(request, 'billing/invoice_create_confirm.html', context)


@login_required
def invoice_detail_view(request, pk):
    """
    Primary A4 Invoice Preview and Interactive Management:
    - Print A4 Invoice
    - Thermal 80mm Receipt
    - Download PDF
    - Record Payment (partial or full)
    """
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'appointment').prefetch_related('items', 'payments'),
        pk=pk
    )

    # Permission check: clients can only view their own invoices
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_customer and invoice.customer.user != request.user:
        messages.error(request, "Unauthorized to view this invoice.")
        return redirect('customers:portal')

    payment_form = PaymentRecordForm(initial={'amount': invoice.balance_amount})

    context = {
        'invoice': invoice,
        'items': invoice.items.all(),
        'payments': invoice.payments.all(),
        'payment_form': payment_form,
    }
    return render(request, 'billing/invoice_detail.html', context)


@login_required
def invoice_thermal_receipt_view(request, pk):
    """
    Dedicated 80mm Thermal Receipt Layout for POS Receipt Printers:
    - 80mm width / 72mm printable
    - Compact monospace / sans font
    - Direct browser print dialog trigger
    """
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'appointment').prefetch_related('items', 'payments'),
        pk=pk
    )

    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_customer and invoice.customer.user != request.user:
        messages.error(request, "Unauthorized to view receipt.")
        return redirect('customers:portal')

    context = {
        'invoice': invoice,
        'items': invoice.items.all(),
        'payments': invoice.payments.all(),
    }
    return render(request, 'billing/invoice_thermal.html', context)


@login_required
def invoice_download_pdf_view(request, pk):
    """Streams server-side compiled A4 PDF of the invoice."""
    invoice = get_object_or_404(
        Invoice.objects.select_related('customer', 'appointment').prefetch_related('items', 'payments'),
        pk=pk
    )

    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_customer and invoice.customer.user != request.user:
        messages.error(request, "Unauthorized to download this invoice.")
        return redirect('customers:portal')

    return generate_invoice_pdf_response(invoice)


@staff_or_admin_required
@require_POST
def record_payment_view(request, pk):
    """Records full or partial payment against an existing invoice."""
    invoice = get_object_or_404(Invoice, pk=pk)
    form = PaymentRecordForm(request.POST)

    if form.is_valid():
        try:
            payment = record_invoice_payment(
                invoice=invoice,
                amount=form.cleaned_data['amount'],
                method=form.cleaned_data['payment_method'],
                ref=form.cleaned_data.get('transaction_reference', ''),
                user=request.user,
                notes=form.cleaned_data.get('notes', '')
            )
            messages.success(request, f"Payment of ₹{payment.amount:.2f} logged successfully! Receipt: #{payment.receipt_number}")
        except Exception as e:
            messages.error(request, f"Payment error: {str(e)}")
    else:
        errors = [f"{k}: {v[0]}" for k, v in form.errors.items()]
        messages.error(request, f"Invalid payment data: {', '.join(errors)}")

    return redirect('billing:invoice_detail', pk=invoice.pk)


@staff_or_admin_required
def payment_list_view(request):
    """Listing of all collected payments and receipts."""
    payments = Payment.objects.select_related('invoice', 'invoice__customer', 'received_by').all().order_by('-payment_date', '-created_at', '-id')
    context = {
        'payments': payments,
        'total_collected': sum((p.amount for p in payments), Decimal('0.00')),
    }
    return render(request, 'billing/payment_list.html', context)


# ==============================================================================
# Appointment Payment Workflow Views (Card Demo & Cash)
# ==============================================================================

@login_required
def appointment_payment_view(request, appointment_id):
    """
    SpaTrack Luxury Payment Console:
    Displays appointment summary, itemized treatment breakdown,
    and exactly two payment options:
    1. Card Payment (Simulated Academic Demo)
    2. Cash Payment (At Spa)
    """
    appointment = get_object_or_404(
        Appointment.objects.select_related('customer', 'created_by').prefetch_related('items__service', 'items__therapist'),
        pk=appointment_id
    )

    profile = getattr(request.user, 'profile', None)
    is_staff = request.user.is_staff or request.user.is_superuser or (profile and profile.is_staff_or_admin)
    is_owner = (appointment.customer.user == request.user)

    if not is_staff and not is_owner:
        messages.error(request, "You are not authorized to view the payment page for this booking.")
        return redirect('customers:portal')

    if appointment.status == AppointmentStatus.CANCELLED:
        messages.warning(request, f"Appointment #{appointment.booking_reference} has been cancelled.")
        return redirect('customers:portal' if is_owner else 'appointments:detail', pk=appointment.pk)

    if appointment.status in [AppointmentStatus.CONFIRMED, AppointmentStatus.IN_PROGRESS, AppointmentStatus.COMPLETED]:
        messages.info(request, f"Appointment #{appointment.booking_reference} has already been confirmed.")
        if hasattr(appointment, 'invoice') and appointment.invoice:
            return redirect('billing:invoice_detail', pk=appointment.invoice.pk)
        return redirect('customers:portal' if is_owner else 'appointments:detail', pk=appointment.pk)

    # Calculate pricing snapshots for display
    subtotal = appointment.subtotal
    discount = appointment.discount
    taxable_amount = max(Decimal('0.00'), subtotal - discount)
    cgst_amount = round((taxable_amount * Decimal('9.00')) / Decimal('100.00'), 2)
    sgst_amount = round((taxable_amount * Decimal('9.00')) / Decimal('100.00'), 2)
    total_tax = cgst_amount + sgst_amount
    grand_total = taxable_amount + total_tax

    allow_cash = False
    card_form = CardPaymentDemoForm()

    context = {
        'appointment': appointment,
        'customer': appointment.customer,
        'items': appointment.items.all(),
        'subtotal': subtotal,
        'discount': discount,
        'taxable_amount': taxable_amount,
        'cgst_amount': cgst_amount,
        'sgst_amount': sgst_amount,
        'total_tax': total_tax,
        'grand_total': grand_total,
        'is_staff': is_staff,
        'allow_cash': allow_cash,
        'card_form': card_form,
    }
    return render(request, 'billing/payment.html', context)


@login_required
@require_POST
def process_card_demo_payment_view(request, appointment_id):
    """
    Card Payment – Demo Mode (Academic / Project Demonstration).
    Validates user-entered demo card details (Luhn checksum, Expiry date, CVV, Cardholder Name).
    Card credentials are validated strictly in-memory and are NEVER stored in the database.
    Upon successful validation, atomically updates appointment to CONFIRMED,
    generates/finalizes invoice, and logs payment with PaymentMethod.CARD.
    """
    appointment = get_object_or_404(
        Appointment.objects.select_related('customer', 'created_by').prefetch_related('items__service', 'items__therapist'),
        pk=appointment_id
    )

    profile = getattr(request.user, 'profile', None)
    is_staff = request.user.is_staff or request.user.is_superuser or (profile and profile.is_staff_or_admin)
    is_owner = (appointment.customer.user == request.user)

    if not is_staff and not is_owner:
        messages.error(request, "Unauthorized to process payment for this booking.")
        return redirect('customers:portal')

    if appointment.status != AppointmentStatus.PENDING:
        messages.warning(request, f"Appointment #{appointment.booking_reference} is already {appointment.get_status_display().lower()}.")
        if hasattr(appointment, 'invoice') and appointment.invoice:
            return redirect('billing:invoice_detail', pk=appointment.invoice.pk)
        return redirect('customers:portal' if is_owner else 'appointments:detail', pk=appointment.pk)

    # In-memory validation of entered card details (never stored in DB or sessions)
    card_form = CardPaymentDemoForm(request.POST)
    if not card_form.is_valid():
        error_msgs = []
        for field, errors in card_form.errors.items():
            for err in errors:
                error_msgs.append(err)
        messages.error(request, "Card Payment Failed: " + " ".join(error_msgs))
        return redirect('billing:payment', appointment_id=appointment.id)

    # Discard card data immediately after validation
    del card_form

    with transaction.atomic():
        locked_appt = Appointment.objects.select_for_update().get(pk=appointment.pk)

        # Recheck availability for each assigned therapist
        for item in locked_appt.items.all():
            avail, reason = is_therapist_available(
                item.therapist,
                locked_appt.appointment_date,
                item.start_time,
                item.end_time,
                item.service,
                exclude_item_id=item.id
            )
            if not avail:
                messages.error(request, f"Cannot confirm booking: {item.therapist.full_name} is no longer available ({reason}).")
                return redirect('billing:payment', appointment_id=locked_appt.id)

        # Update appointment status to CONFIRMED
        locked_appt.status = AppointmentStatus.CONFIRMED
        time_stamp = timezone.now().strftime('%Y-%m-%d %H:%M')
        locked_appt.notes = f"{locked_appt.notes or ''}\n[{time_stamp}] Simulated Card Payment verified. Status changed to Confirmed.".strip()
        locked_appt.save(update_fields=['status', 'notes', 'updated_at'])
        locked_appt.items.all().update(status=AppointmentStatus.CONFIRMED)

        # Generate or finalize invoice (prevent duplicate)
        if hasattr(locked_appt, 'invoice') and locked_appt.invoice:
            invoice = locked_appt.invoice
        else:
            invoice = create_invoice_for_appointment(locked_appt, user=request.user, set_completed=False)

        # Record payment (Stores ONLY transaction ref, amount, method, status - NEVER card details)
        demo_ref = f"DEMO-CARD-{timezone.now().strftime('%Y%m%d%H%M%S')}-{locked_appt.id}"
        record_invoice_payment(
            invoice=invoice,
            amount=invoice.grand_total,
            method=PaymentMethod.CARD,
            ref=demo_ref,
            user=request.user if is_staff else None,
            notes="Simulated Card Payment (Academic Demo Mode)"
        )

    messages.success(
        request,
        f"Simulated Card Payment of ₹{invoice.grand_total:.2f} (Demo Mode) was successful! "
        f"No real money was transferred. Appointment #{locked_appt.booking_reference} is now Confirmed."
    )
    if is_owner:
        return redirect('customers:portal')
    return redirect('appointments:detail', pk=locked_appt.pk)


@login_required
@require_POST
def select_cash_payment_view(request, appointment_id):
    """
    Cash Payment Selection:
    Separate cash selection step is removed for staff appointments.
    Online bookings must pay via Card only.
    Staff/Admin can record cash directly using 'Mark Cash as Paid' on Appointment Details.
    """
    appointment = get_object_or_404(Appointment, pk=appointment_id)

    profile = getattr(request.user, 'profile', None)
    is_staff = request.user.is_staff or request.user.is_superuser or (profile and profile.is_staff_or_admin)
    is_owner = (appointment.customer.user == request.user)

    if not is_staff and not is_owner:
        messages.error(request, "Unauthorized to select payment method for this booking.")
        return redirect('customers:portal')

    # Backend enforcement: Customer online bookings must pay via Card only
    if appointment.is_online_booking:
        messages.error(request, "Cash payment is not available for online bookings. Please complete simulated card payment.")
        return redirect('billing:payment', appointment_id=appointment.id)

    messages.info(
        request,
        f"Cash payment can be recorded directly using 'Mark Cash as Paid' on the Appointment Details page."
    )
    return redirect('appointments:detail', pk=appointment.pk)


@staff_or_admin_required
@require_POST
def mark_cash_received_view(request, appointment_id):
    """
    Staff / Receptionist confirms receipt of cash for an appointment.
    1. Rechecks therapist availability.
    2. Updates appointment status to Confirmed.
    3. Generates/finalizes invoice.
    4. Logs payment method CASH with staff user and timestamp.
    Protected strictly against customer and therapist access.
    """
    appointment = get_object_or_404(
        Appointment.objects.select_related('customer').prefetch_related('items__service', 'items__therapist'),
        pk=appointment_id
    )

    if appointment.status != AppointmentStatus.PENDING:
        messages.info(request, f"Appointment #{appointment.booking_reference} is already {appointment.get_status_display().lower()}.")
        return redirect('appointments:detail', pk=appointment.pk)

    # Backend enforcement: Online customer bookings must be confirmed via Card payment
    if appointment.is_online_booking:
        messages.error(request, "Cash payment cannot be recorded for online customer bookings. Customer must complete card payment.")
        return redirect('appointments:detail', pk=appointment.pk)

    staff_name = request.user.get_full_name() or request.user.username

    with transaction.atomic():
        locked_appt = Appointment.objects.select_for_update().get(pk=appointment.pk)

        # Recheck availability for each assigned therapist
        for item in locked_appt.items.all():
            avail, reason = is_therapist_available(
                item.therapist,
                locked_appt.appointment_date,
                item.start_time,
                item.end_time,
                item.service,
                exclude_item_id=item.id
            )
            if not avail:
                messages.error(request, f"Cannot record cash: {item.therapist.full_name} is no longer available ({reason}).")
                return redirect('appointments:detail', pk=locked_appt.pk)

        # Update appointment status to CONFIRMED
        locked_appt.status = AppointmentStatus.CONFIRMED
        time_stamp = timezone.now().strftime('%Y-%m-%d %H:%M')
        locked_appt.notes = f"{locked_appt.notes or ''}\n[{time_stamp}] Cash received by {staff_name}. Status changed to Confirmed.".strip()
        locked_appt.save(update_fields=['status', 'notes', 'updated_at'])
        locked_appt.items.all().update(status=AppointmentStatus.CONFIRMED)

        # Generate or finalize invoice (prevent duplicate)
        if hasattr(locked_appt, 'invoice') and locked_appt.invoice:
            invoice = locked_appt.invoice
        else:
            invoice = create_invoice_for_appointment(locked_appt, user=request.user, set_completed=False)

        # Record cash payment
        cash_ref = f"CASH-RECV-{timezone.now().strftime('%Y%m%d%H%M%S')}-{locked_appt.id}"
        record_invoice_payment(
            invoice=invoice,
            amount=invoice.balance_amount or invoice.grand_total,
            method=PaymentMethod.CASH,
            ref=cash_ref,
            user=request.user,
            notes=f"Cash payment collected at spa reception by {staff_name}"
        )

    messages.success(
        request,
        f"Cash payment of ₹{invoice.grand_total:.2f} successfully recorded by {staff_name} on {time_stamp}. "
        f"Appointment #{locked_appt.booking_reference} is now Confirmed!"
    )
    return redirect('appointments:detail', pk=locked_appt.pk)
