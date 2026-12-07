from .models import Loan, LoanStatus


def pending_requests(request):
    """Badge count in the nav: requests waiting for *my* decision."""
    if not request.user.is_authenticated:
        return {}
    count = Loan.objects.filter(item__owner=request.user, status=LoanStatus.REQUESTED).count()
    return {"pending_request_count": count}
