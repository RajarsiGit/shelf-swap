from django.test import TestCase
from django.urls import reverse

from .models import User


class AccountTests(TestCase):
    def test_signup_logs_in_and_redirects_to_create_item(self):
        resp = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "riya",
                "email": "Riya@Example.com",
                "first_name": "Riya",
                "last_name": "",
                "neighbourhood": "Kondapur",
                "city": "Hyderabad",
                "password1": "a-very-good-pass-42",
                "password2": "a-very-good-pass-42",
            },
        )
        self.assertRedirects(resp, reverse("items:create"))
        user = User.objects.get(username="riya")
        self.assertEqual(user.email, "riya@example.com")
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_duplicate_email_rejected(self):
        User.objects.create_user("taken", "dup@example.com", "pw-123456!")
        resp = self.client.post(
            reverse("accounts:signup"),
            {
                "username": "new",
                "email": "DUP@example.com",
                "neighbourhood": "X",
                "city": "Y",
                "password1": "a-very-good-pass-42",
                "password2": "a-very-good-pass-42",
            },
        )
        self.assertContains(resp, "already exists")

    def test_profile_page(self):
        user = User.objects.create_user("meera", "m@example.com", "pw-123456!", first_name="Meera", city="Hyderabad")
        resp = self.client.get(user.get_absolute_url())
        self.assertContains(resp, "Meera")
        self.assertContains(resp, "New member")

    def test_logout_is_post_only(self):
        user = User.objects.create_user("x", "x@example.com", "pw-123456!")
        self.client.force_login(user)
        resp = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(resp, reverse("items:list"))
