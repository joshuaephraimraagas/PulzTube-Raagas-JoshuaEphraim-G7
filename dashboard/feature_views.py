import calendar
from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, TemplateView, UpdateView

from .ai_service import (
    analyze_thumbnail_image,
    evaluate_content,
    evaluate_niche,
    evaluate_thumbnail,
    evaluate_title,
    generate_content_ideas,
    generate_growth_recommendations,
    recommend_keywords,
)
from .analytics import (
    compute_consistency_streak,
    compute_creator_milestones,
    get_channel_growth_series,
    get_creator_alerts,
    get_monthly_upload_series,
    serialize_chart_json,
)
from .forms import (
    ContentEvaluationForm,
    ContentIdeaGeneratorForm,
    CreatorGoalForm,
    GoalProgressForm,
    GrowthRecommendationForm,
    KeywordRecommendationForm,
    NicheEvaluationForm,
    QuickScheduleForm,
    ReminderForm,
    ThumbnailEvaluationForm,
    TitleEvaluationForm,
    validate_status_business_rules,
)
from .models import AIEvaluation, ChannelStat, ContentItem, ContentStatusLog, CreatorGoal, Reminder
from .views import CreatorRequiredMixin, _get_pipeline_status_counts

class CreatorOwnedEvaluationMixin(CreatorRequiredMixin):
    def get_queryset(self):
        return AIEvaluation.objects.filter(user=self.request.user)

class CreatorOwnedGoalMixin(CreatorRequiredMixin):
    def get_queryset(self):
        return CreatorGoal.objects.filter(user=self.request.user)

class CreatorOwnedReminderMixin(CreatorRequiredMixin):
    def get_queryset(self):
        return Reminder.objects.filter(user=self.request.user)

class AIToolsHubView(CreatorRequiredMixin, TemplateView):
    template_name = "dashboard/ai_hub.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["recent_evaluations"] = AIEvaluation.objects.filter(user=self.request.user)[:6]
        return context

class _BaseAIToolView(CreatorRequiredMixin, View):
    template_name = "dashboard/ai_tool.html"
    form_class = None
    evaluation_type = None
    tool_title = ""
    tool_subtitle = ""
    tool_icon = "bi-stars"
    submit_label = "Run AI Evaluation"
    has_file_upload = False

    def get_initial(self, request):
        return {}

    def run_evaluation(self, request, form):
        raise NotImplementedError

    def _build_context(self, request, form, latest_eval=None):
        recent = AIEvaluation.objects.filter(
            user=request.user,
            evaluation_type=self.evaluation_type,
        )[:5]
        return {
            "form": form,
            "latest_eval": latest_eval,
            "recent_evals": recent,
            "tool_title": self.tool_title,
            "tool_subtitle": self.tool_subtitle,
            "tool_icon": self.tool_icon,
            "submit_label": self.submit_label,
            "evaluation_type": self.evaluation_type,
            "has_file_upload": self.has_file_upload,
        }

    def get(self, request, *args, **kwargs):
        form = self.form_class(initial=self.get_initial(request))
        latest = AIEvaluation.objects.filter(
            user=request.user,
            evaluation_type=self.evaluation_type,
        ).first()
        return render(request, self.template_name, self._build_context(request, form, latest))

    def post(self, request, *args, **kwargs):
        form = self.form_class(request.POST, request.FILES if self.has_file_upload else None)
        if not form.is_valid():
            messages.error(request, "Please fix the form errors below before running the evaluation.")
            return render(request, self.template_name, self._build_context(request, form))

        title, input_payload, result_payload, used_fallback, fallback_note, thumb_file = self.run_evaluation(request, form)
        score = result_payload.get("score") if isinstance(result_payload, dict) else None

        with transaction.atomic():
            saved = AIEvaluation.objects.create(
                user=request.user,
                evaluation_type=self.evaluation_type,
                title=title[:255],
                input_payload=input_payload,
                result_payload=result_payload,
                score=score if isinstance(score, int) else None,
                used_fallback=used_fallback,
                thumbnail_image=thumb_file,
            )

        if used_fallback:
            messages.info(
                request,
                f"{self.tool_title} saved using PulzTube's built-in rule-based fallback. ({fallback_note})",
            )
        else:
            messages.success(request, f"{self.tool_title} completed via Groq AI and saved to your history!")
        return redirect("ai_evaluation_detail", pk=saved.pk)

class NicheEvaluationView(_BaseAIToolView):
    form_class = NicheEvaluationForm
    evaluation_type = AIEvaluation.EvaluationType.NICHE
    tool_title = "Niche Evaluation"
    tool_subtitle = "Assess competition level, audience potential, consistency needs, and sub-niche opportunities."
    tool_icon = "bi-bullseye"
    submit_label = "Evaluate Niche"

    def get_initial(self, request):
        return {"niche": request.user.niche} if request.user.niche else {}

    def run_evaluation(self, request, form):
        cd = form.cleaned_data
        result, fallback, note = evaluate_niche(
            niche=cd["niche"],
            target_audience=cd.get("target_audience", ""),
            upload_frequency=cd.get("upload_frequency", ""),
            channel_goal=cd.get("channel_goal", ""),
        )
        return cd["niche"], cd, result, fallback, note, None

class ContentEvaluationView(_BaseAIToolView):
    form_class = ContentEvaluationForm
    evaluation_type = AIEvaluation.EvaluationType.CONTENT
    tool_title = "Content Evaluation"
    tool_subtitle = "Get structured AI feedback across your title, description, thumbnail concept, and keywords."
    tool_icon = "bi-file-earmark-check"
    submit_label = "Evaluate Content"

    def get_initial(self, request):
        return {"niche": request.user.niche} if request.user.niche else {}

    def run_evaluation(self, request, form):
        cd = form.cleaned_data
        result, fallback, note = evaluate_content(
            title=cd["title"],
            description=cd.get("description", ""),
            niche=cd.get("niche", ""),
            thumbnail_concept=cd.get("thumbnail_concept", ""),
            keywords=cd.get("keywords", ""),
        )
        return cd["title"], cd, result, fallback, note, None

class TitleEvaluationView(_BaseAIToolView):
    form_class = TitleEvaluationForm
    evaluation_type = AIEvaluation.EvaluationType.TITLE
    tool_title = "Title Evaluation"
    tool_subtitle = "Optimize your video titles for clarity, click-through appeal, and audience relevance."
    tool_icon = "bi-type-h1"
    submit_label = "Evaluate Title"

    def get_initial(self, request):
        return {"niche": request.user.niche} if request.user.niche else {}

    def run_evaluation(self, request, form):
        cd = form.cleaned_data
        result, fallback, note = evaluate_title(
            title=cd["title"],
            niche=cd.get("niche", ""),
            target_audience=cd.get("target_audience", ""),
        )
        return cd["title"], cd, result, fallback, note, None

class ThumbnailEvaluationView(_BaseAIToolView):
    form_class = ThumbnailEvaluationForm
    evaluation_type = AIEvaluation.EvaluationType.THUMBNAIL
    tool_title = "Thumbnail Evaluation"
    tool_subtitle = "Evaluate readability, visual clarity, color contrast, and legibility — with optional image upload."
    tool_icon = "bi-image"
    submit_label = "Evaluate Thumbnail"
    has_file_upload = True

    def run_evaluation(self, request, form):
        cd = form.cleaned_data
        thumb_file = cd.get("thumbnail_image")
        metrics = analyze_thumbnail_image(thumb_file) if thumb_file else {}
        result, fallback, note = evaluate_thumbnail(
            video_title=cd["video_title"],
            thumbnail_text=cd.get("thumbnail_text", ""),
            color_scheme=cd.get("color_scheme", ""),
            visual_description=cd.get("visual_description", ""),
            image_metrics=metrics,
        )
        payload = {
            "video_title": cd["video_title"],
            "thumbnail_text": cd.get("thumbnail_text", ""),
            "color_scheme": cd.get("color_scheme", ""),
            "visual_description": cd.get("visual_description", ""),
            "image_metrics": metrics,
        }
        return cd["video_title"], payload, result, fallback, note, thumb_file

class KeywordRecommendationView(_BaseAIToolView):
    form_class = KeywordRecommendationForm
    evaluation_type = AIEvaluation.EvaluationType.KEYWORDS
    tool_title = "Keyword & Tag Recommendations"
    tool_subtitle = "Discover primary keywords, long-tail search phrases, and YouTube tags for your topic."
    tool_icon = "bi-tags"
    submit_label = "Generate Keywords & Tags"

    def get_initial(self, request):
        return {"niche": request.user.niche} if request.user.niche else {}

    def run_evaluation(self, request, form):
        cd = form.cleaned_data
        result, fallback, note = recommend_keywords(
            topic=cd["topic"],
            niche=cd.get("niche", ""),
            target_audience=cd.get("target_audience", ""),
        )
        return cd["topic"], cd, result, fallback, note, None

class ContentIdeaGeneratorView(_BaseAIToolView):
    form_class = ContentIdeaGeneratorForm
    evaluation_type = AIEvaluation.EvaluationType.IDEAS
    tool_title = "Content Idea Generator"
    tool_subtitle = "Generate fresh niche-based video topics, formats, and hooks you can send straight to your Content Planner."
    tool_icon = "bi-lightbulb"
    submit_label = "Generate Video Ideas"

    def get_initial(self, request):
        initial = {}
        if request.user.niche:
            initial["niche"] = request.user.niche
        if request.user.content_interests:
            initial["interests"] = request.user.content_interests[:180]
        return initial

    def run_evaluation(self, request, form):
        cd = form.cleaned_data
        result, fallback, note = generate_content_ideas(
            niche=cd["niche"],
            interests=cd.get("interests", ""),
            content_format=cd.get("content_format", ""),
            goal=cd.get("goal", ""),
        )
        title = f"Ideas for {cd['niche']}" + (f" ({cd['content_format']})" if cd.get("content_format") else "")
        return title, cd, result, fallback, note, None

class GrowthRecommendationView(_BaseAIToolView):
    form_class = GrowthRecommendationForm
    evaluation_type = AIEvaluation.EvaluationType.GROWTH
    tool_title = "Growth Recommendations"
    tool_subtitle = "Personalized AI growth advice based on your channel stats, active goals, pipeline, and past evaluations."
    tool_icon = "bi-graph-up-arrow"
    submit_label = "Generate Personalized Growth Plan"

    def run_evaluation(self, request, form):
        user = request.user
        latest_stat = ChannelStat.objects.filter(user=user).first()
        stats = {
            "subscriber_count": latest_stat.subscriber_count if latest_stat else 0,
            "video_count": latest_stat.video_count if latest_stat else 0,
            "view_count": latest_stat.view_count if latest_stat else 0,
        }
        goals = list(
            CreatorGoal.objects.filter(user=user).values("title", "current_value", "target_value", "unit", "status")[:5]
        )
        pipeline_counts = _get_pipeline_status_counts(ContentItem.objects.filter(user=user))
        recent_evals = AIEvaluation.objects.filter(user=user).exclude(
            evaluation_type=AIEvaluation.EvaluationType.GROWTH
        )[:3]
        recent_summary = "; ".join(f"{e.get_evaluation_type_display()}: {e.title} ({e.score or '--'}/100)" for e in recent_evals)
        focus_area = form.cleaned_data.get("focus_area", "").strip()
        if focus_area:
            recent_summary = f"Focus: {focus_area}. {recent_summary}".strip()

        result, fallback, note = generate_growth_recommendations(
            niche=user.niche or "General YouTube",
            channel_stats=stats,
            goals=goals,
            pipeline_counts=pipeline_counts,
            recent_eval_summary=recent_summary,
        )
        title = f"Growth Plan: {focus_area}" if focus_area else f"Growth Plan for {user.channel_name or user.username}"
        input_payload = {
            "niche": user.niche or "General",
            "focus_area": focus_area,
            "stats": stats,
            "goals_count": len(goals),
        }
        return title, input_payload, result, fallback, note, None

class AIEvaluationDetailView(CreatorOwnedEvaluationMixin, DetailView):
    model = AIEvaluation
    template_name = "dashboard/ai_evaluation_detail.html"
    context_object_name = "evaluation"

class AIEvaluationDeleteView(CreatorOwnedEvaluationMixin, DeleteView):
    model = AIEvaluation
    template_name = "dashboard/ai_evaluation_confirm_delete.html"
    context_object_name = "evaluation"
    success_url = reverse_lazy("content_history")

    def form_valid(self, form):
        title = self.object.title
        response = super().form_valid(form)
        messages.success(self.request, f'Saved AI result "{title}" has been deleted.')
        return response

class SaveIdeaToPlannerView(CreatorRequiredMixin, View):

    def post(self, request, *args, **kwargs):
        title = (request.POST.get("title") or "").strip()
        description = (request.POST.get("description") or "").strip()
        niche = (request.POST.get("niche") or request.user.niche or "").strip()
        if len(title) < 3:
            messages.error(request, "Could not add idea: title must be at least 3 characters.")
            return redirect("ai_ideas")

        with transaction.atomic():
            item = ContentItem.objects.create(
                user=request.user,
                title=title[:255],
                description=description,
                niche=niche[:100],
                status=ContentItem.Status.IDEA,
            )
            ContentStatusLog.objects.create(
                content_item=item,
                changed_by=request.user,
                from_status="",
                to_status=ContentItem.Status.IDEA,
                note="Added from AI Content Idea Generator",
            )
        messages.success(request, f'Added "{item.title}" to your Content Planner!')
        return redirect("planner_detail", pk=item.pk)

class UploadScheduleView(CreatorRequiredMixin, View):
    template_name = "dashboard/schedule_calendar.html"

    def _get_month_year(self, request):
        today = timezone.localdate()
        try:
            year = int(request.GET.get("year", today.year))
            month = int(request.GET.get("month", today.month))
            date(year, month, 1)
        except (TypeError, ValueError):
            year, month = today.year, today.month
        return year, month, today

    def _build_context(self, request, form=None):
        year, month, today = self._get_month_year(request)
        cal = calendar.Calendar(firstweekday=6)
        month_weeks = cal.monthdatescalendar(year, month)

        items = ContentItem.objects.filter(
            user=request.user,
            target_date__isnull=False,
        ).order_by("target_date", "title")

        items_by_date = {}
        for item in items:
            items_by_date.setdefault(item.target_date, []).append(item)

        calendar_grid = []
        for week in month_weeks:
            row = []
            for day in week:
                row.append({
                    "date": day,
                    "in_month": day.month == month,
                    "is_today": day == today,
                    "items": items_by_date.get(day, []),
                })
            calendar_grid.append(row)

        prev_month = month - 1 if month > 1 else 12
        prev_year = year if month > 1 else year - 1
        next_month = month + 1 if month < 12 else 1
        next_year = year if month < 12 else year + 1

        upcoming = items.filter(target_date__gte=today).exclude(status=ContentItem.Status.PUBLISHED)[:8]
        unscheduled = ContentItem.objects.filter(
            user=request.user,
            target_date__isnull=True,
        ).exclude(status=ContentItem.Status.PUBLISHED)[:8]

        return {
            "year": year,
            "month": month,
            "month_name": calendar.month_name[month],
            "today": today,
            "prev_year": prev_year,
            "prev_month": prev_month,
            "next_year": next_year,
            "next_month": next_month,
            "calendar_grid": calendar_grid,
            "upcoming_items": upcoming,
            "unscheduled_items": unscheduled,
            "schedule_form": form or QuickScheduleForm(user=request.user),
        }

    def get(self, request, *args, **kwargs):
        return render(request, self.template_name, self._build_context(request))

    def post(self, request, *args, **kwargs):
        form = QuickScheduleForm(request.POST, user=request.user)
        if not form.is_valid():
            messages.error(request, "Please select a video and a valid target upload date.")
            return render(request, self.template_name, self._build_context(request, form))

        item = form.cleaned_data["content_item"]
        new_date = form.cleaned_data["target_date"]
        mark_scheduled = form.cleaned_data.get("mark_scheduled", False)
        new_status = ContentItem.Status.SCHEDULED if (mark_scheduled and item.status != ContentItem.Status.PUBLISHED) else item.status

        try:
            validate_status_business_rules(new_status, new_date)
        except ValidationError as exc:
            first_err = next(iter(exc.message_dict.values()))[0]
            messages.error(request, f"Could not schedule upload: {first_err}")
            return render(request, self.template_name, self._build_context(request, form))

        old_status = item.status
        with transaction.atomic():
            item.target_date = new_date
            item.status = new_status
            item.save(update_fields=["target_date", "status", "updated_at"])
            if old_status != new_status:
                ContentStatusLog.objects.create(
                    content_item=item,
                    changed_by=request.user,
                    from_status=old_status,
                    to_status=new_status,
                    note=f"Scheduled for {new_date.strftime('%b %d, %Y')} via Upload Schedule Manager",
                )

        messages.success(request, f'Scheduled "{item.title}" for {new_date.strftime("%b %d, %Y")}.')
        return redirect(f"{reverse('upload_schedule')}?year={new_date.year}&month={new_date.month}")

class RemindersView(CreatorRequiredMixin, View):
    template_name = "dashboard/reminders_list.html"

    def get(self, request, *args, **kwargs):
        context = get_creator_alerts(request.user)
        context["form"] = ReminderForm(user=request.user)
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        form = ReminderForm(request.POST, user=request.user)
        if form.is_valid():
            reminder = form.save(commit=False)
            reminder.user = request.user
            reminder.save()
            messages.success(request, f'Reminder "{reminder.title}" added.')
            return redirect("reminders_list")
        context = get_creator_alerts(request.user)
        context["form"] = form
        messages.error(request, "Could not add reminder. Please check the form errors below.")
        return render(request, self.template_name, context)

class ReminderToggleView(CreatorRequiredMixin, View):

    def post(self, request, pk, *args, **kwargs):
        reminder = get_object_or_404(Reminder, pk=pk, user=request.user)
        reminder.is_dismissed = not reminder.is_dismissed
        reminder.save(update_fields=["is_dismissed"])
        state = "dismissed" if reminder.is_dismissed else "reactivated"
        messages.info(request, f'Reminder "{reminder.title}" {state}.')
        return redirect("reminders_list")

class ReminderDeleteView(CreatorOwnedReminderMixin, DeleteView):
    model = Reminder
    template_name = "dashboard/reminder_confirm_delete.html"
    context_object_name = "reminder"
    success_url = reverse_lazy("reminders_list")

    def form_valid(self, form):
        title = self.object.title
        response = super().form_valid(form)
        messages.success(self.request, f'Reminder "{title}" deleted.')
        return response

class GoalListView(CreatorRequiredMixin, ListView):
    model = CreatorGoal
    template_name = "dashboard/goals_list.html"
    context_object_name = "goals"

    def get_queryset(self):
        qs = CreatorGoal.objects.filter(user=self.request.user)
        status = self.request.GET.get("status", "").strip()
        if status in CreatorGoal.Status.values:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_goals = CreatorGoal.objects.filter(user=self.request.user)
        total = all_goals.count()
        completed = all_goals.filter(status=CreatorGoal.Status.COMPLETED).count()
        context["total_goals"] = total
        context["completed_goals"] = completed
        context["active_goals"] = all_goals.filter(status=CreatorGoal.Status.ACTIVE).count()
        context["completion_rate"] = int(round((completed / total) * 100)) if total else 0
        context["current_status"] = self.request.GET.get("status", "").strip()
        context["status_choices"] = CreatorGoal.Status.choices
        return context

class GoalCreateView(CreatorRequiredMixin, CreateView):
    model = CreatorGoal
    form_class = CreatorGoalForm
    template_name = "dashboard/goal_form.html"
    success_url = reverse_lazy("goals_list")

    def form_valid(self, form):
        goal = form.save(commit=False)
        goal.user = self.request.user
        goal.save()
        messages.success(self.request, f'Goal "{goal.title}" created!')
        return redirect(self.success_url)

    def form_invalid(self, form):
        messages.error(self.request, "Could not create goal. Please fix the errors below.")
        return super().form_invalid(form)

class GoalUpdateView(CreatorOwnedGoalMixin, UpdateView):
    model = CreatorGoal
    form_class = CreatorGoalForm
    template_name = "dashboard/goal_form.html"
    success_url = reverse_lazy("goals_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Goal "{self.object.title}" updated.')
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Could not update goal. Please fix the errors below.")
        return super().form_invalid(form)

class GoalProgressUpdateView(CreatorRequiredMixin, View):

    def post(self, request, pk, *args, **kwargs):
        goal = get_object_or_404(CreatorGoal, pk=pk, user=request.user)
        form = GoalProgressForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Progress value must be 0 or greater.")
            return redirect("goals_list")

        goal.current_value = form.cleaned_data["current_value"]
        goal.save()
        messages.success(
            request,
            f'Updated progress for "{goal.title}" to {goal.current_value}/{goal.target_value} {goal.unit}.',
        )
        return redirect("goals_list")

class GoalDeleteView(CreatorOwnedGoalMixin, DeleteView):
    model = CreatorGoal
    template_name = "dashboard/goal_confirm_delete.html"
    context_object_name = "goal"
    success_url = reverse_lazy("goals_list")

    def form_valid(self, form):
        title = self.object.title
        response = super().form_valid(form)
        messages.success(self.request, f'Goal "{title}" deleted.')
        return response

class ProgressTrackingView(CreatorRequiredMixin, TemplateView):
    template_name = "dashboard/progress_tracking.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        items = ContentItem.objects.filter(user=user)
        goals = CreatorGoal.objects.filter(user=user)

        total_goals = goals.count()
        completed_goals = goals.filter(status=CreatorGoal.Status.COMPLETED).count()
        milestones = compute_creator_milestones(user)
        status_counts = _get_pipeline_status_counts(items)
        monthly_uploads = get_monthly_upload_series(user, months=6)
        channel_growth = get_channel_growth_series(user, limit=12)

        context["total_items"] = items.count()
        context["published_count"] = status_counts.get("PUBLISHED", 0)
        context["consistency_streak"] = compute_consistency_streak(user)
        context["goals"] = goals
        context["total_goals"] = total_goals
        context["completed_goals"] = completed_goals
        context["goal_completion_rate"] = int(round((completed_goals / total_goals) * 100)) if total_goals else 0
        context["milestones"] = milestones
        context["milestones_unlocked"] = sum(1 for m in milestones if m["unlocked"])
        context["total_milestones"] = len(milestones)
        context["monthly_uploads_data"] = monthly_uploads
        context["channel_growth_data"] = channel_growth
        context["monthly_uploads_json"] = serialize_chart_json(monthly_uploads)
        context["channel_growth_json"] = serialize_chart_json(channel_growth)
        context["has_channel_growth"] = len(channel_growth["labels"]) > 0
        return context

class ContentHistoryView(CreatorRequiredMixin, TemplateView):
    template_name = "dashboard/content_history.html"

    SORT_OPTIONS = {
        "newest": "-created_at",
        "oldest": "created_at",
        "title": "title",
        "score_desc": "-score",
    }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user

        query = self.request.GET.get("q", "").strip()
        eval_type = self.request.GET.get("type", "").strip()
        sort_key = self.request.GET.get("sort", "newest").strip()

        evals = AIEvaluation.objects.filter(user=user)
        if query:
            evals = evals.filter(Q(title__icontains=query))
        if eval_type in AIEvaluation.EvaluationType.values:
            evals = evals.filter(evaluation_type=eval_type)
        order_field = self.SORT_OPTIONS.get(sort_key, "-created_at")
        evals = evals.order_by(order_field, "-created_at")

        status_logs = ContentStatusLog.objects.filter(
            content_item__user=user
        ).select_related("content_item", "changed_by")
        if query:
            status_logs = status_logs.filter(
                Q(content_item__title__icontains=query) | Q(note__icontains=query)
            )
        if sort_key == "oldest":
            status_logs = status_logs.order_by("changed_at")
        else:
            status_logs = status_logs.order_by("-changed_at")

        context["evaluations"] = evals
        context["status_logs"] = status_logs[:30]
        context["type_choices"] = AIEvaluation.EvaluationType.choices
        context["current_query"] = query
        context["current_type"] = eval_type
        context["current_sort"] = sort_key
        return context
