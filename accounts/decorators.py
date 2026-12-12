from functools import wraps
from urllib.parse import urlencode
from django.shortcuts import redirect
from django.urls import reverse
from django.contrib import messages
from .models import Role


def role_required(allowed_roles):
    """
    Decorator to restrict view access to specific roles.
    allowed_roles: list or tuple of Role choices e.g. [Role.ADMIN, Role.STAFF]
    """
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                messages.warning(request, "Please log in to access this page.")
                target_path = request.get_full_path()
                login_url = reverse('accounts:login') + f"?{urlencode({'next': target_path})}"
                return redirect(login_url)
            
            # Superusers always have admin privileges
            if request.user.is_superuser and Role.ADMIN in allowed_roles:
                return view_func(request, *args, **kwargs)
            
            profile = getattr(request.user, 'profile', None)
            if not profile or profile.role not in allowed_roles:
                messages.error(request, "You do not have permission to access that area.")
                return redirect('accounts:role_redirect')
            
            return view_func(request, *args, **kwargs)
        return _wrapped_view
    return decorator


def admin_required(view_func):
    return role_required([Role.ADMIN])(view_func)


def staff_or_admin_required(view_func):
    return role_required([Role.ADMIN, Role.STAFF])(view_func)


def therapist_required(view_func):
    return role_required([Role.THERAPIST])(view_func)


def customer_required(view_func):
    return role_required([Role.CUSTOMER])(view_func)
