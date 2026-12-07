from django.urls import path

from . import views

app_name = "loans"

urlpatterns = [
    path("", views.loan_list, name="list"),
    path("request/<int:item_pk>/", views.request_loan, name="request"),
    path("<int:pk>/", views.loan_detail, name="detail"),
    path("<int:pk>/action/<slug:action>/", views.loan_action, name="action"),
    path("<int:pk>/message/", views.post_message, name="message"),
    path("<int:pk>/review/", views.post_review, name="review"),
]
