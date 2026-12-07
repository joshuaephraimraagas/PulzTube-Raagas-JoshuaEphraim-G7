from datetime import timedelta
from django.utils import timezone
from .models import ContentItem, Reminder

def creator_alerts_context(request):
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or user.is_superuser or getattr(user, "role", "") != "CREATOR":
        return {"nav_alert_count": 0}

    today = timezone.localdate()
    upcoming_cutoff = today + timedelta(days=7)

    overdue_items = ContentItem.objects.filter(
        user=user,
        target_date__lt=today,
    ).exclude(status=ContentItem.Status.PUBLISHED).count()

    upcoming_items = ContentItem.objects.filter(
        user=user,
        target_date__gte=today,
        target_date__lte=upcoming_cutoff,
    ).exclude(status=ContentItem.Status.PUBLISHED).count()

    active_custom = Reminder.objects.filter(
        user=user,
        is_dismissed=False,
        due_date__lte=upcoming_cutoff,
    ).count()

    return {"nav_alert_count": overdue_items + upcoming_items + active_custom}
