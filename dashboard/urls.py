from django.urls import path
from .views import (
    RoleRedirectView,
    CreatorDashboardView,
    AdminDashboardView,
    ContentPlannerListView,
    ContentItemCreateView,
    ContentItemDetailView,
    ContentItemUpdateView,
    ContentItemStatusUpdateView,
    ContentItemDeleteView,
    YouTubeStatsSyncView,
    ManualChannelStatCreateView,
)

urlpatterns = [
    path('', RoleRedirectView.as_view(), name='role_redirect'),
    path('creator/', CreatorDashboardView.as_view(), name='creator_dashboard'),
    path('creator/sync-stats/', YouTubeStatsSyncView.as_view(), name='youtube_sync_stats'),
    path('creator/manual-stats/', ManualChannelStatCreateView.as_view(), name='manual_channel_stats'),
    path('admin-panel/', AdminDashboardView.as_view(), name='admin_dashboard'),
    path('planner/', ContentPlannerListView.as_view(), name='planner_list'),
    path('planner/new/', ContentItemCreateView.as_view(), name='planner_create'),
    path('planner/<int:pk>/', ContentItemDetailView.as_view(), name='planner_detail'),
    path('planner/<int:pk>/edit/', ContentItemUpdateView.as_view(), name='planner_edit'),
    path('planner/<int:pk>/status/', ContentItemStatusUpdateView.as_view(), name='planner_status_update'),
    path('planner/<int:pk>/delete/', ContentItemDeleteView.as_view(), name='planner_delete'),
]
