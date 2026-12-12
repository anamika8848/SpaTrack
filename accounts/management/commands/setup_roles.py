import os
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User, Group
from accounts.models import Profile, Role


class Command(BaseCommand):
    help = 'Seeds initial user roles, groups, and default demo users for SpaTrack.'

    def handle(self, *args, **options):
        self.stdout.write("Setting up SpaTrack groups and roles...")

        # 1. Ensure Django Auth Groups exist
        groups = {
            Role.ADMIN: 'Spa Admin Group',
            Role.STAFF: 'Spa Staff Group',
            Role.THERAPIST: 'Spa Therapist Group',
            Role.CUSTOMER: 'Spa Customer Group',
        }
        for role_key, group_name in groups.items():
            group, created = Group.objects.get_or_create(name=group_name)
            if created:
                self.stdout.write(f"Created Group: {group_name}")

        # 2. Create Default Users for each role
        users_to_seed = [
            {
                'username': 'admin',
                'email': 'admin@spatrack.com',
                'password': 'admin123',
                'first_name': 'Eleanor',
                'last_name': 'Vance',
                'role': Role.ADMIN,
                'phone': '+91 98000 00001',
                'is_staff': True,
                'is_superuser': True,
            },
            {
                'username': 'staff1',
                'email': 'staff1@spatrack.com',
                'password': 'staff123',
                'first_name': 'Sarah',
                'last_name': 'Jenkins',
                'role': Role.STAFF,
                'phone': '+91 98000 00002',
                'is_staff': True,
                'is_superuser': False,
            },
            {
                'username': 'therapist1',
                'email': 'therapist1@spatrack.com',
                'password': 'therapist123',
                'first_name': 'Aarav',
                'last_name': 'Sharma',
                'role': Role.THERAPIST,
                'phone': '+91 98000 00003',
                'is_staff': False,
                'is_superuser': False,
            },
            {
                'username': 'customer1',
                'email': 'customer1@spatrack.com',
                'password': 'customer123',
                'first_name': 'Maya',
                'last_name': 'Patel',
                'role': Role.CUSTOMER,
                'phone': '+91 98000 00004',
                'is_staff': False,
                'is_superuser': False,
            },
        ]

        for udata in users_to_seed:
            user, created = User.objects.get_or_create(
                username=udata['username'],
                defaults={
                    'email': udata['email'],
                    'first_name': udata['first_name'],
                    'last_name': udata['last_name'],
                    'is_staff': udata['is_staff'],
                    'is_superuser': udata['is_superuser'],
                }
            )
            user.set_password(udata['password'])
            user.first_name = udata['first_name']
            user.last_name = udata['last_name']
            user.email = udata['email']
            user.is_staff = udata['is_staff']
            user.is_superuser = udata['superuser'] if 'superuser' in udata else udata['is_superuser']
            user.save()

            # Assign Group
            grp_name = groups[udata['role']]
            group = Group.objects.get(name=grp_name)
            user.groups.add(group)

            # Update Profile
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = udata['role']
            profile.phone = udata['phone']
            profile.is_active_status = True
            profile.save()

            status_str = "Created" if created else "Updated"
            self.stdout.write(self.style.SUCCESS(
                f"{status_str} User: {user.username} | Role: {profile.get_role_display()} | Password: {udata['password']}"
            ))

        self.stdout.write(self.style.SUCCESS("Phase 1 initialization complete!"))
