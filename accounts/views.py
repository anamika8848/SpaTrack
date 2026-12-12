from urllib.parse import urlparse
from django.shortcuts import render, redirect
from django.urls import reverse, reverse_lazy
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from .models import Profile, Role
from .forms import LoginForm, CustomerRegistrationForm, UserProfileUpdateForm


def get_dashboard_url_for_user(user):
    """Determine the appropriate destination URL based on user role."""
    if not user.is_authenticated:
        return reverse('accounts:login')
    
    profile = getattr(user, 'profile', None)
    role = profile.role if profile else (Role.ADMIN if user.is_superuser else Role.CUSTOMER)
    
    if role == Role.ADMIN or user.is_superuser:
        try:
            return reverse('dashboard:admin_dashboard')
        except Exception:
            return reverse('accounts:profile')
    elif role == Role.STAFF:
        try:
            return reverse('dashboard:staff_dashboard')
        except Exception:
            return reverse('accounts:profile')
    elif role == Role.THERAPIST:
        try:
            return reverse('therapists:dashboard')
        except Exception:
            return reverse('accounts:profile')
    else:
        try:
            return reverse('customers:portal')
        except Exception:
            return reverse('accounts:profile')


def get_post_login_redirect_url(user, next_url, request=None):
    """
    Safely determine the redirect destination after user authentication,
    enforcing role boundaries and translating booking requests:
    - Customer:
        * Any booking request (online-booking, create, /book/) -> /appointments/online-booking/
        * Preserves ?service= or ?package= parameters.
        * Staff/Admin/Therapist restricted URLs -> customer portal.
    - Staff / Admin:
        * Any booking request (online-booking, create, /book/) -> /appointments/create/
        * Preserves ?service= or ?package= parameters.
    - Therapist:
        * Cannot create bookings -> /therapists/dashboard/
    """
    if not user.is_authenticated:
        return reverse('accounts:login')

    profile = getattr(user, 'profile', None)
    is_staff_or_admin = user.is_superuser or (profile and (profile.is_admin or profile.is_staff_member))
    is_therapist = bool(profile and profile.is_therapist)
    is_customer = not is_staff_or_admin and not is_therapist

    # Check if next_url is provided and safe
    if next_url:
        allowed_hosts = {request.get_host()} if request else None
        require_https = request.is_secure() if request else False
        if url_has_allowed_host_and_scheme(next_url, allowed_hosts=allowed_hosts, require_https=require_https):
            parsed = urlparse(next_url)
            qs = f"?{parsed.query}" if parsed.query else ""
            path = parsed.path

            # Handle booking flow redirection for all roles
            is_booking_flow = (
                '/appointments/online-booking/' in path
                or '/appointments/create/' in path
                or path.endswith('/book/')
                or path == '/book'
            )

            if is_booking_flow:
                if is_therapist:
                    if request:
                        messages.warning(request, "Practitioner accounts cannot book client appointments directly. Please check your assigned daily schedule.")
                    return reverse('therapists:dashboard')
                elif is_staff_or_admin:
                    return reverse('appointments:create') + qs
                else:  # Customer
                    return reverse('appointments:online_booking') + qs

            # For non-booking flows:
            if is_customer:
                # Disallow customer accessing staff/admin/therapist protected paths
                if any(p in path for p in ['/dashboard/staff/', '/dashboard/admin/', '/therapists/', '/billing/', '/purchases/', '/expenses/', '/reports/', '/settings/']):
                    return reverse('customers:portal')
                return next_url

            if is_therapist:
                if any(p in path for p in ['/dashboard/staff/', '/dashboard/admin/', '/customers/', '/billing/', '/purchases/', '/expenses/', '/reports/', '/settings/']):
                    return reverse('therapists:dashboard')
                return next_url

            return next_url

    # Default fallback to user dashboard or portal
    if is_customer:
        return reverse('customers:portal')
    return get_dashboard_url_for_user(user)


class UserLoginView(View):
    template_name = 'accounts/login.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect(get_dashboard_url_for_user(request.user))
        form = LoginForm()
        next_url = request.GET.get('next', '').strip()
        return render(request, self.template_name, {'form': form, 'next': next_url})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect(get_dashboard_url_for_user(request.user))
        
        form = LoginForm(request.POST)
        next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            user = authenticate(request, username=username, password=password)

            if user is not None:
                if user.is_active:
                    login(request, user)
                    messages.success(request, f"Welcome back, {user.first_name or user.username}!")
                    
                    destination_url = get_post_login_redirect_url(user, next_url, request)
                    return redirect(destination_url)
                else:
                    messages.error(request, "Your account is deactivated. Please contact the spa administrator.")
            else:
                messages.error(request, "Invalid username or password. Please try again.")

        return render(request, self.template_name, {'form': form, 'next': next_url})


class UserLogoutView(View):
    def get(self, request):
        logout(request)
        messages.info(request, "You have been logged out successfully.")
        return redirect('accounts:login')

    def post(self, request):
        return self.get(request)


class CustomerRegisterView(View):
    template_name = 'accounts/register.html'

    def get(self, request):
        if request.user.is_authenticated:
            return redirect(get_dashboard_url_for_user(request.user))
        form = CustomerRegistrationForm()
        next_url = request.GET.get('next', '').strip()
        return render(request, self.template_name, {'form': form, 'next': next_url})

    def post(self, request):
        if request.user.is_authenticated:
            return redirect(get_dashboard_url_for_user(request.user))
        
        form = CustomerRegistrationForm(request.POST)
        next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Account created successfully! Welcome to SpaTrack.")

            # Validate redirect destination using safe post-login resolver
            if next_url:
                destination_url = get_post_login_redirect_url(user, next_url, request)
                return redirect(destination_url)

            # Newly registered customers land directly on the appointment booking page
            return redirect('appointments:online_booking')
        
        return render(request, self.template_name, {'form': form, 'next': next_url})


@login_required
def role_redirect_view(request):
    """Route logged-in user to their respective dashboard."""
    return redirect(get_dashboard_url_for_user(request.user))


@login_required
def user_profile_view(request):
    """View and update profile information."""
    profile = getattr(request.user, 'profile', None)
    if not profile:
        profile = Profile.objects.create(user=request.user)

    if request.method == 'POST':
        form = UserProfileUpdateForm(request.POST, request.FILES, instance=request.user, profile=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile has been updated successfully.")
            return redirect('accounts:profile')
    else:
        form = UserProfileUpdateForm(instance=request.user, profile=profile)

    context = {
        'form': form,
        'profile': profile,
    }
    return render(request, 'accounts/profile.html', context)


@login_required
def change_password_view(request):
    """Change user password."""
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)  # Keep user logged in
            messages.success(request, "Your password was successfully updated!")
            return redirect('accounts:profile')
        else:
            messages.error(request, "Please correct the error below.")
    else:
        form = PasswordChangeForm(request.user)
    
    return render(request, 'accounts/change_password.html', {'form': form})
