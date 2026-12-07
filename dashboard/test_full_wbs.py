import io
import json
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from dashboard.ai_service import call_groq_json
from dashboard.models import AIEvaluation, ChannelStat, ContentItem, CreatorGoal, Reminder

def _make_test_png(width=1280, height=720, color=(20, 40, 120)):
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=color)
    img.save(buf, format="PNG")
    buf.seek(0)
    return SimpleUploadedFile("thumb.png", buf.read(), content_type="image/png")

class FullWBSFeaturesTests(TestCase):

    def setUp(self):
        self.creator = CustomUser.objects.create_user(
            username="creator_wbs",
            email="creator_wbs@example.com",
            password="StrongPassword123!",
            first_name="Alex",
            last_name="Creator",
            role=CustomUser.Role.CREATOR,
            niche="Tech Tutorials",
            channel_name="Alex Tech",
        )
        self.other_creator = CustomUser.objects.create_user(
            username="other_wbs",
            email="other_wbs@example.com",
            password="StrongPassword123!",
            first_name="Sam",
            last_name="Other",
            role=CustomUser.Role.CREATOR,
        )
        self.client.login(username="creator_wbs", password="StrongPassword123!")

    def test_all_seven_ai_tools_work_with_fallback_and_save_results(self):
        with patch.dict("os.environ", {"GROQ_API_KEY": ""}):
            r1 = self.client.post(reverse("ai_niche"), {"niche": "Beginner Python Tutorials"})
            self.assertEqual(r1.status_code, 302)
            r2 = self.client.post(reverse("ai_content"), {
                "title": "How to Build a Django App in 15 Minutes",
                "description": "A complete beginner walkthrough of Django models, views, and templates with timestamps and source code.",
                "niche": "Tech Tutorials",
                "thumbnail_concept": "Laptop with Django logo and bold '15 MIN' text",
                "keywords": "django tutorial, python web app, beginner django",
            })
            self.assertEqual(r2.status_code, 302)
            r3 = self.client.post(reverse("ai_title"), {"title": "5 Django Mistakes Beginners Make"})
            self.assertEqual(r3.status_code, 302)
            r4 = self.client.post(reverse("ai_thumbnail"), {
                "video_title": "5 Django Mistakes",
                "thumbnail_text": "STOP THIS!",
                "color_scheme": "Dark blue and yellow",
                "thumbnail_image": _make_test_png(),
            })
            self.assertEqual(r4.status_code, 302)
            r5 = self.client.post(reverse("ai_keywords"), {"topic": "Django authentication tutorial"})
            self.assertEqual(r5.status_code, 302)
            r6 = self.client.post(reverse("ai_ideas"), {"niche": "Tech Tutorials", "interests": "Python & AI"})
            self.assertEqual(r6.status_code, 302)
            r7 = self.client.post(reverse("ai_growth"), {"focus_area": "Weekly upload consistency"})
            self.assertEqual(r7.status_code, 302)

        self.assertEqual(AIEvaluation.objects.filter(user=self.creator).count(), 7)
        thumb_eval = AIEvaluation.objects.get(user=self.creator, evaluation_type=AIEvaluation.EvaluationType.THUMBNAIL)
        self.assertEqual(thumb_eval.result_payload["image_metrics"]["width"], 1280)
        self.assertTrue(thumb_eval.result_payload["image_metrics"]["is_16_9"])
        self.assertTrue(thumb_eval.used_fallback)

    def test_groq_ai_service_parses_live_json_response(self):
        fake_payload = {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "score": 91,
                        "summary": "Strong niche choice.",
                        "competition_level": "Medium",
                        "audience_potential": "High",
                        "consistency_requirement": "1 video/week",
                        "strengths": ["Clear audience"],
                        "challenges": ["Needs hooks"],
                        "opportunities": ["Beginner series"],
                        "action_steps": ["Plan 4 videos"],
                    })
                }
            }]
        }

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps(fake_payload).encode("utf-8")

        parsed, err = call_groq_json(
            "system",
            "user",
            api_key="gsk_test_key",
            urlopen=lambda req, timeout=20: FakeResponse(),
        )
        self.assertIsNone(err)
        self.assertEqual(parsed["score"], 91)

    def test_saved_ai_result_isolation_and_delete(self):
        ev = AIEvaluation.objects.create(
            user=self.creator,
            evaluation_type=AIEvaluation.EvaluationType.TITLE,
            title="Creator A Title Eval",
            result_payload={"summary": "Good title"},
            score=82,
        )
        resp = self.client.get(reverse("ai_evaluation_detail", kwargs={"pk": ev.pk}))
        self.assertEqual(resp.status_code, 200)

        self.client.login(username="other_wbs", password="StrongPassword123!")
        self.assertEqual(self.client.get(reverse("ai_evaluation_detail", kwargs={"pk": ev.pk})).status_code, 404)
        self.assertEqual(self.client.post(reverse("ai_evaluation_delete", kwargs={"pk": ev.pk})).status_code, 404)
        self.assertTrue(AIEvaluation.objects.filter(pk=ev.pk).exists())

        self.client.login(username="creator_wbs", password="StrongPassword123!")
        del_resp = self.client.post(reverse("ai_evaluation_delete", kwargs={"pk": ev.pk}))
        self.assertRedirects(del_resp, reverse("content_history"))
        self.assertFalse(AIEvaluation.objects.filter(pk=ev.pk).exists())

    def test_save_generated_idea_to_content_planner(self):
        resp = self.client.post(reverse("ai_save_idea"), {
            "title": "Build a Budget Desk Setup in 2026",
            "niche": "Tech Tutorials",
            "description": "Walk through affordable gear.",
        })
        self.assertEqual(resp.status_code, 302)
        item = ContentItem.objects.get(user=self.creator, title="Build a Budget Desk Setup in 2026")
        self.assertEqual(item.status, ContentItem.Status.IDEA)
        self.assertEqual(item.status_logs.count(), 1)

    def test_upload_schedule_calendar_and_quick_schedule(self):
        item = ContentItem.objects.create(
            user=self.creator,
            title="Python Automation Guide",
            status=ContentItem.Status.READY,
        )
        future_date = timezone.localdate() + timedelta(days=5)
        get_resp = self.client.get(reverse("upload_schedule"))
        self.assertEqual(get_resp.status_code, 200)

        post_resp = self.client.post(reverse("upload_schedule"), {
            "content_item": item.pk,
            "target_date": future_date.isoformat(),
            "mark_scheduled": "on",
        })
        self.assertEqual(post_resp.status_code, 302)
        item.refresh_from_db()
        self.assertEqual(item.target_date, future_date)
        self.assertEqual(item.status, ContentItem.Status.SCHEDULED)

    def test_reminders_alerts_and_custom_reminder_crud(self):
        today = timezone.localdate()
        ContentItem.objects.create(
            user=self.creator,
            title="Overdue Editing Video",
            status=ContentItem.Status.EDITING,
            target_date=today - timedelta(days=2),
        )
        ContentItem.objects.create(
            user=self.creator,
            title="Upcoming Friday Upload",
            status=ContentItem.Status.SCHEDULED,
            target_date=today + timedelta(days=3),
        )
        resp = self.client.get(reverse("reminders_list"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.context["overdue_tasks"]), 1)
        self.assertEqual(len(resp.context["upcoming_uploads"]), 1)

        create_resp = self.client.post(reverse("reminders_list"), {
            "title": "Record thumbnail photo",
            "reminder_type": Reminder.ReminderType.SCHEDULED_ACTIVITY,
            "due_date": (today + timedelta(days=1)).isoformat(),
            "notes": "Use ring light",
        })
        self.assertRedirects(create_resp, reverse("reminders_list"))
        rem = Reminder.objects.get(user=self.creator, title="Record thumbnail photo")

        self.client.post(reverse("reminder_toggle", kwargs={"pk": rem.pk}))
        rem.refresh_from_db()
        self.assertTrue(rem.is_dismissed)
        self.client.post(reverse("reminder_delete", kwargs={"pk": rem.pk}))
        self.assertFalse(Reminder.objects.filter(pk=rem.pk).exists())

    def test_goals_crud_progress_auto_completion_and_isolation(self):
        create_resp = self.client.post(reverse("goal_create"), {
            "title": "Publish 4 videos this month",
            "category": CreatorGoal.Category.UPLOADS,
            "target_value": 4,
            "current_value": 1,
            "unit": "videos",
            "status": CreatorGoal.Status.ACTIVE,
        })
        self.assertRedirects(create_resp, reverse("goals_list"))
        goal = CreatorGoal.objects.get(user=self.creator, title="Publish 4 videos this month")
        self.assertEqual(goal.progress_percent, 25)

        self.client.post(reverse("goal_progress_update", kwargs={"pk": goal.pk}), {"current_value": 4})
        goal.refresh_from_db()
        self.assertEqual(goal.status, CreatorGoal.Status.COMPLETED)
        self.assertEqual(goal.progress_percent, 100)

        self.client.login(username="other_wbs", password="StrongPassword123!")
        self.assertEqual(self.client.get(reverse("goal_edit", kwargs={"pk": goal.pk})).status_code, 404)
        self.assertEqual(self.client.post(reverse("goal_delete", kwargs={"pk": goal.pk})).status_code, 404)

    def test_progress_tracking_history_and_dashboard_widgets(self):
        today = timezone.localdate()
        ChannelStat.objects.create(user=self.creator, subscriber_count=120, video_count=8, view_count=4500)
        ContentItem.objects.create(
            user=self.creator,
            title="Published Episode 1",
            status=ContentItem.Status.PUBLISHED,
            target_date=today,
        )
        AIEvaluation.objects.create(
            user=self.creator,
            evaluation_type=AIEvaluation.EvaluationType.NICHE,
            title="Tech Tutorials",
            result_payload={"summary": "Great niche"},
            score=85,
        )

        prog = self.client.get(reverse("progress_tracking"))
        self.assertEqual(prog.status_code, 200)
        self.assertEqual(prog.context["published_count"], 1)
        self.assertGreaterEqual(prog.context["consistency_streak"], 1)
        self.assertGreaterEqual(prog.context["milestones_unlocked"], 3)

        hist = self.client.get(reverse("content_history"), {"q": "Tech", "type": "NICHE", "sort": "score_desc"})
        self.assertEqual(hist.status_code, 200)
        self.assertEqual(len(hist.context["evaluations"]), 1)

        dash = self.client.get(reverse("creator_dashboard"))
        self.assertEqual(dash.status_code, 200)
        self.assertTrue(dash.context["has_channel_growth"])
        self.assertIn("channel_growth_data", dash.context)
        self.assertIn("monthly_uploads_data", dash.context)

    def test_backup_data_management_command(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            call_command("backup_data", output_dir=tmpdir)
            files = list(Path(tmpdir).glob("pulztube_backup_*.json"))
            self.assertEqual(len(files), 1)
            data = json.loads(files[0].read_text(encoding="utf-8"))
            self.assertIsInstance(data, list)
            self.assertGreater(len(data), 0)

    def test_youtube_sync_imports_public_uploads_and_avoids_duplicates(self):
        fake_channel = {
            "channel_id": "UC12345678901234567890",
            "channel_title": "FragPulz",
            "custom_url": "@fragpulz",
            "subscriber_count": 2200,
            "video_count": 50,
            "view_count": 275000,
            "uploads_playlist_id": "UU12345678901234567890",
        }
        fake_uploads = [
            {
                "title": "Meet Ellen, The Skilled Hunter | FRAG Pro Shooter",
                "description": "Gameplay showcase",
                "published_date": timezone.localdate() - timedelta(days=14),
            },
            {
                "title": "I Upgraded Cheryl to Level 14 | FRAG Pro Shooter",
                "description": "Level 14 review",
                "published_date": timezone.localdate() - timedelta(days=40),
            },
        ]
        with patch("dashboard.views.fetch_youtube_channel_stats", return_value=(fake_channel, None)), \
             patch("dashboard.views.fetch_recent_youtube_uploads", return_value=(fake_uploads, None)):
            resp1 = self.client.post(reverse("youtube_sync_stats"), {"channel_id": "@fragpulz"})
            self.assertRedirects(resp1, reverse("creator_dashboard"))
            self.assertEqual(ContentItem.objects.filter(user=self.creator, status=ContentItem.Status.PUBLISHED).count(), 2)

            resp2 = self.client.post(reverse("youtube_sync_stats"), {"channel_id": "@fragpulz"})
            self.assertRedirects(resp2, reverse("creator_dashboard"))
            self.assertEqual(ContentItem.objects.filter(user=self.creator, status=ContentItem.Status.PUBLISHED).count(), 2)
