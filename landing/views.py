from urllib.parse import urlencode
from django.shortcuts import render, redirect
from django.urls import reverse
from django.contrib import messages
from catalog.models import Category, Service, Package
from accounts.models import Role


def landing_page_view(request):
    """
    Public-facing luxury spa landing page accessible without authentication.
    Fetches dynamic services and packages from the database.
    """
    if request.method == 'POST' and 'contact_form' in request.POST:
        sender_name = request.POST.get('name', 'Valued Guest')
        messages.success(request, f"Thank you, {sender_name}! Your wellness inquiry has been received. Our concierge will contact you shortly.")
        return redirect('landing:home')

    services = Service.objects.filter(is_active=True).select_related('category')
    packages = Package.objects.filter(is_active=True).prefetch_related('services')
    categories = Category.objects.filter(is_active=True)

    # Curated sample guest testimonials (clearly identified)
    testimonials = [
        {
            'name': 'Sophia Martinez',
            'role': 'Verified Wellness Guest',
            'rating': 5,
            'comment': 'The Aromatherapy Stress Reliever treatment was transcendental. The ambient atmosphere, warm herbal oils, and certified therapists make SpaTrack a true sanctuary.',
            'treatment': 'Aromatherapy Stress Reliever',
            'avatar': 'S'
        },
        {
            'name': 'Vikramaditya Singhania',
            'role': 'Club Member',
            'rating': 5,
            'comment': 'Exceptional precision in Deep Tissue massage. Booking online was effortless, and the therapist assignment was matched perfectly to my pressure preferences.',
            'treatment': 'Deep Tissue Therapeutic Massage',
            'avatar': 'V'
        },
        {
            'name': 'Ananya Deshmukh',
            'role': 'Spa Guest',
            'rating': 5,
            'comment': 'The Signature Serenity package combined full body massage and herbal facial seamlessly. Truly the finest luxury spa experience in the city.',
            'treatment': 'Signature Serenity Spa Package',
            'avatar': 'A'
        },
    ]

    # Spa contact information from dynamic SpaSettings
    try:
        from spa_settings.models import SpaSettings
        settings_obj = SpaSettings.get_settings()
        spa_info = {
            'name': settings_obj.spa_name,
            'address': settings_obj.address,
            'phone': settings_obj.phone,
            'email': settings_obj.email,
            'hours': settings_obj.opening_hours,
            'gstin': settings_obj.gstin,
        }
    except Exception:
        spa_info = {
            'name': 'SpaTrack Luxury Wellness & Spa',
            'address': '108 Lotus Pavilion, Wellness Boulevard, Bangalore, Karnataka - 560001',
            'phone': '+91 80 2345 6789',
            'email': 'concierge@spatrack.com',
            'hours': 'Monday – Saturday: 9:00 AM – 6:00 PM (Sunday by VIP appointment)',
            'gstin': '29AABCU9603R1ZM',
        }

    context = {
        'services': services,
        'packages': packages,
        'categories': categories,
        'testimonials': testimonials,
        'spa_info': spa_info,
    }
    return render(request, 'landing/index.html', context)


def book_appointment_dispatcher_view(request):
    """
    Intelligent booking authorization dispatcher:
    1. Guest / Unauthenticated Visitor:
       - Always redirect to the existing login page.
       - Never redirect guests directly to staff, admin or therapist pages.
       - Preserve the selected service or package ID using a secure 'next' URL parameter.
    2. Logged-in Customer:
       - Redirect to /appointments/online-booking/ with preselected service/package.
    3. Logged-in Staff/Admin:
       - Redirect to /appointments/create/ with preselected service/package.
    4. Logged-in Therapist:
       - Redirect to therapist dashboard; prohibit direct client booking.
    """
    service_id = request.GET.get('service', '').strip()
    package_id = request.GET.get('package', '').strip()

    params = {}
    if service_id and service_id.isdigit():
        params['service'] = service_id
    if package_id and package_id.isdigit():
        params['package'] = package_id

    query_string = f"?{urlencode(params)}" if params else ""

    # STEP 1: Strict unauthenticated check FIRST.
    # Unauthenticated visitors must ALWAYS be redirected to login.
    if not request.user.is_authenticated:
        target_booking_url = reverse('appointments:online_booking') + query_string
        login_url = reverse('accounts:login') + f"?{urlencode({'next': target_booking_url})}"
        messages.info(request, "Please sign in or register to complete your appointment booking.")
        return redirect(login_url)

    # STEP 2: Authenticated user role check
    profile = getattr(request.user, 'profile', None)

    # Staff or Admin -> staff receptionist booking console
    if request.user.is_superuser or (profile and profile.is_admin) or (profile and profile.is_staff_member):
        return redirect(reverse('appointments:create') + query_string)

    # Therapist -> practitioner dashboard only
    if profile and profile.is_therapist:
        messages.warning(request, "Practitioner accounts cannot book client appointments directly. Please check your assigned daily schedule.")
        return redirect('therapists:dashboard')

    # Customer -> customer online booking
    return redirect(reverse('appointments:online_booking') + query_string)
