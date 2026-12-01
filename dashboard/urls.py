from django.urls import path
from .views import (
    RoleRedirectView,
    CreatorDashboardView,
    AdminDashboardView,
    ContentPlannerListView,
    ContentItemCreateView,
    ContentItemDetailView,
)

urlpatterns = [
    path('', RoleRedirectView.as_view(), name='role_redirect'),
    path('creator/', CreatorDashboardView.as_view(), name='creator_dashboard'),
    path('admin-panel/', AdminDashboardView.as_view(), name='admin_dashboard'),
    path('planner/', ContentPlannerListView.as_view(), name='planner_list'),
    path('planner/new/', ContentItemCreateView.as_view(), name='planner_create'),
    path('planner/<int:pk>/', ContentItemDetailView.as_view(), name='planner_detail'),
]
