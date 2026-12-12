from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError
from appointments.models import Appointment, AppointmentStatus
from .models import Invoice, InvoiceItem, Payment, PaymentMethod, PaymentStatus, InvoiceStatus


def generate_sequential_invoice_number(year=None):
    """
    Safely generates next sequential invoice number format:
    INV-2026-0001, INV-2026-0002, etc.
    Executed under atomic transaction with table lock.
    """
    if not year:
        year = timezone.localdate().year

    prefix = f"INV-{year}-"
    last_invoice = Invoice.objects.select_for_update().filter(invoice_number__startswith=prefix).order_by('-invoice_number').first()

    if last_invoice:
        try:
            last_seq = int(last_invoice.invoice_number.split('-')[-1])
            next_seq = last_seq + 1
        except (ValueError, IndexError):
            next_seq = 1
    else:
        next_seq = 1

    return f"{prefix}{next_seq:04d}"


@transaction.atomic
def create_invoice_for_appointment(appointment, user=None, initial_payment_data=None, set_completed=True):
    """
    Generates an official tax invoice from an appointment.
    Freezes all historical prices, taxes, and service descriptions.
    Safely prevents duplicate invoice creation.
    """
    # Check if already invoiced
    if hasattr(appointment, 'invoice') and appointment.invoice:
        raise ValidationError(f"Invoice #{appointment.invoice.invoice_number} already exists for this appointment.")

    year = timezone.localdate().year
    invoice_num = generate_sequential_invoice_number(year)

    customer = appointment.customer

    # Financial snapshots
    subtotal = appointment.subtotal
    discount = appointment.discount
    taxable_amount = max(Decimal('0.00'), subtotal - discount)

    # 18% GST standard divided into CGST 9% and SGST 9%
    cgst_pct = Decimal('9.00')
    sgst_pct = Decimal('9.00')
    cgst_amt = round((taxable_amount * cgst_pct) / Decimal('100.00'), 2)
    sgst_amt = round((taxable_amount * sgst_pct) / Decimal('100.00'), 2)
    total_tax = cgst_amt + sgst_amt

    grand_total = taxable_amount + total_tax
    balance_amount = grand_total

    invoice = Invoice.objects.create(
        invoice_number=invoice_num,
        appointment=appointment,
        customer=customer,
        invoice_date=timezone.localdate(),
        status=InvoiceStatus.FINALIZED,
        payment_status=PaymentStatus.PENDING,
        customer_name=customer.full_name,
        customer_phone=customer.phone,
        customer_email=customer.email,
        subtotal=subtotal,
        discount=discount,
        taxable_amount=taxable_amount,
        tax_percentage=Decimal('18.00'),
        cgst_percentage=cgst_pct,
        sgst_percentage=sgst_pct,
        cgst_amount=cgst_amt,
        sgst_amount=sgst_amt,
        total_tax=total_tax,
        grand_total=grand_total,
        paid_amount=Decimal('0.00'),
        balance_amount=balance_amount,
        created_by=user
    )

    # Create item snapshots
    for item in appointment.items.all():
        srv_name = item.service.name
        t_name = item.therapist.full_name
        item_taxable = max(Decimal('0.00'), item.original_price - item.discount)
        item_tax = round((item_taxable * item.tax_percentage) / Decimal('100.00'), 2)
        item_final = item_taxable + item_tax

        InvoiceItem.objects.create(
            invoice=invoice,
            service_name=srv_name,
            therapist_name=t_name,
            duration_minutes=item.duration_minutes,
            original_price=item.original_price,
            discount=item.discount,
            taxable_price=item_taxable,
            tax_percentage=item.tax_percentage,
            tax_amount=item_tax,
            final_price=item_final
        )

    # Optionally set appointment status to COMPLETED if explicitly requested (e.g. checkout post treatment)
    if set_completed and appointment.status != AppointmentStatus.COMPLETED:
        appointment.status = AppointmentStatus.COMPLETED
        appointment.save(update_fields=['status'])
        appointment.items.all().update(status=AppointmentStatus.COMPLETED)

    # Optional initial payment recorded immediately
    if initial_payment_data and initial_payment_data.get('amount'):
        amt = Decimal(str(initial_payment_data['amount']))
        if amt > Decimal('0.00'):
            record_invoice_payment(
                invoice=invoice,
                amount=amt,
                method=initial_payment_data.get('method', PaymentMethod.CASH),
                ref=initial_payment_data.get('reference', ''),
                user=user,
                notes=initial_payment_data.get('notes', 'Payment upon invoice creation')
            )

    return invoice


@transaction.atomic
def record_invoice_payment(invoice, amount, method=PaymentMethod.CASH, ref=None, user=None, notes=None):
    """Records full or partial payment against an invoice."""
    amount = Decimal(str(amount))
    if amount <= Decimal('0.00'):
        raise ValidationError("Payment amount must be greater than zero.")

    if amount > invoice.balance_amount:
        raise ValidationError(f"Payment amount (₹{amount}) cannot exceed current outstanding balance (₹{invoice.balance_amount}).")

    payment = Payment.objects.create(
        invoice=invoice,
        payment_date=timezone.now(),
        amount=amount,
        payment_method=method,
        transaction_reference=ref,
        notes=notes,
        received_by=user
    )
    return payment
