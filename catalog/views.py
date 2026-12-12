from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from accounts.decorators import admin_required
from .models import Category, Service, Package
from .forms import CategoryForm, ServiceForm, PackageForm


@login_required
def service_list_view(request):
    """
    Catalog of all spa treatments and wellness services.
    Displays services in cards with duration, original price, discounted price, and description.
    """
    category_id = request.GET.get('category', '').strip()
    query = request.GET.get('q', '').strip()

    services = Service.objects.select_related('category').all()
    categories = Category.objects.filter(is_active=True)

    # Customers only see active services
    profile = getattr(request.user, 'profile', None)
    if profile and profile.is_customer:
        services = services.filter(is_active=True)

    if category_id:
        services = services.filter(category_id=category_id)

    if query:
        services = services.filter(
            Q(name__icontains=query) |
            Q(description__icontains=query) |
            Q(category__name__icontains=query)
        )

    context = {
        'services': services,
        'categories': categories,
        'selected_category': category_id,
        'query': query,
        'is_admin': profile.is_admin if profile else request.user.is_superuser,
    }
    return render(request, 'catalog/service_list.html', context)


@admin_required
def service_create_view(request):
    """Admin creates a new spa treatment/service."""
    if request.method == 'POST':
        form = ServiceForm(request.POST, request.FILES)
        if form.is_valid():
            service = form.save()
            messages.success(request, f"Service '{service.name}' created successfully!")
            return redirect('catalog:service_list')
    else:
        form = ServiceForm()

    return render(request, 'catalog/service_form.html', {'form': form, 'title': 'Add New Spa Service'})


@admin_required
def service_edit_view(request, pk):
    """Admin edits an existing spa service."""
    service = get_object_or_404(Service, pk=pk)
    if request.method == 'POST':
        form = ServiceForm(request.POST, request.FILES, instance=service)
        if form.is_valid():
            service = form.save()
            messages.success(request, f"Service '{service.name}' updated successfully!")
            return redirect('catalog:service_list')
    else:
        form = ServiceForm(instance=service)

    return render(request, 'catalog/service_form.html', {
        'form': form,
        'service': service,
        'title': f'Edit Service: {service.name}'
    })


@admin_required
def service_toggle_view(request, pk):
    """Toggle active status of a service."""
    service = get_object_or_404(Service, pk=pk)
    service.is_active = not service.is_active
    service.save()
    status_str = "activated" if service.is_active else "deactivated"
    messages.info(request, f"Service '{service.name}' {status_str}.")
    return redirect('catalog:service_list')


@admin_required
def category_list_view(request):
    """Manage service categories."""
    categories = Category.objects.all()
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            cat = form.save()
            messages.success(request, f"Category '{cat.name}' added successfully!")
            return redirect('catalog:category_list')
    else:
        form = CategoryForm()

    return render(request, 'catalog/category_list.html', {
        'categories': categories,
        'form': form,
    })


@login_required
def package_list_view(request):
    """Catalog of multi-service spa packages."""
    profile = getattr(request.user, 'profile', None)
    is_admin = profile.is_admin if profile else request.user.is_superuser

    packages = Package.objects.prefetch_related('services').all()
    if profile and profile.is_customer:
        packages = packages.filter(is_active=True)

    context = {
        'packages': packages,
        'is_admin': is_admin,
    }
    return render(request, 'catalog/package_list.html', context)


@admin_required
def package_create_view(request):
    """Admin creates a new multi-service package."""
    if request.method == 'POST':
        form = PackageForm(request.POST, request.FILES)
        if form.is_valid():
            package = form.save()
            messages.success(request, f"Package '{package.name}' created successfully!")
            return redirect('catalog:package_list')
    else:
        form = PackageForm()

    return render(request, 'catalog/package_form.html', {'form': form, 'title': 'Create New Spa Package'})


@admin_required
def package_edit_view(request, pk):
    """Admin edits a package."""
    package = get_object_or_404(Package, pk=pk)
    if request.method == 'POST':
        form = PackageForm(request.POST, request.FILES, instance=package)
        if form.is_valid():
            package = form.save()
            messages.success(request, f"Package '{package.name}' updated successfully!")
            return redirect('catalog:package_list')
    else:
        form = PackageForm(instance=package)

    return render(request, 'catalog/package_form.html', {
        'form': form,
        'package': package,
        'title': f'Edit Package: {package.name}'
    })


@admin_required
def package_toggle_view(request, pk):
    """Toggle active status of a package."""
    package = get_object_or_404(Package, pk=pk)
    package.is_active = not package.is_active
    package.save()
    status_str = "activated" if package.is_active else "deactivated"
    messages.info(request, f"Package '{package.name}' {status_str}.")
    return redirect('catalog:package_list')
