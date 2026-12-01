from django.shortcuts import redirect
from django.urls import reverse_lazy, reverse
from django.views import View
from django.views.generic import TemplateView, ListView, CreateView, DetailView
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib import messages
from django.db.models import Count, Q
from accounts.models import CustomUser
from .models import ContentItem, ChannelStat, ContentStatusLog
from .forms import ContentItemForm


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
            return redirect('login')
        messages.warning(
            self.request,
            "Access restricted: As an Administrator, you have been redirected to the Admin Dashboard."
        )
        return redirect('admin_dashboard')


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
    - Displays channel info, pipeline breakdown across 7 stages, and upcoming items.
    - Security: Non-creators cannot access by URL.
    """
    template_name = 'dashboard/creator_dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        items = ContentItem.objects.filter(user=user)
        latest_stat = ChannelStat.objects.filter(user=user).first()

        context['status_counts'] = _get_pipeline_status_counts(items)
        context['total_items'] = items.count()
        context['latest_stat'] = latest_stat
        context['recent_items'] = items[:5]
        return context


class AdminDashboardView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    """
    Admin Dashboard:
    - Provides system overview, user count, role distribution, and management metrics.
    - Security: Creators cannot open this dashboard by typing its URL.
    """
    template_name = 'dashboard/admin_dashboard.html'

    def test_func(self):
        user = self.request.user
        return user.role == CustomUser.Role.ADMIN or user.is_superuser

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect('login')
        messages.error(
            self.request,
            "Access Denied: You do not have permission to view the Administrator Dashboard."
        )
        return redirect('creator_dashboard')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_users = CustomUser.objects.all().order_by('-date_joined')

        context['total_users'] = all_users.count()
        context['total_creators'] = all_users.filter(role=CustomUser.Role.CREATOR).count()
        context['total_admins'] = all_users.filter(role=CustomUser.Role.ADMIN).count()
        context['recent_users'] = all_users[:10]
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
        queryset = ContentItem.objects.filter(user=self.request.user)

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

    def form_valid(self, form):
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


class ContentItemDetailView(CreatorRequiredMixin, DetailView):
    """Displays a single ContentItem and its stage transition history for the owning creator."""
    model = ContentItem
    template_name = 'dashboard/planner_detail.html'
    context_object_name = 'item'

    def get_queryset(self):
        return ContentItem.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status_logs'] = self.object.status_logs.select_related('changed_by')
        context['status_choices'] = ContentItem.Status.choices
        return context
