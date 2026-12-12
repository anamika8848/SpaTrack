from decimal import Decimal
from django.core.management.base import BaseCommand
from catalog.models import Category, Service, Package
from therapists.models import Therapist
from customers.models import Customer
from accounts.models import Profile, Role


class Command(BaseCommand):
    help = 'Seeds initial spa categories, services, packages, and qualification matrices.'

    def handle(self, *args, **options):
        self.stdout.write("Seeding categories and services...")

        # 1. Categories
        categories_data = [
            {'name': 'Body Massages', 'description': 'Full body therapeutic, relaxing and deep pressure massages.', 'icon': 'bi-heart-pulse'},
            {'name': 'Facial Treatments', 'description': 'Rejuvenating skin, anti-aging and organic herbal facials.', 'icon': 'bi-stars'},
            {'name': 'Ayurvedic Therapies', 'description': 'Ancient wellness, herbal oil treatments and stress relief.', 'icon': 'bi-flower1'},
            {'name': 'Body Scrubs & Wraps', 'description': 'Exfoliating polishes, natural salt scrubs and skin detox.', 'icon': 'bi-droplet'},
            {'name': 'Head & Foot Reflexology', 'description': 'Focused pressure points, scalp relaxation and foot care.', 'icon': 'bi-lightning-charge'},
        ]

        cat_objs = {}
        for cdata in categories_data:
            cat, _ = Category.objects.get_or_create(name=cdata['name'], defaults=cdata)
            cat_objs[cat.name] = cat

        # 2. Services
        services_data = [
            {
                'name': 'Full Body Swedish Massage',
                'category': cat_objs['Body Massages'],
                'description': 'A gentle, flowing full-body massage designed to relax muscles, boost circulation and soothe mental tension.',
                'duration_minutes': 60,
                'original_price': Decimal('1500.00'),
                'offer_price': Decimal('1200.00'),
                'tax_percentage': Decimal('18.00'),
            },
            {
                'name': 'Deep Tissue Therapeutic Massage',
                'category': cat_objs['Body Massages'],
                'description': 'Targeted intense pressure treatment addressing chronic muscle tightness, postural aches and knot release.',
                'duration_minutes': 60,
                'original_price': Decimal('1800.00'),
                'offer_price': Decimal('1500.00'),
                'tax_percentage': Decimal('18.00'),
            },
            {
                'name': 'Aromatherapy Stress Reliever',
                'category': cat_objs['Aromatherapy' if 'Aromatherapy' in cat_objs else 'Body Massages'],
                'description': 'Infused essential oils blended with calming strokes to induce deep sleep, detoxify and restore emotional peace.',
                'duration_minutes': 75,
                'original_price': Decimal('2200.00'),
                'offer_price': Decimal('1800.00'),
                'tax_percentage': Decimal('18.00'),
            },
            {
                'name': 'Rejuvenating Herbal Facial',
                'category': cat_objs['Facial Treatments'],
                'description': 'Deep pore cleansing, herbal steam exfoliation, radiant vitamin mask and soothing facial massage.',
                'duration_minutes': 45,
                'original_price': Decimal('1000.00'),
                'offer_price': Decimal('800.00'),
                'tax_percentage': Decimal('18.00'),
            },
            {
                'name': 'Ayurvedic Shirodhara Head Massage',
                'category': cat_objs['Ayurvedic Therapies'],
                'description': 'Traditional warm herbal oil pour over the forehead combined with an invigorating scalp massage.',
                'duration_minutes': 45,
                'original_price': Decimal('1400.00'),
                'offer_price': Decimal('1100.00'),
                'tax_percentage': Decimal('18.00'),
            },
            {
                'name': 'Foot Reflexology Massage',
                'category': cat_objs['Head & Foot Reflexology'],
                'description': 'Precision acupressure applied to soles and calves to stimulate energy flow and relieve weary feet.',
                'duration_minutes': 30,
                'original_price': Decimal('650.00'),
                'offer_price': Decimal('500.00'),
                'tax_percentage': Decimal('18.00'),
            },
            {
                'name': 'Himalayan Salt Body Scrub',
                'category': cat_objs['Body Scrubs & Wraps'],
                'description': 'Mineral-rich crystal salt exfoliation removing dull cells followed by hydrating botanical lotions.',
                'duration_minutes': 40,
                'original_price': Decimal('1200.00'),
                'offer_price': Decimal('950.00'),
                'tax_percentage': Decimal('18.00'),
            },
        ]

        srv_objs = []
        for sdata in services_data:
            srv, _ = Service.objects.get_or_create(
                name=sdata['name'],
                defaults=sdata
            )
            srv_objs.append(srv)
            self.stdout.write(f"Service: {srv.name} (₹{srv.offer_price})")

        # 3. Packages
        packages_data = [
            {
                'name': 'Signature Serenity Spa Package',
                'description': 'Complete harmony experience featuring Full Body Swedish Massage and Rejuvenating Herbal Facial.',
                'package_price': Decimal('1750.00'),
                'validity_days': 45,
                'services_included': ['Full Body Swedish Massage', 'Rejuvenating Herbal Facial'],
            },
            {
                'name': 'Total Detox & Rebirth Ritual',
                'description': 'Invigorating Himalayan Salt Scrub followed by Aromatherapy Stress Reliever and Foot Reflexology.',
                'package_price': Decimal('2850.00'),
                'validity_days': 60,
                'services_included': ['Himalayan Salt Body Scrub', 'Aromatherapy Stress Reliever', 'Foot Reflexology Massage'],
            },
        ]

        for pdata in packages_data:
            inc_names = pdata.pop('services_included')
            pkg, _ = Package.objects.get_or_create(name=pdata['name'], defaults=pdata)
            matching_services = Service.objects.filter(name__in=inc_names)
            pkg.services.set(matching_services)
            pkg.save()
            self.stdout.write(f"Package: {pkg.name} (₹{pkg.package_price})")

        # 4. Ensure Therapist record exists and qualify for all services
        for t_profile in Profile.objects.filter(role=Role.THERAPIST):
            therapist, _ = Therapist.objects.get_or_create(
                user=t_profile.user,
                defaults={
                    'phone': t_profile.phone or '+91 98000 00003',
                    'experience_years': 4,
                    'specialization': 'Swedish, Deep Tissue & Aromatherapy Specialist',
                    'working_days': 'MON,TUE,WED,THU,FRI,SAT',
                }
            )
            therapist.qualified_services.set(srv_objs)
            therapist.save()
            self.stdout.write(f"Qualified Therapist: {therapist.full_name} for {len(srv_objs)} services")

        # 5. Ensure existing customer records are synced
        for c_profile in Profile.objects.filter(role=Role.CUSTOMER):
            cust, _ = Customer.objects.get_or_create(
                user=c_profile.user,
                defaults={
                    'first_name': c_profile.user.first_name or c_profile.user.username,
                    'last_name': c_profile.user.last_name or '',
                    'phone': c_profile.phone or '+91 98000 00004',
                    'email': c_profile.user.email,
                }
            )
            self.stdout.write(f"Synced Customer: {cust.full_name} ({cust.customer_code})")

        self.stdout.write(self.style.SUCCESS("Phase 3 seed completed successfully!"))
