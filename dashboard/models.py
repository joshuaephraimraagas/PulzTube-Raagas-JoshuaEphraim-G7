from django.db import models
from django.conf import settings
from django.core.validators import MinLengthValidator, MinValueValidator
from .validators import validate_status_business_rules

class ChannelStat(models.Model):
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

class AIEvaluation(models.Model):
    class EvaluationType(models.TextChoices):
        NICHE = "NICHE", "Niche Evaluation"
        CONTENT = "CONTENT", "Content Evaluation"
        TITLE = "TITLE", "Title Evaluation"
        THUMBNAIL = "THUMBNAIL", "Thumbnail Evaluation"
        KEYWORDS = "KEYWORDS", "Keyword & Tag Recommendations"
        IDEAS = "IDEAS", "Content Idea Generator"
        GROWTH = "GROWTH", "Growth Recommendations"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="ai_evaluations",
    )
    evaluation_type = models.CharField(
        max_length=20,
        choices=EvaluationType.choices,
    )
    title = models.CharField(
        max_length=255,
        validators=[MinLengthValidator(2)],
    )
    input_payload = models.JSONField(default=dict)
    result_payload = models.JSONField(default=dict)
    score = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        validators=[MinValueValidator(0)],
    )
    used_fallback = models.BooleanField(default=False)
    thumbnail_image = models.ImageField(
        upload_to="thumbnails/",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'evaluation_type']),
            models.Index(fields=['user', 'created_at']),
        ]

    def __str__(self):
        return f"{self.get_evaluation_type_display()}: {self.title}"

class CreatorGoal(models.Model):
    class Category(models.TextChoices):
        UPLOADS = "UPLOADS", "Monthly Uploads"
        CONSISTENCY = "CONSISTENCY", "Upload Consistency"
        SUBSCRIBERS = "SUBSCRIBERS", "Subscriber Milestone"
        QUALITY = "QUALITY", "Content Quality"
        CUSTOM = "CUSTOM", "Custom Goal"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        PAUSED = "PAUSED", "Paused"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="creator_goals",
    )
    title = models.CharField(
        max_length=200,
        validators=[MinLengthValidator(3)],
    )
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.UPLOADS,
    )
    target_value = models.PositiveIntegerField(
        default=4,
        validators=[MinValueValidator(1)],
    )
    current_value = models.PositiveIntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    unit = models.CharField(
        max_length=50,
        default="videos",
    )
    deadline = models.DateField(blank=True, null=True)
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['status', 'deadline', '-created_at']
        indexes = [
            models.Index(fields=['user', 'status']),
        ]

    @property
    def progress_percent(self):
        if self.target_value <= 0:
            return 0
        return min(100, int(round((self.current_value / self.target_value) * 100)))

    def save(self, *args, **kwargs):
        if self.current_value >= self.target_value and self.status == self.Status.ACTIVE:
            self.status = self.Status.COMPLETED
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} ({self.current_value}/{self.target_value} {self.unit})"

class Reminder(models.Model):
    class ReminderType(models.TextChoices):
        UPCOMING_UPLOAD = "UPCOMING_UPLOAD", "Upcoming Upload"
        OVERDUE_TASK = "OVERDUE_TASK", "Overdue Task"
        UNFINISHED_CONTENT = "UNFINISHED_CONTENT", "Unfinished Content"
        SCHEDULED_ACTIVITY = "SCHEDULED_ACTIVITY", "Scheduled Activity"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reminders",
    )
    content_item = models.ForeignKey(
        ContentItem,
        on_delete=models.CASCADE,
        related_name="reminders",
        blank=True,
        null=True,
    )
    title = models.CharField(
        max_length=200,
        validators=[MinLengthValidator(3)],
    )
    reminder_type = models.CharField(
        max_length=25,
        choices=ReminderType.choices,
        default=ReminderType.SCHEDULED_ACTIVITY,
    )
    due_date = models.DateField()
    notes = models.TextField(blank=True)
    is_dismissed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['is_dismissed', 'due_date', '-created_at']
        indexes = [
            models.Index(fields=['user', 'is_dismissed', 'due_date']),
        ]

    def __str__(self):
        return f"{self.title} (Due {self.due_date})"
