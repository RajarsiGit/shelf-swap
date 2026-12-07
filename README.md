# 📚 Shelf Swap

**Borrow, don't buy.** A neighbourhood lending library for books, games, tools and gear, built with Django.

Neighbours list things they're happy to lend. Others nearby browse, request to borrow, agree a pickup in a message thread, and return on time to build up a trust score.

## Features

- **Listings**: add items with a photo, category, condition and maximum loan length. Hide an item without losing its history.
- **Browse and search**: full-text search, category and neighbourhood filters, and an "available now" toggle, all paginated.
- **Borrow requests**: a request → approve → handover → return flow, enforced by a small state machine.
- **Message threads**: a private chat on every loan for sorting out pickup.
- **Reviews and trust scores**: both sides rate each other after a return. The trust score blends star ratings with the on-time return rate.
- **Email notifications**: for every request, decision, message and reminder.
- **Due-date reminders**: a daily management command emails borrowers before the due date and when a loan is overdue.
- **Admin**: full Django admin for moderating members, items, loans and reviews.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Django 5.2 LTS, Python 3.12+ |
| Database | PostgreSQL 16 (SQLite for quick local runs) |
| Frontend | Server-rendered templates + [Pico CSS](https://picocss.com) (bundled, no CDN) |
| Email | Django mail (console in dev, any SMTP in prod) |
| CI | GitHub Actions against a real Postgres service |

## Quick start

### Option A: local with SQLite (fastest)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # optional: demo members, items and loans
python manage.py createsuperuser    # optional: for /admin
python manage.py runserver
```

Open http://localhost:8000. The demo accounts are `asha`, `vikram`, `meera` and `dev`, all with the password `swap-demo-2026`.

### Option B: Docker with PostgreSQL

```bash
cp .env.example .env
docker compose up --build
docker compose exec web python manage.py seed_demo
```

### Running tests

```bash
python manage.py test
# against Postgres:
DATABASE_URL=postgres://shelfswap:shelfswap@localhost:5432/shelfswap python manage.py test
```

## How a loan works

```
requested ──approve──▶ approved ──hand_over──▶ borrowed ──mark_returned──▶ returned
    │                     │
    ├──decline──▶ declined │
    └──cancel───▶ cancelled ◀──cancel──┘
```

| Action | Who | Notes |
|---|---|---|
| approve / decline | Owner | Approving auto-declines other pending requests for that item |
| cancel | Borrower | Only before handover |
| hand_over | Owner | Starts the loan clock |
| mark_returned | Owner | Unlocks reviews for both sides |

**Data integrity is enforced in the database, not just in code:**

- A partial unique index allows only one `approved`/`borrowed` loan per item, so two concurrent approvals can't both succeed.
- A partial unique index allows only one pending request per borrower per item.
- Check constraints enforce `due_date >= start_date`, ratings between 1 and 5, and no self-reviews.
- `transition()` locks the loan row with `SELECT ... FOR UPDATE` to guard against double-clicks.

## Project layout

```
config/          settings (env-driven), root URLs
accounts/        custom User (neighbourhood, city, avatar), signup, profiles
items/           Category, Item, browse/search, seed_demo command
loans/           Loan state machine, Message, Review, trust score,
                 notifications, send_loan_reminders command
templates/       all HTML and email templates
static/          app.css + vendored Pico CSS
```

## Scheduled jobs

Run once a day (cron, a systemd timer, or your host's scheduler):

```bash
python manage.py send_loan_reminders            # sends emails
python manage.py send_loan_reminders --dry-run  # just lists them
```

The job is idempotent: running it twice on the same day won't send duplicate emails.

## Configuration

All settings come from environment variables. See [`.env.example`](.env.example). The key ones:

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | SQLite file | Postgres connection string |
| `DJANGO_SECRET_KEY` | dev value | **Set in production** |
| `DJANGO_DEBUG` | `True` | Set `False` in production |
| `DJANGO_ALLOWED_HOSTS` | localhost | Comma-separated |
| `SITE_URL` | `http://localhost:8000` | Absolute links in emails |
| `DJANGO_EMAIL_BACKEND` | console | Use the SMTP backend in production |

## Roadmap

- [ ] HTMX for live message threads and inline approve/decline
- [ ] Multiple photos per item
- [ ] "Near me" distance search with PostGIS / GeoDjango
- [ ] Waitlist: get notified when an on-loan item comes back
- [ ] Postgres full-text search (`SearchVector` + GIN index) instead of `icontains`
- [ ] REST API (DRF) for a mobile app
- [ ] Celery or RQ for async email delivery
- [ ] Community groups (apartment complex, office) with invite links

## License

[MIT](LICENSE)
