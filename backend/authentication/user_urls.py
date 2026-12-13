from django.urls import path
from . import user_views

urlpatterns = [
    path("", user_views.users_collection, name="users-list-create"),
    path("<int:user_id>/", user_views.user_detail, name="users-detail"),
    path("<int:user_id>/unlock/", user_views.unlock_user_account, name="users-unlock"),
]