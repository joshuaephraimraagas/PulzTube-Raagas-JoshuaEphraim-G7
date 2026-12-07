import re
from django import forms
from django.contrib.auth.forms import (
    UserCreationForm,
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)
from django.core.exceptions import ValidationError
from .models import CustomUser

PHONE_PATTERN = re.compile(r'^[+\d][\d\s\-()]{6,19}$')
CHANNEL_HANDLE_OR_ID_PATTERN = re.compile(r'^(@[A-Za-z0-9._-]{2,99}|UC[A-Za-z0-9_-]{18,98})$')
MAX_PROFILE_PHOTO_BYTES = 5 * 1024 * 1024

def _clean_required_person_name(value, label):
    cleaned = (value or '').strip()
    if not cleaned:
        raise ValidationError(f"{label} is required.")
    return cleaned

def _clean_optional_phone(value):
    cleaned = (value or '').strip()
    if cleaned and not PHONE_PATTERN.match(cleaned):
        raise ValidationError("Enter a valid contact number (7-20 digits, optional +, spaces, or hyphens).")
    return cleaned

class CustomUserRegistrationForm(UserCreationForm):
    first_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    last_name = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Last Name'})
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'name@example.com'})
    )
    channel_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. CodePulse Gaming'})
    )
    niche = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Gaming, Tech, Education'})
    )
    contact_number = forms.CharField(
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+63 912 345 6789'})
    )

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = (
            'username',
            'email',
            'first_name',
            'last_name',
            'channel_name',
            'niche',
            'contact_number',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name in ['username', 'password1', 'password2']:
            if field_name in self.fields:
                self.fields[field_name].widget.attrs.update({'class': 'form-control'})

    def clean_first_name(self):
        return _clean_required_person_name(self.cleaned_data.get('first_name'), "First name")

    def clean_last_name(self):
        return _clean_required_person_name(self.cleaned_data.get('last_name'), "Last name")

    def clean_channel_name(self):
        return (self.cleaned_data.get('channel_name') or '').strip()

    def clean_niche(self):
        return (self.cleaned_data.get('niche') or '').strip()

    def clean_contact_number(self):
        return _clean_optional_phone(self.cleaned_data.get('contact_number'))

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        if CustomUser.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

class UserProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = (
            'first_name',
            'last_name',
            'email',
            'channel_name',
            'channel_id',
            'niche',
            'content_interests',
            'contact_number',
            'profile_photo',
        )
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'channel_name': forms.TextInput(attrs={'class': 'form-control'}),
            'channel_id': forms.TextInput(attrs={'class': 'form-control', 'placeholder': '@handle or Channel ID'}),
            'niche': forms.TextInput(attrs={'class': 'form-control'}),
            'content_interests': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'contact_number': forms.TextInput(attrs={'class': 'form-control'}),
            'profile_photo': forms.FileInput(attrs={'class': 'form-control'}),
        }

    def clean_first_name(self):
        return (self.cleaned_data.get('first_name') or '').strip()

    def clean_last_name(self):
        return (self.cleaned_data.get('last_name') or '').strip()

    def clean_channel_name(self):
        return (self.cleaned_data.get('channel_name') or '').strip()

    def clean_niche(self):
        return (self.cleaned_data.get('niche') or '').strip()

    def clean_content_interests(self):
        return (self.cleaned_data.get('content_interests') or '').strip()

    def clean_contact_number(self):
        return _clean_optional_phone(self.cleaned_data.get('contact_number'))

    def clean_channel_id(self):
        channel_id = (self.cleaned_data.get('channel_id') or '').strip()
        if not channel_id:
            return ''
        if ' ' in channel_id:
            raise ValidationError("YouTube handle or Channel ID cannot contain spaces.")
        if 'youtube.com/' in channel_id or 'youtu.be/' in channel_id:
            return channel_id
        if not CHANNEL_HANDLE_OR_ID_PATTERN.match(channel_id):
            raise ValidationError("Enter a valid @handle (e.g., @fragpulzyt), UC... Channel ID, or YouTube URL.")
        return channel_id

    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        if photo and hasattr(photo, 'size') and photo.size > MAX_PROFILE_PHOTO_BYTES:
            raise ValidationError("Profile photo must be 5 MB or smaller.")
        return photo

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError("Email address is required.")
        if CustomUser.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("An account with this email address already exists.")
        return email

class CustomLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your username'
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your password'
        })

class CustomPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        placeholders = {
            'old_password': 'Enter your current password',
            'new_password1': 'Enter your new password',
            'new_password2': 'Confirm your new password',
        }
        for field_name, placeholder in placeholders.items():
            if field_name in self.fields:
                self.fields[field_name].widget.attrs.update({
                    'class': 'form-control',
                    'placeholder': placeholder,
                })

class AccountDeleteConfirmForm(forms.Form):
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your password to confirm deletion',
        }),
        label="Current Password",
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data.get('password', '')
        if not self.user.check_password(password):
            raise ValidationError("Incorrect password. Account deletion cancelled.")
        return password

class CustomPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your registered email address',
        })

class CustomSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['new_password1'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter your new password',
        })
        self.fields['new_password2'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Confirm your new password',
        })
