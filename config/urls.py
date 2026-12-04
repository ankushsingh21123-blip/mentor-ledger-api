from django.urls import path
from ledger import views

urlpatterns = [
    path("", views.index),
    path("api/health", views.health),
    path("api/auth/register", views.register),
    path("api/auth/login", views.login),
    path("api/assignments", views.assignments),
    path("api/assignments/<int:pk>", views.assignment_detail),
    path("api/assignments/<int:pk>/submissions", views.submissions),
    path("api/stats", views.stats),
]
