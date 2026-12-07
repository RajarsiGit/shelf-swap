"""Trust score: a simple, explainable reputation number out of 5.

It blends two signals:
  * the average star rating a member has received, and
  * how often they returned borrowed items on time (scaled to 5).

New members with no history get `score=None` and show as "New member".
"""

from dataclasses import dataclass

from django.db.models import Avg, Count
from django.utils import timezone

from .models import Loan, LoanStatus


@dataclass(frozen=True)
class TrustSummary:
    score: float | None
    avg_rating: float | None
    ratings_count: int
    returns_count: int
    on_time_rate: float | None  # 0..1
    lends_count: int

    @property
    def label(self) -> str:
        if self.score is None:
            return "New member"
        if self.score >= 4.5:
            return "Highly trusted"
        if self.score >= 3.5:
            return "Trusted"
        return "Building trust"


def trust_summary(user) -> TrustSummary:
    ratings = user.reviews_received.aggregate(avg=Avg("rating"), n=Count("id"))

    returned = list(
        Loan.objects.filter(borrower=user, status=LoanStatus.RETURNED).values_list("returned_at", "due_date")
    )
    on_time = sum(1 for returned_at, due in returned if returned_at and timezone.localdate(returned_at) <= due)
    on_time_rate = on_time / len(returned) if returned else None

    lends = Loan.objects.filter(item__owner=user, status=LoanStatus.RETURNED).count()

    signals = []
    if ratings["avg"] is not None:
        signals.append(float(ratings["avg"]))
    if on_time_rate is not None:
        signals.append(on_time_rate * 5)
    score = round(sum(signals) / len(signals), 1) if signals else None

    return TrustSummary(
        score=score,
        avg_rating=round(float(ratings["avg"]), 1) if ratings["avg"] is not None else None,
        ratings_count=ratings["n"],
        returns_count=len(returned),
        on_time_rate=on_time_rate,
        lends_count=lends,
    )
