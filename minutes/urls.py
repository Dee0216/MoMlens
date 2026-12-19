from django.urls import path

from . import views

app_name = "minutes"

urlpatterns = [
    path("", views.search, name="search"),
    path("upload/", views.upload, name="upload"),
    path("library/", views.library, name="library"),
    path("documents/<int:pk>/file/", views.document_file, name="file"),
    path("documents/<int:pk>/page/<int:number>/", views.document_page, name="page"),
    path("documents/<int:pk>/page/<int:number>.png", views.document_page_image, name="page_image"),
    path("documents/<int:pk>/delete/", views.delete_document, name="delete"),
]
