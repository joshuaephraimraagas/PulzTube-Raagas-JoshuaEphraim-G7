from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import ContentItem, ChannelStat


def _clean_non_negative_int(value, label):
    """Shared server-side validator ensuring numeric stats are present and non-negative."""
    if value is None:
        raise ValidationError(f"{label} is required.")
    if value < 0:
        raise ValidationError(f"{label} cannot be negative.")
    return value


def validate_status_business_rules(status, target_date):
    """
    Shared business-rule validation for ContentItem status and target_date.
    Raises ValidationError with a field-specific dict when violated.
    """
    today = timezone.localdate()
    errors = {}

    if status not in ContentItem.Status.values:
        errors['status'] = "Invalid production stage selected."

    if status == ContentItem.Status.SCHEDULED:
        if not target_date:
            errors['target_date'] = "Scheduled videos must have a target upload date."
        elif target_date < today:
            errors['target_date'] = "Target upload date for a Scheduled video cannot be in the past."

    if status == ContentItem.Status.PUBLISHED and target_date and target_date > today:
        errors['target_date'] = "A Published video cannot have a future target upload date."

    if errors:
        raise ValidationError(errors)


class ContentItemForm(forms.ModelForm):
    """Form for creating and editing planned YouTube video items."""

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    class Meta:
        model = ContentItem
        fields = ('title', 'niche', 'status', 'target_date', 'description')
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. 5 Mistakes Beginner YouTubers Make in 2026',
            }),
            'niche': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Tech Tutorials, Gaming, Vlogs',
            }),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'target_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Outline your video hook, key talking points, CTA, or production notes...',
            }),
        }

    def clean_title(self):
        title = self.cleaned_data.get('title', '').strip()
        if len(title) < 3:
            raise ValidationError("Video title must be at least 3 characters long.")
        return title

    def clean_niche(self):
        niche = self.cleaned_data.get('niche', '').strip()
        if niche and len(niche) < 2:
            raise ValidationError("Niche must be at least 2 characters if specified.")
        return niche

    def clean_description(self):
        return (self.cleaned_data.get('description') or '').strip()

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get('status')
        target_date = cleaned_data.get('target_date')
        title = cleaned_data.get('title')

        if status:
            validate_status_business_rules(status, target_date)

        # Prevent duplicate video plan with the same title on the same target upload date
        if self.user and title and target_date:
            qs = ContentItem.objects.filter(
                user=self.user,
                title__iexact=title,
                target_date=target_date,
            )
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(
                    "You already have a planned video with this title scheduled for that target date."
                )

        return cleaned_data


class QuickStatusUpdateForm(forms.Form):
    """Validates quick 7-stage status transition requests."""
    status = forms.ChoiceField(choices=ContentItem.Status.choices)


class YouTubeSyncForm(forms.Form):
    """Validates a YouTube @handle, Channel ID, or channel URL before calling the API."""
    channel_id = forms.CharField(
        max_length=100,
        required=True,
        error_messages={
            'required': "Please enter a YouTube @handle (e.g. @vogn505) or Channel ID.",
            'max_length': "YouTube handle or Channel ID must be 100 characters or fewer.",
        },
    )

    def clean_channel_id(self):
        value = (self.cleaned_data.get('channel_id') or '').strip()
        if not value:
            raise ValidationError("Please enter a YouTube @handle (e.g. @vogn505) or Channel ID.")
        if ' ' in value:
            raise ValidationError("YouTube handle or Channel ID cannot contain spaces.")
        return value


class ChannelStatForm(forms.ModelForm):
    """Manual channel statistics fallback form (WBS 2.2.6)."""

    class Meta:
        model = ChannelStat
        fields = ('subscriber_count', 'video_count', 'view_count')
        widgets = {
            'subscriber_count': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'video_count': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'view_count': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
        }

    def clean_subscriber_count(self):
        return _clean_non_negative_int(self.cleaned_data.get('subscriber_count'), "Subscribers")

    def clean_video_count(self):
        return _clean_non_negative_int(self.cleaned_data.get('video_count'), "Total videos")

    def clean_view_count(self):
        return _clean_non_negative_int(self.cleaned_data.get('view_count'), "Total views")
