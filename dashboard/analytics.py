import json
from collections import defaultdict
from datetime import date, timedelta

from django.utils import timezone

from .models import AIEvaluation, ChannelStat, ContentItem, CreatorGoal, Reminder

def get_creator_alerts(user):
    today = timezone.localdate()
    upcoming_cutoff = today + timedelta(days=7)

    non_published = ContentItem.objects.filter(user=user).exclude(status=ContentItem.Status.PUBLISHED)

    upcoming_uploads = list(
        non_published.filter(target_date__gte=today, target_date__lte=upcoming_cutoff).order_by("target_date")
    )
    overdue_tasks = list(
        non_published.filter(target_date__lt=today).order_by("target_date")
    )
    unfinished_unscheduled = list(
        non_published.filter(target_date__isnull=True).order_by("-updated_at")
    )
    custom_reminders = list(
        Reminder.objects.filter(user=user).select_related("content_item")
    )
    active_custom = [r for r in custom_reminders if not r.is_dismissed]

    return {
        "today": today,
        "upcoming_uploads": upcoming_uploads,
        "overdue_tasks": overdue_tasks,
        "unfinished_unscheduled": unfinished_unscheduled,
        "custom_reminders": custom_reminders,
        "active_custom_reminders": active_custom,
        "total_alerts": len(upcoming_uploads) + len(overdue_tasks) + len(active_custom),
    }

def compute_consistency_streak(user):
    published_items = ContentItem.objects.filter(
        user=user,
        status=ContentItem.Status.PUBLISHED,
    )
    active_weeks = set()
    for item in published_items:
        dt = item.target_date or item.updated_at.date()
        iso = dt.isocalendar()
        active_weeks.add((iso[0], iso[1]))

    if not active_weeks:
        return 0

    today = timezone.localdate()
    current_monday = today - timedelta(days=today.weekday())
    cur_iso = current_monday.isocalendar()
    prev_monday = current_monday - timedelta(days=7)
    prev_iso = prev_monday.isocalendar()

    if (cur_iso[0], cur_iso[1]) in active_weeks:
        cursor = current_monday
    elif (prev_iso[0], prev_iso[1]) in active_weeks:
        cursor = prev_monday
    else:
        return 0

    streak = 0
    while True:
        iso = cursor.isocalendar()
        if (iso[0], iso[1]) in active_weeks:
            streak += 1
            cursor -= timedelta(days=7)
        else:
            break
    return streak

def compute_creator_milestones(user):
    total_planned = ContentItem.objects.filter(user=user).count()
    total_published = ContentItem.objects.filter(user=user, status=ContentItem.Status.PUBLISHED).count()
    total_ai = AIEvaluation.objects.filter(user=user).count()
    total_stats = ChannelStat.objects.filter(user=user).count()
    completed_goals = CreatorGoal.objects.filter(user=user, status=CreatorGoal.Status.COMPLETED).count()
    streak = compute_consistency_streak(user)

    milestones = [
        {
            "title": "First Video Planned",
            "description": "Add your first video idea to the Content Planner.",
            "icon": "bi-lightbulb-fill",
            "unlocked": total_planned >= 1,
        },
        {
            "title": "Channel Stats Connected",
            "description": "Sync or log your first public YouTube channel snapshot.",
            "icon": "bi-youtube",
            "unlocked": total_stats >= 1,
        },
        {
            "title": "AI Strategy Explorer",
            "description": "Run at least 3 AI evaluations or idea generations.",
            "icon": "bi-stars",
            "unlocked": total_ai >= 3,
        },
        {
            "title": "First Video Published",
            "description": "Take a video all the way through the 7 stages to Published.",
            "icon": "bi-rocket-takeoff-fill",
            "unlocked": total_published >= 1,
        },
        {
            "title": "Consistent Creator (2+ Week Streak)",
            "description": "Publish videos in at least 2 consecutive weeks.",
            "icon": "bi-fire",
            "unlocked": streak >= 2,
        },
        {
            "title": "Goal Crusher",
            "description": "Complete your first personal creator goal.",
            "icon": "bi-trophy-fill",
            "unlocked": completed_goals >= 1,
        },
    ]
    return milestones

def get_monthly_upload_series(user, months=6):
    today = timezone.localdate()
    published_items = list(ContentItem.objects.filter(user=user, status=ContentItem.Status.PUBLISHED))

    counts = defaultdict(int)
    latest_date = None
    for item in published_items:
        dt = item.target_date or item.updated_at.date()
        counts[(dt.year, dt.month)] += 1
        if latest_date is None or dt > latest_date:
            latest_date = dt

    def _build_window(anchor_year, anchor_month):
        keys = []
        y, m = anchor_year, anchor_month
        for _ in range(months):
            keys.append((y, m))
            m -= 1
            if m == 0:
                m = 12
                y -= 1
        keys.reverse()
        return keys

    month_keys = _build_window(today.year, today.month)
    if sum(counts[k] for k in month_keys) == 0 and latest_date is not None:
        month_keys = _build_window(latest_date.year, latest_date.month)

    labels = [date(y, m, 1).strftime("%b %Y") for y, m in month_keys]
    values = [counts[k] for k in month_keys]
    return {"labels": labels, "values": values}

def get_channel_growth_series(user, limit=12):
    stats = list(ChannelStat.objects.filter(user=user).order_by("-recorded_at")[:limit])
    stats.reverse()
    return {
        "labels": [s.recorded_at.strftime("%b %d") for s in stats],
        "subscribers": [s.subscriber_count for s in stats],
        "views": [s.view_count for s in stats],
        "videos": [s.video_count for s in stats],
    }

def serialize_chart_json(payload):
    return json.dumps(payload)
