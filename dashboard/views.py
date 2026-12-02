from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse_lazy, reverse
from django.views import View
from django.views.generic import TemplateView, ListView, CreateView, DetailView, UpdateView, DeleteView
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils.http import url_has_allowed_host_and_scheme
from accounts.models import CustomUser
from .models import ContentItem, ChannelStat, ContentStatusLog
from .forms import (
    ContentItemForm,
    ChannelStatForm,
    QuickStatusUpdateForm,
    YouTubeSyncForm,
    validate_status_business_rules,
)
from .youtube_service import fetch_youtube_channel_stats


def _get_pipeline_status_counts(items):
    """Return a dict mapping each of the 7 ContentItem status keys to its count."""
    counts = {choice[0]: 0 for choice in ContentItem.Status.choices}
    grouped = items.values('status').annotate(total=Count('id'))
    for row in grouped:
        counts[row['status']] = row['total']
    return counts


class CreatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Restricts access exclusively to non-superuser CREATOR accounts."""

    def test_func(self):
        user = self.request.user
        return user.role == CustomUser.Role.CREATOR and not user.is_superuser

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        messages.warning(
            self.request,
            "Access restricted: As an Administrator, you have been redirected to the Admin Dashboard."
        )
        return redirect('admin_dashboard')


class CreatorOwnedContentMixin(CreatorRequiredMixin):
    """Scopes ContentItem object views strictly to records owned by request.user."""

    def get_queryset(self):
        return ContentItem.objects.filter(user=self.request.user)


class RoleRedirectView(LoginRequiredMixin, View):
    """
    Directs authenticated users to their specific role dashboard immediately after login:
    - ADMIN -> /admin-panel/
    - CREATOR -> /creator/
    """
    def get(self, request, *args, **kwargs):
        if request.user.role == CustomUser.Role.ADMIN or request.user.is_superuser:
            return redirect('admin_dashboard')
        return redirect('creator_dashboard')


class CreatorDashboardView(CreatorRequiredMixin, TemplateView):
    """
    Creator Dashboard:
    - Provides a centralized home screen for content creators.
    - Displays YouTube channel stats, 7-stage pipeline breakdown, and recent planned items.
    - Security: Non-creators cannot access by URL.
    """
    template_name = 'dashboard/creator_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        items = ContentItem.objects.filter(user=user)
        stats_qs = ChannelStat.objects.filter(user=user)

        context['status_counts'] = _get_pipeline_status_counts(items)
        context['total_items'] = items.count()
        context['latest_stat'] = stats_qs.first()
        context['stat_history'] = stats_qs[:5]
        context['stat_form'] = ChannelStatForm()
        context['recent_items'] = items[:5]
        return context


class AdminDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    """
    Admin Dashboard:
    - Provides system overview, user count, role distribution, and platform pipeline oversight.
    - Security: Creators cannot open this dashboard by typing its URL.
    """
    template_name = 'dashboard/admin_dashboard.html'

    def test_func(self):
        user = self.request.user
        return user.role == CustomUser.Role.ADMIN or user.is_superuser

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return super().handle_no_permission()
        messages.error(
            self.request,
            "Access Denied: You do not have permission to view the Administrator Dashboard."
        )
        return redirect('creator_dashboard')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_users = CustomUser.objects.all().order_by('-date_joined')
        all_items = ContentItem.objects.select_related('user').order_by('-updated_at')

        context['total_users'] = all_users.count()
        context['total_creators'] = all_users.filter(role=CustomUser.Role.CREATOR).count()
        context['total_admins'] = all_users.filter(role=CustomUser.Role.ADMIN).count()
        context['recent_users'] = all_users[:10]
        context['total_content_items'] = all_items.count()
        context['pipeline_status_counts'] = _get_pipeline_status_counts(all_items)
        context['recent_content_items'] = all_items[:10]
        return context


class ContentPlannerListView(CreatorRequiredMixin, ListView):
    """
    Displays the creator's Content Planner with search, 7-stage status filtering, and sorting.
    Strictly scoped to request.user.
    """
    model = ContentItem
    template_name = 'dashboard/planner_list.html'
    context_object_name = 'items'

    SORT_OPTIONS = {
        'newest': '-created_at',
        'oldest': 'created_at',
        'target_asc': 'target_date',
        'target_desc': '-target_date',
        'title': 'title',
    }

    def get_queryset(self):
        queryset = ContentItem.objects.filter(user=self.request.user).select_related('user')

        query = self.request.GET.get('q', '').strip()
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query)
                | Q(description__icontains=query)
                | Q(niche__icontains=query)
            )

        status = self.request.GET.get('status', '').strip()
        if status in ContentItem.Status.values:
            queryset = queryset.filter(status=status)

        sort_key = self.request.GET.get('sort', 'newest').strip()
        order_field = self.SORT_OPTIONS.get(sort_key, '-created_at')
        return queryset.order_by(order_field, '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_items = ContentItem.objects.filter(user=self.request.user)
        context['status_counts'] = _get_pipeline_status_counts(all_items)
        context['total_items'] = all_items.count()
        context['status_choices'] = ContentItem.Status.choices
        context['current_query'] = self.request.GET.get('q', '').strip()
        context['current_status'] = self.request.GET.get('status', '').strip()
        context['current_sort'] = self.request.GET.get('sort', 'newest').strip()
        return context


class ContentItemCreateView(CreatorRequiredMixin, CreateView):
    """Creates a new ContentItem owned by request.user and records its initial status log."""
    model = ContentItem
    form_class = ContentItemForm
    template_name = 'dashboard/planner_form.html'

    def get_initial(self):
        initial = super().get_initial()
        if self.request.user.niche:
            initial['niche'] = self.request.user.niche
        return initial

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            item = form.save(commit=False)
            item.user = self.request.user
            item.save()
            ContentStatusLog.objects.create(
                content_item=item,
                changed_by=self.request.user,
                from_status='',
                to_status=item.status,
                note='Created in Content Planner',
            )
        messages.success(self.request, f'"{item.title}" has been added to your Content Planner!')
        self.object = item
        return redirect(self.get_success_url())

    def form_invalid(self, form):
        messages.error(self.request, 'Could not save planned video. Please fix the errors below.')
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse('planner_detail', kwargs={'pk': self.object.pk})


class ContentItemDetailView(CreatorOwnedContentMixin, DetailView):
    """Displays a single ContentItem and its stage transition history for the owning creator."""
    model = ContentItem
    template_name = 'dashboard/planner_detail.html'
    context_object_name = 'item'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status_logs'] = self.object.status_logs.select_related('changed_by')
        context['status_choices'] = ContentItem.Status.choices
        return context


class ContentItemUpdateView(CreatorOwnedContentMixin, UpdateView):
    """Updates an existing ContentItem owned by request.user and logs stage transitions."""
    model = ContentItem
    form_class = ContentItemForm
    template_name = 'dashboard/planner_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            previous_status = self.get_object().status
            item = form.save()
            if previous_status != item.status:
                ContentStatusLog.objects.create(
                    content_item=item,
                    changed_by=self.request.user,
                    from_status=previous_status,
                    to_status=item.status,
                    note='Updated via Content Planner edit form',
                )
        messages.success(self.request, f'"{item.title}" has been updated.')
        self.object = item
        return redirect(self.get_success_url())

    def form_invalid(self, form):
        messages.error(self.request, 'Could not update planned video. Please fix the errors below.')
        return super().form_invalid(form)

    def get_success_url(self):
        return reverse('planner_detail', kwargs={'pk': self.object.pk})


class ContentItemStatusUpdateView(CreatorRequiredMixin, View):
    """Quickly updates a ContentItem's production stage while enforcing status/date rules."""

    def post(self, request, pk, *args, **kwargs):
        item = get_object_or_404(ContentItem, pk=pk, user=request.user)
        next_url = request.POST.get('next', '').strip()
        redirect_target = (
            next_url
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()})
            else reverse('planner_detail', kwargs={'pk': item.pk})
        )

        status_form = QuickStatusUpdateForm(request.POST)
        if not status_form.is_valid():
            messages.error(request, 'Invalid production stage selected.')
            return redirect(redirect_target)

        new_status = status_form.cleaned_data['status']

        if new_status == item.status:
            messages.info(request, f'"{item.title}" is already in {item.get_status_display()}.')
            return redirect(redirect_target)

        try:
            validate_status_business_rules(new_status, item.target_date)
        except ValidationError as exc:
            first_error = next(iter(exc.message_dict.values()))[0]
            messages.error(request, f'Cannot change stage to {dict(ContentItem.Status.choices)[new_status]}: {first_error}')
            return redirect(redirect_target)

        old_status = item.status
        with transaction.atomic():
            item.status = new_status
            item.save(update_fields=['status', 'updated_at'])
            ContentStatusLog.objects.create(
                content_item=item,
                changed_by=request.user,
                from_status=old_status,
                to_status=new_status,
                note='Quick stage update',
            )
        messages.success(
            request,
            f'Moved "{item.title}" from {dict(ContentItem.Status.choices)[old_status]} to {item.get_status_display()}.'
        )
        return redirect(redirect_target)


class ContentItemDeleteView(CreatorOwnedContentMixin, DeleteView):
    """Deletes a ContentItem owned by request.user after confirmation."""
    model = ContentItem
    template_name = 'dashboard/planner_confirm_delete.html'
    context_object_name = 'item'
    success_url = reverse_lazy('planner_list')

    def form_valid(self, form):
        title = self.object.title
        response = super().form_valid(form)
        messages.success(self.request, f'"{title}" was removed from your Content Planner.')
        return response


class YouTubeStatsSyncView(CreatorRequiredMixin, View):
    """Fetches public channel statistics from YouTube Data API v3 and saves a dated ChannelStat."""

    def post(self, request, *args, **kwargs):
        submitted_handle = request.POST.get('channel_id', '').strip()
        form = YouTubeSyncForm({'channel_id': submitted_handle or request.user.channel_id})
        if not form.is_valid():
            first_err = next(iter(form.errors.values()))[0]
            messages.error(request, first_err)
            return redirect('creator_dashboard')

        identifier = form.cleaned_data['channel_id']

        data, error = fetch_youtube_channel_stats(identifier)
        if error:
            messages.error(request, error)
            return redirect('creator_dashboard')

        with transaction.atomic():
            if submitted_handle and submitted_handle != request.user.channel_id:
                request.user.channel_id = submitted_handle
                request.user.save(update_fields=['channel_id'])

            ChannelStat.objects.create(
                user=request.user,
                subscriber_count=data['subscriber_count'],
                video_count=data['video_count'],
                view_count=data['view_count'],
            )

            # Populate channel_name automatically if the creator hasn't set one yet
            if data.get('channel_title') and not request.user.channel_name:
                request.user.channel_name = data['channel_title']
                request.user.save(update_fields=['channel_name'])

        messages.success(
            request,
            f"Synced stats for {data.get('channel_title') or identifier}: "
            f"{data['subscriber_count']:,} subscribers, {data['video_count']:,} videos, {data['view_count']:,} views."
        )
        return redirect('creator_dashboard')


class ManualChannelStatCreateView(CreatorRequiredMixin, View):
    """Manual ChannelStat entry fallback (WBS 2.2.6) when API is unavailable."""

    def post(self, request, *args, **kwargs):
        form = ChannelStatForm(request.POST)
        if form.is_valid():
            stat = form.save(commit=False)
            stat.user = request.user
            stat.save()
            messages.success(request, 'Channel statistics snapshot recorded manually.')
        else:
            first_err = next(iter(form.errors.values()))[0]
            messages.error(request, f'Could not record channel stats: {first_err}')
        return redirect('creator_dashboard')
