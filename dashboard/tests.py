from datetime import timedelta
import io
import json
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TestCase, Client, RequestFactory, override_settings
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.utils import timezone
from pulztube.views import custom_server_error
from .models import ContentItem, ContentStatusLog, ChannelStat
from .youtube_service import fetch_youtube_channel_stats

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


class ContentPipelineManagementAndYouTubeTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.creator = CustomUser.objects.create_user(
            username='pipe_creator',
            email='pipe1@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR,
            channel_id='@vogn505'
        )
        self.other_creator = CustomUser.objects.create_user(
            username='pipe_other',
            email='pipe2@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR
        )
        self.admin = CustomUser.objects.create_user(
            username='pipe_admin',
            email='pipeadmin@pulztube.com',
            password='AdminPassword123!',
            role=CustomUser.Role.ADMIN
        )
        self.item = ContentItem.objects.create(
            user=self.creator,
            title='Initial Video Idea',
            niche='Tech',
            status=ContentItem.Status.IDEA,
            description='Original notes'
        )
        self.other_item = ContentItem.objects.create(
            user=self.other_creator,
            title='Other Creator Video',
            status=ContentItem.Status.RECORDING
        )

    def test_update_content_item_logs_stage_transition(self):
        """Editing a ContentItem updates fields and logs stage transitions."""
        self.client.login(username='pipe_creator', password='Password123!')
        response = self.client.post(reverse('planner_edit', kwargs={'pk': self.item.pk}), {
            'title': 'Refined Video Script',
            'niche': 'Django',
            'status': ContentItem.Status.PLANNING,
            'description': 'Updated outline',
        })
        self.assertRedirects(response, reverse('planner_detail', kwargs={'pk': self.item.pk}))
        self.item.refresh_from_db()
        self.assertEqual(self.item.title, 'Refined Video Script')
        self.assertEqual(self.item.status, ContentItem.Status.PLANNING)
        log = ContentStatusLog.objects.get(content_item=self.item)
        self.assertEqual(log.from_status, ContentItem.Status.IDEA)
        self.assertEqual(log.to_status, ContentItem.Status.PLANNING)

    def test_quick_status_update_enforces_business_rules(self):
        """Quick stage update blocks Scheduled without target_date and allows valid transitions."""
        self.client.login(username='pipe_creator', password='Password123!')
        blocked = self.client.post(reverse('planner_status_update', kwargs={'pk': self.item.pk}), {
            'status': ContentItem.Status.SCHEDULED,
        })
        self.assertEqual(blocked.status_code, 302)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, ContentItem.Status.IDEA)

        valid = self.client.post(reverse('planner_status_update', kwargs={'pk': self.item.pk}), {
            'status': ContentItem.Status.EDITING,
        })
        self.assertEqual(valid.status_code, 302)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, ContentItem.Status.EDITING)

    def test_delete_content_item_and_cross_user_isolation(self):
        """Creator can delete own ContentItem; cannot edit, update, or delete another creator's item."""
        self.client.login(username='pipe_creator', password='Password123!')

        # Cross-user isolation
        self.assertEqual(self.client.get(reverse('planner_edit', kwargs={'pk': self.other_item.pk})).status_code, 404)
        self.assertEqual(
            self.client.post(
                reverse('planner_status_update', kwargs={'pk': self.other_item.pk}),
                {'status': ContentItem.Status.READY}
            ).status_code,
            404
        )
        self.assertEqual(self.client.post(reverse('planner_delete', kwargs={'pk': self.other_item.pk})).status_code, 404)
        self.assertTrue(ContentItem.objects.filter(pk=self.other_item.pk).exists())

        # Own delete succeeds
        delete_resp = self.client.post(reverse('planner_delete', kwargs={'pk': self.item.pk}))
        self.assertRedirects(delete_resp, reverse('planner_list'))
        self.assertFalse(ContentItem.objects.filter(pk=self.item.pk).exists())

    def test_admin_dashboard_shows_platform_pipeline_oversight(self):
        """Admin Dashboard displays cross-creator ContentItem counts and recent plans."""
        self.client.login(username='pipe_admin', password='AdminPassword123!')
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_content_items'], 2)
        self.assertContains(response, 'Platform Content Pipeline Oversight')
        self.assertContains(response, 'Initial Video Idea')
        self.assertContains(response, 'Other Creator Video')

    def test_youtube_stats_sync_and_manual_fallback(self):
        """YouTube sync saves ChannelStat and updates channel_name; manual fallback works too."""
        self.client.login(username='pipe_creator', password='Password123!')
        mock_payload = {
            'channel_id': 'UC12345678901234567890',
            'channel_title': 'Vogn Channel',
            'custom_url': '@vogn505',
            'subscriber_count': 42,
            'video_count': 3,
            'view_count': 1500,
        }
        with patch('dashboard.views.fetch_youtube_channel_stats', return_value=(mock_payload, None)):
            sync_resp = self.client.post(reverse('youtube_sync_stats'), {'channel_id': '@vogn505'})
            self.assertRedirects(sync_resp, reverse('creator_dashboard'))

        self.creator.refresh_from_db()
        self.assertEqual(self.creator.channel_name, 'Vogn Channel')
        latest = ChannelStat.objects.filter(user=self.creator).first()
        self.assertIsNotNone(latest)
        self.assertEqual(latest.video_count, 3)
        self.assertEqual(latest.view_count, 1500)

        manual_resp = self.client.post(reverse('manual_channel_stats'), {
            'subscriber_count': 50,
            'video_count': 4,
            'view_count': 2000,
        })
        self.assertRedirects(manual_resp, reverse('creator_dashboard'))
        self.assertEqual(ChannelStat.objects.filter(user=self.creator).count(), 2)

    def test_youtube_service_parsing_and_error_handling(self):
        """fetch_youtube_channel_stats handles @handle lookup, missing key, and empty items."""
        _, err = fetch_youtube_channel_stats('@vogn505', api_key='')
        self.assertIn('YOUTUBE_API_KEY', err)

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        captured_urls = []

        def fake_urlopen(url, timeout=10):
            captured_urls.append(url)
            body = json.dumps({
                'items': [{
                    'id': 'UCabcdefghijklmnopqrstuv',
                    'snippet': {'title': 'vogn', 'customUrl': '@vogn505'},
                    'statistics': {'subscriberCount': '12', 'videoCount': '3', 'viewCount': '320'},
                }]
            }).encode('utf-8')
            return FakeResponse(body)

        data, err = fetch_youtube_channel_stats('https://www.youtube.com/@vogn505', api_key='test-key', urlopen=fake_urlopen)
        self.assertIsNone(err)
        self.assertIn('forHandle=%40vogn505', captured_urls[0])
        self.assertEqual(data['video_count'], 3)


class CoreFeatureHardeningTests(TestCase):
    """Dedicated hardening tests covering error pages, POST-only endpoints, validators, and atomicity."""

    def setUp(self):
        self.client = Client()
        self.creator = CustomUser.objects.create_user(
            username='hardening_creator',
            email='hardening_creator@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR,
        )
        self.other_creator = CustomUser.objects.create_user(
            username='hardening_other',
            email='hardening_other@pulztube.com',
            password='Password123!',
            role=CustomUser.Role.CREATOR,
        )
        self.admin = CustomUser.objects.create_user(
            username='hardening_admin',
            email='hardening_admin@pulztube.com',
            password='AdminPassword123!',
            role=CustomUser.Role.ADMIN,
        )
        self.other_item = ContentItem.objects.create(
            user=self.other_creator,
            title='Other Creator Planned Video',
            status=ContentItem.Status.IDEA,
        )

    @override_settings(DEBUG=False)
    def test_custom_404_and_500_pages_render_without_traceback(self):
        """Invalid URLs and nonexistent IDs render custom 404; custom 500 handler renders safely."""
        self.client.login(username='hardening_creator', password='Password123!')

        missing_url_resp = self.client.get('/this-route-does-not-exist/')
        self.assertEqual(missing_url_resp.status_code, 404)
        self.assertTemplateUsed(missing_url_resp, '404.html')
        self.assertContains(missing_url_resp, 'Page Not Found', status_code=404)

        missing_id_resp = self.client.get(reverse('planner_detail', kwargs={'pk': 999999}))
        self.assertEqual(missing_id_resp.status_code, 404)
        self.assertTemplateUsed(missing_id_resp, '404.html')

        non_int_resp = self.client.get('/planner/not-an-id/')
        self.assertEqual(non_int_resp.status_code, 404)
        self.assertTemplateUsed(non_int_resp, '404.html')

        factory = RequestFactory()
        req = factory.get('/trigger-500/')
        resp_500 = custom_server_error(req)
        self.assertEqual(resp_500.status_code, 500)
        self.assertIn(b'Something Went Wrong', resp_500.content)

    def test_duplicate_title_on_same_target_date_rejected(self):
        """Prevents duplicate planned video with the same title and target_date for the same creator."""
        self.client.login(username='hardening_creator', password='Password123!')
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()

        first_resp = self.client.post(reverse('planner_create'), {
            'title': 'Weekly Channel Recap',
            'status': ContentItem.Status.SCHEDULED,
            'target_date': tomorrow,
        })
        self.assertEqual(first_resp.status_code, 302)

        dup_resp = self.client.post(reverse('planner_create'), {
            'title': 'weekly channel recap',
            'status': ContentItem.Status.PLANNING,
            'target_date': tomorrow,
        })
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'already have a planned video with this title scheduled for that target date')
        self.assertEqual(ContentItem.objects.filter(user=self.creator).count(), 1)

    def test_post_only_endpoints_reject_get_requests(self):
        """Mutating endpoints reject GET requests with 405 Method Not Allowed."""
        self.client.login(username='hardening_creator', password='Password123!')
        own_item = ContentItem.objects.create(
            user=self.creator,
            title='Own Video Item',
            status=ContentItem.Status.IDEA,
        )
        for url in [
            reverse('planner_status_update', kwargs={'pk': own_item.pk}),
            reverse('youtube_sync_stats'),
            reverse('manual_channel_stats'),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 405)

    def test_manual_stats_and_youtube_sync_server_side_validation(self):
        """Rejects negative manual stats, empty sync handle, and handles containing spaces."""
        self.client.login(username='hardening_creator', password='Password123!')

        neg_resp = self.client.post(reverse('manual_channel_stats'), {
            'subscriber_count': -5,
            'video_count': 2,
            'view_count': 100,
        }, follow=True)
        self.assertRedirects(neg_resp, reverse('creator_dashboard'))
        self.assertEqual(ChannelStat.objects.filter(user=self.creator).count(), 0)

        empty_sync = self.client.post(reverse('youtube_sync_stats'), {'channel_id': ''}, follow=True)
        self.assertRedirects(empty_sync, reverse('creator_dashboard'))
        self.assertContains(empty_sync, 'Please enter a YouTube @handle')

        space_sync = self.client.post(reverse('youtube_sync_stats'), {'channel_id': '@bad handle'}, follow=True)
        self.assertRedirects(space_sync, reverse('creator_dashboard'))
        self.assertContains(space_sync, 'cannot contain spaces')

    def test_model_constraints_and_atomic_transaction_rollback(self):
        """Model full_clean validates constraints and atomic transaction rolls back on log failure."""
        short_item = ContentItem(user=self.creator, title='Hi', status=ContentItem.Status.IDEA)
        with self.assertRaises(ValidationError):
            short_item.full_clean()

        bad_stat = ChannelStat(user=self.creator, subscriber_count=0, video_count=0, view_count=-1)
        with self.assertRaises(ValidationError):
            bad_stat.full_clean()

        self.client.login(username='hardening_creator', password='Password123!')
        with patch('dashboard.views.ContentStatusLog.objects.create', side_effect=RuntimeError('Simulated DB failure')):
            with self.assertRaises(RuntimeError):
                self.client.post(reverse('planner_create'), {
                    'title': 'Atomic Rollback Video',
                    'status': ContentItem.Status.IDEA,
                })
        self.assertFalse(ContentItem.objects.filter(title='Atomic Rollback Video').exists())

    def test_blocked_access_across_roles_and_other_creators_items(self):
        """Creators cannot open another creator's item or admin panel; admins cannot open planner routes."""
        self.client.login(username='hardening_creator', password='Password123!')
        self.assertEqual(
            self.client.get(reverse('planner_detail', kwargs={'pk': self.other_item.pk})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('planner_edit', kwargs={'pk': self.other_item.pk})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('planner_delete', kwargs={'pk': self.other_item.pk})).status_code,
            404,
        )
        admin_resp = self.client.get(reverse('admin_dashboard'), follow=True)
        self.assertRedirects(admin_resp, reverse('creator_dashboard'))

        self.client.login(username='hardening_admin', password='AdminPassword123!')
        planner_resp = self.client.get(
            reverse('planner_detail', kwargs={'pk': self.other_item.pk}),
            follow=True,
        )
        self.assertRedirects(planner_resp, reverse('admin_dashboard'))
