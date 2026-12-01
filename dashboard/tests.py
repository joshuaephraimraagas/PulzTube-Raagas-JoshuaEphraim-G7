from datetime import timedelta
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.utils import timezone
from .models import ContentItem, ContentStatusLog

CustomUser = get_user_model()

class RoleBasedDashboardTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.creator = CustomUser.objects.create_user(
            username='creator_user',
            email='creator@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR,
            channel_name='Creator Channel'
        )
        self.admin = CustomUser.objects.create_user(
            username='admin_user',
            email='admin@pulztube.com',
            password='AdminPassword123!',
            role=CustomUser.Role.ADMIN
        )

    def test_creator_login_redirects_to_creator_dashboard(self):
        """A logged-in Creator must land on the Creator Dashboard."""
        self.client.login(username='creator_user', password='Password123!')
        response = self.client.get(reverse('role_redirect'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('creator_dashboard'))

        dashboard_response = self.client.get(reverse('creator_dashboard'))
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertContains(dashboard_response, 'Creator Workspace')
        self.assertContains(dashboard_response, 'Content Production Pipeline')

    def test_admin_login_redirects_to_admin_dashboard(self):
        """A logged-in Admin must land on the Admin Dashboard."""
        self.client.login(username='admin_user', password='AdminPassword123!')
        response = self.client.get(reverse('role_redirect'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('admin_dashboard'))

        admin_dashboard_response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(admin_dashboard_response.status_code, 200)
        self.assertContains(admin_dashboard_response, 'Administrator Console')
        self.assertContains(admin_dashboard_response, 'Total Registered Users')

    def test_creator_cannot_access_admin_dashboard_by_url(self):
        """
        RUBRIC REQUIREMENT:
        'A user must not be able to open another role’s dashboard by typing its URL.'
        When a Creator types /admin-panel/, they must be denied and redirected.
        """
        self.client.login(username='creator_user', password='Password123!')
        response = self.client.get(reverse('admin_dashboard'), follow=True)
        # Verify redirect occurred to creator_dashboard
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('creator_dashboard'))
        # Verify clear security warning message
        self.assertContains(
            response,
            "Access Denied: You do not have permission to view the Administrator Dashboard."
        )

    def test_admin_accessing_creator_dashboard_redirects_to_admin(self):
        """Admins typing /creator/ are routed back to their admin dashboard."""
        self.client.login(username='admin_user', password='AdminPassword123!')
        response = self.client.get(reverse('creator_dashboard'), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('admin_dashboard'))

    def test_superuser_defaults_to_admin_and_cannot_open_creator_dashboard(self):
        """Superusers are assigned ADMIN role and cannot bypass to /creator/."""
        superuser = CustomUser.objects.create_superuser(
            username='super_admin',
            email='super@pulztube.com',
            password='AdminPassword123!'
        )
        self.assertEqual(superuser.role, CustomUser.Role.ADMIN)
        self.client.login(username='super_admin', password='AdminPassword123!')
        response = self.client.get(reverse('creator_dashboard'), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(response, reverse('admin_dashboard'))


class ContentPlannerCreateReadTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.creator = CustomUser.objects.create_user(
            username='planner_creator',
            email='planner1@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR,
            niche='Tech'
        )
        self.other_creator = CustomUser.objects.create_user(
            username='other_creator',
            email='planner2@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR
        )
        self.admin = CustomUser.objects.create_user(
            username='planner_admin',
            email='planneradmin@pulztube.com',
            password='AdminPassword123!',
            role=CustomUser.Role.ADMIN
        )

    def test_planner_requires_login_and_creator_role(self):
        """Logged-out users redirect to login; admins redirect to admin dashboard."""
        for name in ['planner_list', 'planner_create']:
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302)
            self.assertIn('/accounts/login/', resp.url)

        self.client.login(username='planner_admin', password='AdminPassword123!')
        resp = self.client.get(reverse('planner_list'), follow=True)
        self.assertRedirects(resp, reverse('admin_dashboard'))

    def test_create_content_item_and_initial_status_log(self):
        """Creator can create a ContentItem with valid data and automatic ContentStatusLog."""
        self.client.login(username='planner_creator', password='Password123!')
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        response = self.client.post(reverse('planner_create'), {
            'title': 'Django Vertical Slice Tutorial',
            'niche': 'Software Engineering',
            'status': ContentItem.Status.SCHEDULED,
            'target_date': tomorrow,
            'description': 'Step-by-step walkthrough for beginners.',
        })
        self.assertEqual(response.status_code, 302)
        item = ContentItem.objects.get(title='Django Vertical Slice Tutorial')
        self.assertEqual(item.user, self.creator)
        self.assertEqual(item.status, ContentItem.Status.SCHEDULED)
        self.assertEqual(ContentStatusLog.objects.filter(content_item=item).count(), 1)

    def test_content_item_validation_rules(self):
        """Business rules reject short titles, missing/past scheduled dates, and future published dates."""
        self.client.login(username='planner_creator', password='Password123!')
        yesterday = (timezone.localdate() - timedelta(days=1)).isoformat()
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()

        # Title too short
        r1 = self.client.post(reverse('planner_create'), {
            'title': 'Hi',
            'status': ContentItem.Status.IDEA,
        })
        self.assertEqual(r1.status_code, 200)
        self.assertFormError(r1.context['form'], 'title', 'Video title must be at least 3 characters long.')

        # Scheduled without target_date
        r2 = self.client.post(reverse('planner_create'), {
            'title': 'Scheduled Without Date',
            'status': ContentItem.Status.SCHEDULED,
        })
        self.assertEqual(r2.status_code, 200)
        self.assertFormError(r2.context['form'], 'target_date', 'Scheduled videos must have a target upload date.')

        # Scheduled with past date
        r3 = self.client.post(reverse('planner_create'), {
            'title': 'Scheduled In Past',
            'status': ContentItem.Status.SCHEDULED,
            'target_date': yesterday,
        })
        self.assertEqual(r3.status_code, 200)
        self.assertFormError(
            r3.context['form'],
            'target_date',
            'Target upload date for a Scheduled video cannot be in the past.'
        )

        # Published with future date
        r4 = self.client.post(reverse('planner_create'), {
            'title': 'Published In Future',
            'status': ContentItem.Status.PUBLISHED,
            'target_date': tomorrow,
        })
        self.assertEqual(r4.status_code, 200)
        self.assertFormError(
            r4.context['form'],
            'target_date',
            'A Published video cannot have a future target upload date.'
        )

    def test_list_search_filter_sort_and_per_creator_isolation(self):
        """Search, filter, sort work and creators cannot view other creators' plans."""
        item1 = ContentItem.objects.create(
            user=self.creator,
            title='Alpha SEO Guide',
            niche='YouTube SEO',
            status=ContentItem.Status.IDEA,
        )
        item2 = ContentItem.objects.create(
            user=self.creator,
            title='Beta Thumbnail Tips',
            niche='Design',
            status=ContentItem.Status.EDITING,
        )
        other_item = ContentItem.objects.create(
            user=self.other_creator,
            title='Secret Other Creator Video',
            status=ContentItem.Status.IDEA,
        )

        self.client.login(username='planner_creator', password='Password123!')

        # Search query
        search_resp = self.client.get(reverse('planner_list'), {'q': 'Thumbnail'})
        self.assertContains(search_resp, 'Beta Thumbnail Tips')
        self.assertNotContains(search_resp, 'Alpha SEO Guide')
        self.assertNotContains(search_resp, 'Secret Other Creator Video')

        # Status filter
        filter_resp = self.client.get(reverse('planner_list'), {'status': ContentItem.Status.IDEA})
        self.assertContains(filter_resp, 'Alpha SEO Guide')
        self.assertNotContains(filter_resp, 'Beta Thumbnail Tips')

        # Sort alphabetically
        sort_resp = self.client.get(reverse('planner_list'), {'sort': 'title'})
        titles = [obj.title for obj in sort_resp.context['items']]
        self.assertEqual(titles, ['Alpha SEO Guide', 'Beta Thumbnail Tips'])

        # Own detail accessible; other creator detail returns 404
        own_detail = self.client.get(reverse('planner_detail', kwargs={'pk': item1.pk}))
        self.assertEqual(own_detail.status_code, 200)
        other_detail = self.client.get(reverse('planner_detail', kwargs={'pk': other_item.pk}))
        self.assertEqual(other_detail.status_code, 404)
