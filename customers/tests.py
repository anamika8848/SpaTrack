from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from accounts.models import Role
from customers.models import Customer, CustomerStatus


class CustomerManagementTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff_user = User.objects.create_user(username='staffmember', password='pwd')
        self.staff_user.profile.role = Role.STAFF
        self.staff_user.profile.save()

    def test_customer_code_generation(self):
        c1 = Customer.objects.create(
            first_name='Ananya',
            last_name='Iyer',
            phone='+91 99999 00001'
        )
        self.assertTrue(c1.customer_code.startswith('CUST-'))
        self.assertEqual(c1.full_name, 'Ananya Iyer')

    def test_customer_creation_via_view(self):
        self.client.force_login(self.staff_user)
        response = self.client.post(reverse('customers:create'), {
            'first_name': 'Rohan',
            'last_name': 'Mehta',
            'phone': '+91 99999 00002',
            'email': 'rohan@example.com',
            'gender': 'M',
            'status': CustomerStatus.ACTIVE,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Customer.objects.filter(phone='+91 99999 00002').exists())

    def test_duplicate_phone_prevention(self):
        Customer.objects.create(first_name='Existing', phone='+91 88888 88888')
        self.client.force_login(self.staff_user)
        response = self.client.post(reverse('customers:create'), {
            'first_name': 'Duplicate',
            'phone': '+91 88888 88888',
            'status': CustomerStatus.ACTIVE,
        })
        # Should stay on page and show error
        self.assertEqual(response.status_code, 200)
        form = response.context['form']
        self.assertIn('phone', form.errors)
        self.assertIn("A client with this phone number is already registered.", form.errors['phone'])

    def test_walk_in_customer_creation_has_no_user(self):
        """Staff creating a walk-in customer saves Customer normally without creating User/Profile."""
        self.client.force_login(self.staff_user)
        response = self.client.post(reverse('customers:create'), {
            'first_name': 'Aarav',
            'last_name': 'Patel',
            'phone': '+91 99887 11223',
            'email': 'aarav.patel@example.com',
            'gender': 'M',
            'status': CustomerStatus.ACTIVE,
        }, follow=True)
        self.assertEqual(response.status_code, 200)

        customer = Customer.objects.get(phone='+91 99887 11223')
        self.assertIsNone(customer.user)
        self.assertTrue(customer.customer_code.startswith('CUST-'))
        # Flash message confirms registration without leaking passwords
        messages = list(response.context['messages'])
        self.assertTrue(any('registered successfully' in str(m) for m in messages))
        self.assertFalse(any('Initial Password' in str(m) for m in messages))

    def test_quick_customer_creation_has_no_user(self):
        """QuickCustomerForm used during appointment booking does not create a User."""
        from appointments.forms import QuickCustomerForm
        form = QuickCustomerForm(data={
            'first_name': 'Meera',
            'last_name': 'Iyer',
            'phone': '+91 99887 33445',
            'email': 'meera.iyer@example.com',
        })
        self.assertTrue(form.is_valid())
        cust = form.save()
        self.assertIsNone(cust.user)
        self.assertTrue(cust.customer_code.startswith('CUST-'))

    def test_customer_ui_shows_no_portal_account_and_create_action(self):
        """Customer list and detail views render 'No Portal Account' and 'Create Portal Account'."""
        self.client.force_login(self.staff_user)
        customer = Customer.objects.create(
            first_name='Dev',
            last_name='Kapoor',
            phone='+91 92222 00001',
            status=CustomerStatus.ACTIVE
        )

        # List view
        list_resp = self.client.get(reverse('customers:list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'No Portal Account')
        self.assertContains(list_resp, 'Create Portal Account')

        # Detail view
        detail_resp = self.client.get(reverse('customers:detail', kwargs={'pk': customer.pk}))
        self.assertEqual(detail_resp.status_code, 200)
        self.assertContains(detail_resp, 'No Portal Account')
        self.assertContains(detail_resp, 'Create Portal Account')

    def test_generate_portal_account_creates_and_links_user(self):
        """Staff clicking Create Portal Account creates User + Profile and prevents duplicates."""
        customer = Customer.objects.create(
            first_name='Rahul',
            last_name='Sharma',
            phone='+91 91111 00001',
            status=CustomerStatus.ACTIVE
        )
        self.assertIsNone(customer.user)

        self.client.force_login(self.staff_user)
        # Step 1: Click Create Portal Account
        resp = self.client.post(reverse('customers:generate_account', kwargs={'pk': customer.pk}), follow=True)
        self.assertEqual(resp.status_code, 200)

        customer.refresh_from_db()
        self.assertIsNotNone(customer.user)
        self.assertEqual(customer.user.username, 'rahulsharma')
        self.assertEqual(customer.user.profile.role, Role.CUSTOMER)
        self.assertTrue(customer.user.check_password('rahulsharma123'))
        self.assertTrue(customer.user.is_active)

        # Flash message informs staff of the generated credentials
        messages = [str(m) for m in resp.context['messages']]
        self.assertTrue(any('rahulsharma' in m and 'rahulsharma123' in m for m in messages))

        # Step 2: Clicking Create Portal Account again does not duplicate
        resp2 = self.client.post(reverse('customers:generate_account', kwargs={'pk': customer.pk}), follow=True)
        self.assertEqual(resp2.status_code, 200)
        self.assertEqual(User.objects.filter(username='rahulsharma').count(), 1)

    def test_username_collision_handling_on_generate(self):
        """Sequential numeric suffixes are added on username collisions when generating accounts."""
        self.client.force_login(self.staff_user)
        c1 = Customer.objects.create(first_name='Rahul', last_name='Sharma', phone='+91 91111 00002')
        c2 = Customer.objects.create(first_name='Rahul', last_name='Sharma', phone='+91 91111 00003')

        self.client.post(reverse('customers:generate_account', kwargs={'pk': c1.pk}))
        c1.refresh_from_db()
        self.assertEqual(c1.user.username, 'rahulsharma')

        self.client.post(reverse('customers:generate_account', kwargs={'pk': c2.pk}))
        c2.refresh_from_db()
        self.assertEqual(c2.user.username, 'rahulsharma1')
        self.assertTrue(c2.user.check_password('rahulsharma1123'))

    def test_editing_walk_in_customer_does_not_create_user(self):
        """Editing customer details for a customer without an account does not create a User."""
        self.client.force_login(self.staff_user)
        customer = Customer.objects.create(
            first_name='Sneha',
            last_name='Nair',
            phone='+91 93333 00001',
            status=CustomerStatus.ACTIVE
        )
        self.assertIsNone(customer.user)

        response = self.client.post(reverse('customers:edit', kwargs={'pk': customer.pk}), {
            'first_name': 'Sneha',
            'last_name': 'Menon',
            'phone': '+91 93333 00001',
            'status': CustomerStatus.ACTIVE,
        })
        self.assertEqual(response.status_code, 302)
        customer.refresh_from_db()
        self.assertEqual(customer.last_name, 'Menon')
        self.assertIsNone(customer.user)

    def test_editing_linked_customer_syncs_user_and_profile(self):
        """Editing customer details for a linked customer synchronizes User and Profile."""
        self.client.force_login(self.staff_user)
        customer = Customer.objects.create(
            first_name='Karan',
            last_name='Verma',
            phone='+91 94444 00001',
            status=CustomerStatus.ACTIVE
        )
        self.client.post(reverse('customers:generate_account', kwargs={'pk': customer.pk}))
        customer.refresh_from_db()
        self.assertIsNotNone(customer.user)

        # Edit name and email
        self.client.post(reverse('customers:edit', kwargs={'pk': customer.pk}), {
            'first_name': 'Karan',
            'last_name': 'Sharma',
            'phone': '+91 94444 00001',
            'email': 'karan.sharma@example.com',
            'status': CustomerStatus.ACTIVE,
        })
        customer.refresh_from_db()
        customer.user.refresh_from_db()
        self.assertEqual(customer.user.last_name, 'Sharma')
        self.assertEqual(customer.user.email, 'karan.sharma@example.com')

    def test_toggle_customer_status_syncs_user(self):
        """Deactivating/reactivating customer synchronizes user.is_active."""
        self.client.force_login(self.staff_user)
        customer = Customer.objects.create(
            first_name='Tarun',
            last_name='Verma',
            phone='+91 95555 00001',
            status=CustomerStatus.ACTIVE
        )
        self.client.post(reverse('customers:generate_account', kwargs={'pk': customer.pk}))
        customer.refresh_from_db()
        self.assertTrue(customer.user.is_active)

        # Deactivate
        self.client.get(reverse('customers:toggle_status', kwargs={'pk': customer.pk}))
        customer.refresh_from_db()
        self.assertEqual(customer.status, CustomerStatus.INACTIVE)
        customer.user.refresh_from_db()
        self.assertFalse(customer.user.is_active)

        # Reactivate
        self.client.get(reverse('customers:toggle_status', kwargs={'pk': customer.pk}))
        customer.refresh_from_db()
        self.assertEqual(customer.status, CustomerStatus.ACTIVE)
        customer.user.refresh_from_db()
        self.assertTrue(customer.user.is_active)

    def test_customer_registry_alphabetical_sorting_and_pagination(self):
        """Customer Registry must sort customers A-Z by full name case-insensitively with pagination."""
        Customer.objects.all().delete()
        c_zara = Customer.objects.create(first_name='Zara', last_name='Khan', phone='+91 90001 00001')
        c_aarav = Customer.objects.create(first_name='aarav', last_name='sharma', phone='+91 90001 00002')
        c_bhavna = Customer.objects.create(first_name='Bhavna', last_name='Patel', phone='+91 90001 00003')
        c_ananya = Customer.objects.create(first_name='Ananya', last_name='Das', phone='+91 90001 00004')

        self.client.force_login(self.staff_user)
        response = self.client.get(reverse('customers:list'))
        self.assertEqual(response.status_code, 200)

        customer_names = [c.full_name for c in response.context['customers']]
        expected_names = ['aarav sharma', 'Ananya Das', 'Bhavna Patel', 'Zara Khan']
        self.assertEqual(customer_names, expected_names)

        # Ensure search filtering preserves alphabetical order
        resp_search = self.client.get(reverse('customers:list') + '?q=a')
        self.assertEqual(resp_search.status_code, 200)
        search_names = [c.full_name for c in resp_search.context['customers']]
        self.assertEqual(search_names, ['aarav sharma', 'Ananya Das', 'Bhavna Patel', 'Zara Khan'])


