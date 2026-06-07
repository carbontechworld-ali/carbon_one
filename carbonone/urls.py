from django.urls import path
from . import views

urlpatterns = [
    path("", views.base, name = "base"),
    path('home/', views.home, name = "home"),
    path('scan/', views.scan, name='scan'),
    path('review/', views.review, name='review'),
    path('classify/', views.classify, name='classify'),
    path('export/', views.export, name='export'),
    path("scan-upload/", views.AI_scan, name="AI_scan"),
    path("classify-upload/", views.AI_classify, name="AI_classify"),
]
