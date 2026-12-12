from django.shortcuts import render, redirect
from django.contrib import messages
from accounts.decorators import admin_required
from .models import SpaSettings
from .forms import SpaSettingsForm


@admin_required
def spa_settings_view(request):
    """Admin configuration console for global spa business settings."""
    settings_obj = SpaSettings.get_settings()

    if request.method == 'POST':
        form = SpaSettingsForm(request.POST, request.FILES, instance=settings_obj)
        if form.is_valid():
            form.save()
            messages.success(request, "Global spa settings have been updated successfully.")
            return redirect('spa_settings:manage')
        else:
            messages.error(request, "Please correct the errors indicated below.")
    else:
        form = SpaSettingsForm(instance=settings_obj)

    context = {
        'form': form,
        'settings_obj': settings_obj,
    }
    return render(request, 'spa_settings/settings_form.html', context)
