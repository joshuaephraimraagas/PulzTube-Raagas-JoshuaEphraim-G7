from django import forms
from django.core.exceptions import ValidationError
from .models import ContentItem, ChannelStat, CreatorGoal, Reminder
from .validators import validate_status_business_rules as _validate_status_rules

MAX_THUMBNAIL_BYTES = 5 * 1024 * 1024

def _clean_non_negative_int(value, label):
    if value is None:
        raise ValidationError(f"{label} is required.")
    if value < 0:
        raise ValidationError(f"{label} cannot be negative.")
    return value

def validate_status_business_rules(status, target_date):
    _validate_status_rules(status, target_date, ContentItem.Status.values)

class ContentItemForm(forms.ModelForm):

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
        target_date = cleaned_data.get('target_date')
        title = cleaned_data.get('title')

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
    status = forms.ChoiceField(choices=ContentItem.Status.choices)

class YouTubeSyncForm(forms.Form):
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

class NicheEvaluationForm(forms.Form):
    niche = forms.CharField(
        max_length=120,
        min_length=2,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Beginner Python Tutorials, Budget PC Gaming, Home Coffee Brewing',
        }),
    )
    target_audience = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. College students, aspiring developers, casual gamers',
        }),
    )
    upload_frequency = forms.CharField(
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. 1 video per week + 2 Shorts',
        }),
    )
    channel_goal = forms.CharField(
        max_length=180,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Reach 1,000 subscribers in 6 months',
        }),
    )

class ContentEvaluationForm(forms.Form):
    title = forms.CharField(
        max_length=200,
        min_length=3,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your planned or existing video title',
        }),
    )
    niche = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Tech Tutorials, Gaming, Education',
        }),
    )
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 4,
            'placeholder': 'Paste your video description, hook, or main talking points...',
        }),
    )
    thumbnail_concept = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Describe your planned thumbnail visual and text overlay',
        }),
    )
    keywords = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Comma-separated keywords, e.g. python tutorial, django beginner',
        }),
    )

class TitleEvaluationForm(forms.Form):
    title = forms.CharField(
        max_length=200,
        min_length=3,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. How to Start a YouTube Channel With Zero Equipment',
        }),
    )
    niche = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Tech, Gaming, Vlogs',
        }),
    )
    target_audience = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. First-time creators',
        }),
    )

class ThumbnailEvaluationForm(forms.Form):
    video_title = forms.CharField(
        max_length=200,
        min_length=3,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Title of the video this thumbnail is for',
        }),
    )
    thumbnail_text = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. STOP DOING THIS! (keep to 2-4 words)',
        }),
    )
    color_scheme = forms.CharField(
        max_length=120,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Dark navy background, bright yellow text, red arrow',
        }),
    )
    visual_description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Describe the main subject, facial expression, and layout...',
        }),
    )
    thumbnail_image = forms.ImageField(
        required=False,
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    def clean_thumbnail_image(self):
        image = self.cleaned_data.get('thumbnail_image')
        if image and hasattr(image, 'size') and image.size > MAX_THUMBNAIL_BYTES:
            raise ValidationError("Thumbnail image must be 5 MB or smaller.")
        return image

class KeywordRecommendationForm(forms.Form):
    topic = forms.CharField(
        max_length=200,
        min_length=3,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Budget desk setup for students',
        }),
    )
    niche = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Tech & Productivity',
        }),
    )
    target_audience = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Beginner YouTubers, students',
        }),
    )

class ContentIdeaGeneratorForm(forms.Form):
    niche = forms.CharField(
        max_length=120,
        min_length=2,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Tech Tutorials, Study Vlogs, Indie Gaming',
        }),
    )
    interests = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Specific sub-topics or angles you enjoy covering',
        }),
    )
    content_format = forms.ChoiceField(
        required=False,
        choices=[
            ('', 'Any Mix (Tutorials, Lists, Shorts, Challenges)'),
            ('Step-by-Step Tutorial', 'Step-by-Step Tutorial'),
            ('Listicle / Top Tips', 'Listicle / Top Tips'),
            ('YouTube Shorts', 'YouTube Shorts'),
            ('Challenge / Case Study', 'Challenge / Case Study'),
            ('Product / Tool Review', 'Product / Tool Review'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    goal = forms.CharField(
        max_length=180,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g. Attract beginner subscribers or boost consistency',
        }),
    )

class GrowthRecommendationForm(forms.Form):
    focus_area = forms.CharField(
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Optional focus (e.g. improving CTR, sticking to weekly uploads)',
        }),
    )

class CreatorGoalForm(forms.ModelForm):
    class Meta:
        model = CreatorGoal
        fields = ('title', 'category', 'target_value', 'current_value', 'unit', 'deadline', 'status', 'notes')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Publish 4 videos this month'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'target_value': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'current_value': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'unit': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. videos, weeks, subscribers'}),
            'deadline': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Optional strategy notes or milestones...'}),
        }

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if len(title) < 3:
            raise ValidationError("Goal title must be at least 3 characters long.")
        return title

    def clean_target_value(self):
        val = self.cleaned_data.get('target_value')
        if val is None or val < 1:
            raise ValidationError("Target value must be at least 1.")
        return val

    def clean_current_value(self):
        return _clean_non_negative_int(self.cleaned_data.get('current_value'), "Current progress")

class GoalProgressForm(forms.Form):
    current_value = forms.IntegerField(min_value=0)

class ReminderForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields['content_item'].queryset = ContentItem.objects.filter(user=user)
        self.fields['content_item'].required = False
        self.fields['content_item'].empty_label = "Optional: Link to a planned video"

    class Meta:
        model = Reminder
        fields = ('title', 'reminder_type', 'due_date', 'content_item', 'notes')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Record B-roll for Friday upload'}),
            'reminder_type': forms.Select(attrs={'class': 'form-select'}),
            'due_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'content_item': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Optional reminder details...'}),
        }

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if len(title) < 3:
            raise ValidationError("Reminder title must be at least 3 characters long.")
        return title

class QuickScheduleForm(forms.Form):
    content_item = forms.ModelChoiceField(
        queryset=ContentItem.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
    )
    target_date = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control form-control-sm', 'type': 'date'}),
    )
    mark_scheduled = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields['content_item'].queryset = ContentItem.objects.filter(user=user).order_by('-updated_at')
