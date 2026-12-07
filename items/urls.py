from django.urls import path

from . import views

app_name = "items"

urlpatterns = [
    path("", views.item_list, name="list"),
    path("items/new/", views.item_create, name="create"),
    path("items/mine/", views.my_items, name="mine"),
    path("items/<int:pk>/", views.item_detail, name="detail"),
    path("items/<int:pk>/edit/", views.item_update, name="update"),
    path("items/<int:pk>/toggle/", views.item_toggle_active, name="toggle"),
]
