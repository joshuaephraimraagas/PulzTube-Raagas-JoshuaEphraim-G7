from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

CustomUser = get_user_model()

class AccountFeatureTests(TestCase):
    def setUp(self):
        self.client = Client()
        # Creator user
        self.creator = CustomUser.objects.create_user(
            username='testcreator',
            email='creator@pulztube.com',
            password='Password123!',
            first_name='Joshua',
            last_name='Raagas',
            role=CustomUser.Role.CREATOR,
            channel_name='Joshua Tech',
            niche='Tech & Coding'
        )
        # Admin user
        self.admin = CustomUser.objects.create_user(
            username='testadmin',
            email='admin@pulztube.com',
            password='AdminPassword123!',
            first_name='Admin',
            last_name='User',
            role=CustomUser.Role.ADMIN
        )

    def test_account_registration_success(self):
        """Test successful registration with password hashing and default CREATOR role."""
        response = self.client.post(reverse('signup'), {
            'username': 'newcreator',
            'email': 'new@pulztube.com',
            'first_name': 'New',
            'last_name': 'Creator',
            'channel_name': 'My New Channel',
            'niche': 'Gaming',
            'contact_number': '+639123456789',
            'password1': 'SecurePass123!',
            'password2': 'SecurePass123!',
        })
        self.assertEqual(response.status_code, 302)  # Redirects to login
        self.assertTrue(CustomUser.objects.filter(username='newcreator').exists())
        user = CustomUser.objects.get(username='newcreator')
        self.assertEqual(user.role, CustomUser.Role.CREATOR)
        self.assertTrue(user.check_password('SecurePass123!'))

    def test_account_registration_duplicate_email(self):
        """Test that registering with an existing email is rejected."""
        response = self.client.post(reverse('signup'), {
            'username': 'anotheruser',
            'email': 'creator@pulztube.com',  # Duplicate email
            'first_name': 'Duplicate',
            'last_name': 'User',
            'password1': 'SecurePass123!',
            'password2': 'SecurePass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username='anotheruser').exists())
        self.assertFormError(
            response.context['form'],
            'email',
            'An account with this email address already exists.'
        )

    def test_account_registration_password_mismatch(self):
        """Test that non-matching password confirmation is rejected."""
        response = self.client.post(reverse('signup'), {
            'username': 'mismatchuser',
            'email': 'mismatch@pulztube.com',
            'first_name': 'Mismatch',
            'last_name': 'User',
            'password1': 'SecurePass123!',
            'password2': 'DifferentPass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username='mismatchuser').exists())

    def test_login_success(self):
        """Test successful login redirects through role dispatch."""
        response = self.client.post(reverse('login'), {
            'username': 'testcreator',
            'password': 'Password123!',
        })
        self.assertEqual(response.status_code, 302)
        # Follow redirect to role_redirect -> creator_dashboard
        redirect_response = self.client.get(response.url)
        self.assertEqual(redirect_response.status_code, 302)
        self.assertEqual(redirect_response.url, reverse('creator_dashboard'))

    def test_login_invalid_credentials(self):
        """Test login with wrong password shows error message."""
        response = self.client.post(reverse('login'), {
            'username': 'testcreator',
            'password': 'WrongPassword!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid username or password')

    def test_logout(self):
        """Test logging out terminates the session."""
        self.client.login(username='testcreator', password='Password123!')
        response = self.client.post(reverse('logout'))
        self.assertEqual(response.status_code, 302)
        # Attempting to access profile afterwards redirects to login
        profile_response = self.client.get(reverse('profile'))
        self.assertEqual(profile_response.status_code, 302)
        self.assertIn('/accounts/login/', profile_response.url)

    def test_protected_pages_redirect_logged_out_users(self):
        """Test that unauthenticated users cannot view protected profile or dashboard."""
        self.client.logout()
        for url_name in ['profile', 'profile_edit', 'creator_dashboard', 'admin_dashboard']:
            response = self.client.get(reverse(url_name))
            self.assertEqual(response.status_code, 302)
            self.assertIn('/accounts/login/', response.url)

    def test_user_can_view_and_edit_own_profile(self):
        """Test user can view and update their profile details."""
        self.client.login(username='testcreator', password='Password123!')
        
        # View profile
        view_response = self.client.get(reverse('profile'))
        self.assertEqual(view_response.status_code, 200)
        self.assertContains(view_response, 'creator@pulztube.com')
        self.assertContains(view_response, 'Joshua Tech')

        # Edit profile
        edit_response = self.client.post(reverse('profile_edit'), {
            'first_name': 'Joshua Ephraim',
            'last_name': 'Raagas',
            'email': 'creator_updated@pulztube.com',
            'channel_name': 'Joshua Tech Pro',
            'channel_id': '@joshuatechpro',
            'niche': 'Software Development',
            'content_interests': 'Django, Python, YouTube Growth',
            'contact_number': '+639999999999',
        })
        self.assertEqual(edit_response.status_code, 302)
        self.creator.refresh_from_db()
        self.assertEqual(self.creator.first_name, 'Joshua Ephraim')
        self.assertEqual(self.creator.channel_name, 'Joshua Tech Pro')
        self.assertEqual(self.creator.email, 'creator_updated@pulztube.com')

    def test_login_page_includes_double_submit_guard(self):
        """Login page includes the POST double-submit guard to prevent duplicate login CSRF errors."""
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'form.dataset.submitting')

    def test_csrf_failure_renders_friendly_page_for_anonymous_and_authenticated_users(self):
        """Invalid CSRF POST returns 403 with friendly navigation for both logged-out and logged-in sessions."""
        csrf_client = Client(enforce_csrf_checks=True)

        # Unauthenticated CSRF failure -> Return to Log In
        anon_resp = csrf_client.post(reverse('login'), {
            'username': 'testcreator',
            'password': 'Password123!',
            'csrfmiddlewaretoken': 'invalid-token',
        })
        self.assertEqual(anon_resp.status_code, 403)
        self.assertContains(anon_resp, 'Security Verification Expired', status_code=403)
        self.assertContains(anon_resp, 'Return to Log In', status_code=403)

        # Simulate stale-token second POST right after a successful login
        csrf_client.force_login(self.creator)
        auth_resp = csrf_client.post(reverse('login'), {
            'username': 'testcreator',
            'password': 'Password123!',
            'csrfmiddlewaretoken': 'stale-token',
        })
        self.assertEqual(auth_resp.status_code, 403)
        self.assertContains(auth_resp, 'Security Verification Expired', status_code=403)
        self.assertContains(auth_resp, 'Continue to Dashboard', status_code=403)

    def test_custom_password_change_template_and_update(self):
        """ISS-01: Password change renders PulzTube template, rejects wrong password, and updates on valid input."""
        self.client.login(username='testcreator', password='Password123!')

        # Profile links to password change and account deletion
        profile_resp = self.client.get(reverse('profile'))
        self.assertContains(profile_resp, reverse('password_change'))
        self.assertContains(profile_resp, reverse('account_delete'))

        get_resp = self.client.get(reverse('password_change'))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTemplateUsed(get_resp, 'registration/password_change_form.html')
        self.assertContains(get_resp, 'Update Password')

        # Wrong current password is rejected
        bad_resp = self.client.post(reverse('password_change'), {
            'old_password': 'WrongPassword!',
            'new_password1': 'NewSecurePass123!',
            'new_password2': 'NewSecurePass123!',
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.creator.refresh_from_db()
        self.assertTrue(self.creator.check_password('Password123!'))

        # Valid change succeeds and redirects to profile
        ok_resp = self.client.post(reverse('password_change'), {
            'old_password': 'Password123!',
            'new_password1': 'NewSecurePass123!',
            'new_password2': 'NewSecurePass123!',
        })
        self.assertRedirects(ok_resp, reverse('profile'))
        self.creator.refresh_from_db()
        self.assertTrue(self.creator.check_password('NewSecurePass123!'))

    def test_account_deletion_requires_password_and_deletes_user(self):
        """ISS-01: Account deletion asks for confirmation, validates password, and deletes user data."""
        self.client.login(username='testcreator', password='Password123!')

        confirm_resp = self.client.get(reverse('account_delete'))
        self.assertEqual(confirm_resp.status_code, 200)
        self.assertContains(confirm_resp, 'Delete Your Account?')

        # Wrong password does not delete account
        wrong_resp = self.client.post(reverse('account_delete'), {'password': 'WrongPassword!'})
        self.assertEqual(wrong_resp.status_code, 200)
        self.assertTrue(CustomUser.objects.filter(pk=self.creator.pk).exists())

        # Correct password deletes account and logs out
        ok_resp = self.client.post(reverse('account_delete'), {'password': 'Password123!'})
        self.assertRedirects(ok_resp, reverse('login'))
        self.assertFalse(CustomUser.objects.filter(pk=self.creator.pk).exists())

    def test_logout_requires_post_only(self):
        """GET requests to /accounts/logout/ must return 405 and keep the session active."""
        self.client.login(username='testcreator', password='Password123!')
        get_resp = self.client.get(reverse('logout'))
        self.assertEqual(get_resp.status_code, 405)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)

    def test_registration_and_profile_server_side_validation(self):
        """Server-side validation rejects whitespace names, invalid phone numbers, and invalid channel IDs."""
        reg_resp = self.client.post(reverse('signup'), {
            'username': 'badprofileuser',
            'email': 'bad@pulztube.com',
            'first_name': '   ',
            'last_name': 'User',
            'contact_number': 'not-a-phone',
            'password1': 'SecurePass123!',
            'password2': 'SecurePass123!',
        })
        self.assertEqual(reg_resp.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username='badprofileuser').exists())
        self.assertFormError(reg_resp.context['form'], 'first_name', 'This field is required.')
        self.assertFormError(
            reg_resp.context['form'],
            'contact_number',
            'Enter a valid contact number (7-20 digits, optional +, spaces, or hyphens).'
        )

        self.client.login(username='testcreator', password='Password123!')
        edit_resp = self.client.post(reverse('profile_edit'), {
            'first_name': 'Joshua',
            'last_name': 'Raagas',
            'email': 'creator@pulztube.com',
            'channel_id': 'invalid channel with spaces',
        })
        self.assertEqual(edit_resp.status_code, 200)
        self.assertFormError(
            edit_resp.context['form'],
            'channel_id',
            'YouTube handle or Channel ID cannot contain spaces.'
        )
