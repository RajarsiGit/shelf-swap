from django.test import TestCase
from django.urls import reverse

from accounts.models import User

from .models import Category, Item


class ItemViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user(
            "alice", "alice@example.com", "pw-123456!", neighbourhood="Gachibowli", city="Hyderabad"
        )
        cls.bob = User.objects.create_user(
            "bob", "bob@example.com", "pw-123456!", neighbourhood="Indiranagar", city="Bengaluru"
        )
        cls.books = Category.objects.get(slug="books")
        cls.tools = Category.objects.get(slug="tools")
        cls.book = Item.objects.create(owner=cls.alice, title="Sapiens", category=cls.books)
        cls.drill = Item.objects.create(owner=cls.bob, title="Cordless drill", category=cls.tools)
        cls.hidden = Item.objects.create(owner=cls.alice, title="Secret", category=cls.books, is_active=False)

    def test_default_categories_exist(self):
        self.assertTrue(Category.objects.filter(slug="board-games").exists())

    def test_list_shows_active_only(self):
        resp = self.client.get(reverse("items:list"))
        self.assertContains(resp, "Sapiens")
        self.assertContains(resp, "Cordless drill")
        self.assertNotContains(resp, "Secret")

    def test_search_and_filters(self):
        resp = self.client.get(reverse("items:list"), {"q": "drill"})
        self.assertNotContains(resp, "Sapiens")
        resp = self.client.get(reverse("items:list"), {"category": "books"})
        self.assertNotContains(resp, "Cordless drill")
        resp = self.client.get(reverse("items:list"), {"neighbourhood": "gachi"})
        self.assertContains(resp, "Sapiens")
        self.assertNotContains(resp, "Cordless drill")

    def test_hidden_item_only_visible_to_owner(self):
        url = self.hidden.get_absolute_url()
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_create_requires_login(self):
        resp = self.client.get(reverse("items:create"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("accounts:login"), resp["Location"])

    def test_create_sets_owner(self):
        self.client.force_login(self.bob)
        resp = self.client.post(
            reverse("items:create"),
            {"title": "Tent", "category": self.tools.pk, "condition": "good", "max_loan_days": 7, "is_active": "on"},
        )
        item = Item.objects.get(title="Tent")
        self.assertEqual(item.owner, self.bob)
        self.assertRedirects(resp, item.get_absolute_url())

    def test_only_owner_can_edit(self):
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(reverse("items:update", args=[self.book.pk])).status_code, 404)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse("items:update", args=[self.book.pk])).status_code, 200)

    def test_detail_shows_request_form_to_others(self):
        self.client.force_login(self.bob)
        self.assertContains(self.client.get(self.book.get_absolute_url()), "Request to borrow")
        self.client.force_login(self.alice)
        self.assertNotContains(self.client.get(self.book.get_absolute_url()), "Request to borrow")
