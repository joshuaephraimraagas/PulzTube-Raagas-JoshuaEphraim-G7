from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView, UpdateView
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeView,
    PasswordChangeDoneView,
    PasswordResetView,
    PasswordResetDoneView,
    PasswordResetConfirmView,
    PasswordResetCompleteView,
)
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.contrib.auth import logout, get_user
from django.db import transaction
from django.views import View

from .models import CustomUser
from .forms import (
    CustomUserRegistrationForm,
    UserProfileUpdateForm,
    CustomLoginForm,
    CustomPasswordChangeForm,
    CustomPasswordResetForm,
    CustomSetPasswordForm,
    AccountDeleteConfirmForm,
)

class SignUpView(CreateView):
    form_class = CustomUserRegistrationForm
    template_name = 'registration/signup.html'
    success_url = reverse_lazy('login')

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('role_redirect')
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.save(commit=False)
        user.role = CustomUser.Role.CREATOR
        user.save()
        messages.success(
            self.request,
            f"Account created successfully for {user.username}! You can now log in."
        )
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Registration failed. Please check the form errors below."
        )
        return super().form_invalid(form)

class CustomLoginView(LoginView):
    form_class = CustomLoginForm
    template_name = 'registration/login.html'
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        user = self.request.user
        display_name = user.first_name if user.first_name else user.username
        messages.success(self.request, f"Welcome back, {display_name}!")
        return response

    def form_invalid(self, form):
        messages.error(
            self.request,
            "Invalid username or password. Please verify your credentials and try again."
        )
        return super().form_invalid(form)

class CustomLogoutView(View):
    http_method_names = ['post', 'options']

    def post(self, request, *args, **kwargs):
        logout(request)
        messages.info(request, "You have been successfully logged out.")
        return redirect('login')

class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = 'accounts/profile.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['user_profile'] = self.request.user
        return context

class ProfileEditView(LoginRequiredMixin, UpdateView):
    model = CustomUser
    form_class = UserProfileUpdateForm
    template_name = 'accounts/profile_edit.html'
    success_url = reverse_lazy('profile')

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, "Your profile has been updated successfully!")
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, "Could not update profile. Please correct the errors below.")
        return super().form_invalid(form)

class CustomPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    form_class = CustomPasswordChangeForm
    template_name = 'registration/password_change_form.html'
    success_url = reverse_lazy('profile')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Your password has been changed successfully.")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Could not change password. Please fix the errors below.")
        return super().form_invalid(form)

class CustomPasswordChangeDoneView(LoginRequiredMixin, PasswordChangeDoneView):
    template_name = 'registration/password_change_done.html'

class CustomPasswordResetView(PasswordResetView):
    form_class = CustomPasswordResetForm
    template_name = 'registration/password_reset_form.html'
    email_template_name = 'registration/password_reset_email.html'
    subject_template_name = 'registration/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')

    def form_valid(self, form):
        messages.info(
            self.request,
            "If an account exists with that email, a password reset link has been sent.",
        )
        return super().form_valid(form)

class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'registration/password_reset_done.html'

class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    form_class = CustomSetPasswordForm
    template_name = 'registration/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')

    def form_valid(self, form):
        messages.success(self.request, "Your password has been reset. You can now log in.")
        return super().form_valid(form)

class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'registration/password_reset_complete.html'

class AccountDeleteView(LoginRequiredMixin, View):
    template_name = 'accounts/account_confirm_delete.html'

    def get(self, request, *args, **kwargs):
        form = AccountDeleteConfirmForm(user=request.user)
        return render(request, self.template_name, {'form': form})

    def post(self, request, *args, **kwargs):
        form = AccountDeleteConfirmForm(user=request.user, data=request.POST)
        if not form.is_valid():
            messages.error(request, "Account deletion failed. Please enter your correct current password.")
            return render(request, self.template_name, {'form': form})

        username = request.user.username
        user_to_delete = request.user
        with transaction.atomic():
            logout(request)
            user_to_delete.delete()

        messages.success(request, f"Account '{username}' and all associated data have been permanently deleted.")
        return redirect('login')

def csrf_failure(request, reason=""):
    is_authenticated_session = get_user(request).is_authenticated
    return render(
        request,
        '403_csrf.html',
        {
            'reason': reason,
            'is_authenticated_session': is_authenticated_session,
        },
        status=403,
    )
