from django.urls import include, path

urlpatterns = [path("", include("minutes.urls"))]
