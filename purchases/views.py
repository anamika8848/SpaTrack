from datetime import datetime, date
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Sum, Q
from django.utils import timezone
from accounts.decorators import staff_or_admin_required, admin_required
from .models import Supplier, Purchase, PurchaseCategory, PurchasePaymentStatus
from .forms import SupplierForm, PurchaseForm


@staff_or_admin_required
def purchase_list_view(request):
    """List, filter, and review all product purchases and procurement records."""
    purchases_qs = Purchase.objects.select_related('supplier', 'created_by').order_by('-purchase_date', '-created_at', '-id')

    # Filters
    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    supplier_id = request.GET.get('supplier', '').strip()
    status = request.GET.get('status', '').strip()
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    if q:
        purchases_qs = purchases_qs.filter(
            Q(purchase_code__icontains=q) |
            Q(product_name__icontains=q) |
            Q(supplier__name__icontains=q) |
            Q(supplier_invoice_number__icontains=q)
        )

    if category:
        purchases_qs = purchases_qs.filter(category=category)

    if supplier_id:
        purchases_qs = purchases_qs.filter(supplier_id=supplier_id)

    if status:
        purchases_qs = purchases_qs.filter(payment_status=status)

    if start_date:
        try:
            d_start = datetime.strptime(start_date, '%Y-%m-%d').date()
            purchases_qs = purchases_qs.filter(purchase_date__gte=d_start)
        except ValueError:
            pass

    if end_date:
        try:
            d_end = datetime.strptime(end_date, '%Y-%m-%d').date()
            purchases_qs = purchases_qs.filter(purchase_date__lte=d_end)
        except ValueError:
            pass

    # Aggregates
    total_spent = purchases_qs.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
    total_count = purchases_qs.count()

    today = timezone.localdate()
    month_start = today.replace(day=1)
    monthly_spent = Purchase.objects.filter(
        purchase_date__gte=month_start, purchase_date__lte=today
    ).aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')

    suppliers = Supplier.objects.filter(is_active=True)

    context = {
        'purchases': purchases_qs,
        'total_spent': total_spent,
        'total_count': total_count,
        'monthly_spent': monthly_spent,
        'suppliers': suppliers,
        'categories': PurchaseCategory.choices,
        'statuses': PurchasePaymentStatus.choices,
        'filter_q': q,
        'filter_category': category,
        'filter_supplier': supplier_id,
        'filter_status': status,
        'filter_start': start_date,
        'filter_end': end_date,
    }
    return render(request, 'purchases/purchase_list.html', context)


@staff_or_admin_required
def purchase_create_view(request):
    """Log a new stock/supplies purchase."""
    if request.method == 'POST':
        form = PurchaseForm(request.POST, request.FILES)
        if form.is_valid():
            purchase = form.save(commit=False)
            purchase.created_by = request.user
            purchase.save()
            messages.success(request, f"Purchase record #{purchase.purchase_code} for '{purchase.product_name}' logged successfully.")
            return redirect('purchases:list')
    else:
        form = PurchaseForm(initial={'purchase_date': timezone.localdate()})

    return render(request, 'purchases/purchase_form.html', {'form': form, 'title': 'Record New Purchase'})


@staff_or_admin_required
def purchase_detail_view(request, pk):
    """View purchase details, costs, and attached invoices."""
    purchase = get_object_or_404(Purchase.objects.select_related('supplier', 'created_by'), pk=pk)
    return render(request, 'purchases/purchase_detail.html', {'purchase': purchase})


@staff_or_admin_required
def purchase_edit_view(request, pk):
    """Edit an existing purchase record."""
    purchase = get_object_or_404(Purchase, pk=pk)
    if request.method == 'POST':
        form = PurchaseForm(request.POST, request.FILES, instance=purchase)
        if form.is_valid():
            form.save()
            messages.success(request, f"Purchase record #{purchase.purchase_code} updated successfully.")
            return redirect('purchases:detail', pk=purchase.pk)
    else:
        form = PurchaseForm(instance=purchase)

    return render(request, 'purchases/purchase_form.html', {'form': form, 'title': f'Edit Purchase #{purchase.purchase_code}', 'purchase': purchase})


@admin_required
def purchase_delete_view(request, pk):
    """Delete a purchase record (Admin only)."""
    purchase = get_object_or_404(Purchase, pk=pk)
    if request.method == 'POST':
        code = purchase.purchase_code
        purchase.delete()
        messages.success(request, f"Purchase #{code} has been deleted.")
        return redirect('purchases:list')
    return render(request, 'purchases/purchase_confirm_delete.html', {'purchase': purchase})


# Supplier Management Views
@staff_or_admin_required
def supplier_list_view(request):
    """List and manage product suppliers and vendors."""
    suppliers = Supplier.objects.annotate(total_orders=Sum('purchases__total_amount')).order_by('name')
    return render(request, 'purchases/supplier_list.html', {'suppliers': suppliers})


@staff_or_admin_required
def supplier_create_view(request):
    """Register a new vendor/supplier."""
    if request.method == 'POST':
        form = SupplierForm(request.POST)
        if form.is_valid():
            supplier = form.save()
            messages.success(request, f"Supplier '{supplier.name}' registered successfully.")
            return redirect('purchases:supplier_list')
    else:
        form = SupplierForm()
    return render(request, 'purchases/supplier_form.html', {'form': form, 'title': 'Register New Supplier'})


@staff_or_admin_required
def supplier_edit_view(request, pk):
    """Update supplier details."""
    supplier = get_object_or_404(Supplier, pk=pk)
    if request.method == 'POST':
        form = SupplierForm(request.POST, instance=supplier)
        if form.is_valid():
            form.save()
            messages.success(request, f"Supplier '{supplier.name}' updated successfully.")
            return redirect('purchases:supplier_list')
    else:
        form = SupplierForm(instance=supplier)
    return render(request, 'purchases/supplier_form.html', {'form': form, 'title': f'Edit Supplier: {supplier.name}', 'supplier': supplier})
