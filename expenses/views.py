from datetime import datetime
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Sum, Q, Count
from django.utils import timezone
from accounts.decorators import staff_or_admin_required, admin_required
from .models import Expense, ExpenseCategory, ExpensePaymentMethod
from .forms import ExpenseForm


@staff_or_admin_required
def expense_list_view(request):
    """List, filter, and review all operating spa expenses."""
    expenses_qs = Expense.objects.select_related('created_by').order_by('-expense_date', '-created_at', '-id')

    # Filters
    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    payment_method = request.GET.get('payment_method', '').strip()
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()

    if q:
        expenses_qs = expenses_qs.filter(
            Q(expense_code__icontains=q) |
            Q(title__icontains=q) |
            Q(vendor_or_payee__icontains=q) |
            Q(reference_number__icontains=q)
        )

    if category:
        expenses_qs = expenses_qs.filter(category=category)

    if payment_method:
        expenses_qs = expenses_qs.filter(payment_method=payment_method)

    if start_date:
        try:
            d_start = datetime.strptime(start_date, '%Y-%m-%d').date()
            expenses_qs = expenses_qs.filter(expense_date__gte=d_start)
        except ValueError:
            pass

    if end_date:
        try:
            d_end = datetime.strptime(end_date, '%Y-%m-%d').date()
            expenses_qs = expenses_qs.filter(expense_date__lte=d_end)
        except ValueError:
            pass

    # Aggregates
    total_amount = expenses_qs.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    total_count = expenses_qs.count()

    today = timezone.localdate()
    month_start = today.replace(day=1)
    monthly_amount = Expense.objects.filter(
        expense_date__gte=month_start, expense_date__lte=today
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    # Category breakdown for quick insights
    category_breakdown = (
        expenses_qs.values('category')
        .annotate(cat_total=Sum('amount'), cat_count=Count('id'))
        .order_by('-cat_total')
    )

    context = {
        'expenses': expenses_qs,
        'total_amount': total_amount,
        'total_count': total_count,
        'monthly_amount': monthly_amount,
        'category_breakdown': category_breakdown,
        'categories': ExpenseCategory.choices,
        'payment_methods': ExpensePaymentMethod.choices,
        'filter_q': q,
        'filter_category': category,
        'filter_method': payment_method,
        'filter_start': start_date,
        'filter_end': end_date,
    }
    return render(request, 'expenses/expense_list.html', context)


@staff_or_admin_required
def expense_create_view(request):
    """Log an operating or maintenance expense."""
    if request.method == 'POST':
        form = ExpenseForm(request.POST, request.FILES)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.created_by = request.user
            expense.save()
            messages.success(request, f"Expense #{expense.expense_code} for '{expense.title}' recorded successfully.")
            return redirect('expenses:list')
    else:
        form = ExpenseForm(initial={'expense_date': timezone.localdate()})

    return render(request, 'expenses/expense_form.html', {'form': form, 'title': 'Record New Expense'})


@staff_or_admin_required
def expense_detail_view(request, pk):
    """View detailed breakdown of an expense voucher."""
    expense = get_object_or_404(Expense.objects.select_related('created_by'), pk=pk)
    return render(request, 'expenses/expense_detail.html', {'expense': expense})


@staff_or_admin_required
def expense_edit_view(request, pk):
    """Edit an existing expense record."""
    expense = get_object_or_404(Expense, pk=pk)
    if request.method == 'POST':
        form = ExpenseForm(request.POST, request.FILES, instance=expense)
        if form.is_valid():
            form.save()
            messages.success(request, f"Expense #{expense.expense_code} updated successfully.")
            return redirect('expenses:detail', pk=expense.pk)
    else:
        form = ExpenseForm(instance=expense)

    return render(request, 'expenses/expense_form.html', {'form': form, 'title': f'Edit Expense #{expense.expense_code}', 'expense': expense})


@admin_required
def expense_delete_view(request, pk):
    """Delete an expense record (Admin only)."""
    expense = get_object_or_404(Expense, pk=pk)
    if request.method == 'POST':
        code = expense.expense_code
        expense.delete()
        messages.success(request, f"Expense #{code} has been deleted.")
        return redirect('expenses:list')
    return render(request, 'expenses/expense_confirm_delete.html', {'expense': expense})
