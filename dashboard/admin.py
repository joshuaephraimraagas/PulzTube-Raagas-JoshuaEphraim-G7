from django.contrib import admin
from .models import (
    ChannelStat,
    ContentItem,
    ContentStatusLog,
    AIEvaluation,
    CreatorGoal,
    Reminder,
)

@admin.register(ChannelStat)
class ChannelStatAdmin(admin.ModelAdmin):
    list_display = ['user', 'subscriber_count', 'video_count', 'view_count', 'recorded_at']
    list_filter = ['recorded_at']
    search_fields = ['user__username', 'user__channel_name']

@admin.register(ContentItem)
class ContentItemAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'status', 'niche', 'target_date', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['title', 'user__username', 'description']

@admin.register(ContentStatusLog)
class ContentStatusLogAdmin(admin.ModelAdmin):
    list_display = ['content_item', 'changed_by', 'from_status', 'to_status', 'changed_at']
    list_filter = ['to_status', 'changed_at']
    search_fields = ['content_item__title', 'changed_by__username', 'note']

@admin.register(AIEvaluation)
class AIEvaluationAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'evaluation_type', 'score', 'used_fallback', 'created_at']
    list_filter = ['evaluation_type', 'used_fallback', 'created_at']
    search_fields = ['title', 'user__username']

@admin.register(CreatorGoal)
class CreatorGoalAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'category', 'current_value', 'target_value', 'status', 'deadline']
    list_filter = ['category', 'status']
    search_fields = ['title', 'user__username']

@admin.register(Reminder)
class ReminderAdmin(admin.ModelAdmin):
    list_display = ['title', 'user', 'reminder_type', 'due_date', 'is_dismissed']
    list_filter = ['reminder_type', 'is_dismissed', 'due_date']
    search_fields = ['title', 'user__username']
