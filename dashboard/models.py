from django.db import models
from django.conf import settings
from django.core.validators import MinLengthValidator, MinValueValidator
from .validators import validate_status_business_rules


class ChannelStat(models.Model):
    """
    Stores dated historical records of public YouTube channel statistics
    retrieved via the YouTube Data API v3 (Sprint 2 deliverable).
    """
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="channel_stats"
    )
    subscriber_count = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    video_count = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    view_count = models.PositiveBigIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-recorded_at']

    def __str__(self):
        return f"{self.user.username} Stats @ {self.recorded_at.strftime('%Y-%m-%d %H:%M')}"


class ContentItem(models.Model):
    """
    Represents a video idea or planned upload in the creator's production pipeline.
    Implements the 7 production stages defined in the PulzTube proposal.
    """
    class Status(models.TextChoices):
        IDEA = "IDEA", "Idea"
        PLANNING = "PLANNING", "Planning"
        RECORDING = "RECORDING", "Recording"
        EDITING = "EDITING", "Editing"
        READY = "READY", "Ready"
        SCHEDULED = "SCHEDULED", "Scheduled"
        PUBLISHED = "PUBLISHED", "Published"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="content_items"
    )
    title = models.CharField(
        max_length=255,
        validators=[MinLengthValidator(3)],
    )
    description = models.TextField(blank=True)
    niche = models.CharField(max_length=100, blank=True)
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.IDEA
    )
    target_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['user', 'target_date']),
        ]

    def clean(self):
        super().clean()
        validate_status_business_rules(self.status, self.target_date, self.Status.values)

    def __str__(self):
        return f"{self.title} [{self.get_status_display()}]"


class ContentStatusLog(models.Model):
    """
    Records stage transitions for a ContentItem across the 7 production stages
    (supports WBS 5.3 Content Status Tracking and WBS 6.4 Content History).
    """
    content_item = models.ForeignKey(
        ContentItem,
        on_delete=models.CASCADE,
        related_name="status_logs"
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="content_status_logs"
    )
    from_status = models.CharField(
        max_length=15,
        choices=ContentItem.Status.choices,
        blank=True
    )
    to_status = models.CharField(
        max_length=15,
        choices=ContentItem.Status.choices
    )
    note = models.CharField(max_length=255, blank=True)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        if self.from_status:
            return f"{self.content_item.title}: {self.from_status} -> {self.to_status}"
        return f"{self.content_item.title}: Created as {self.to_status}"
