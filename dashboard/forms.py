from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import ContentItem, ChannelStat


def validate_status_business_rules(status, target_date):
    """
    Shared business-rule validation for ContentItem status and target_date.
    Raises ValidationError with a field-specific dict when violated.
    """
    today = timezone.localdate()
    errors = {}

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

    def clean(self):
        cleaned_data = super().clean()
        status = cleaned_data.get('status')
        target_date = cleaned_data.get('target_date')
        if status:
            validate_status_business_rules(status, target_date)
        return cleaned_data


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

    def clean_view_count(self):
        views = self.cleaned_data.get('view_count')
        if views is not None and views < 0:
            raise ValidationError("Total views cannot be negative.")
        return views
