from django.db.models import Avg, Count
from django.http import Http404, HttpResponse
from django.urls import reverse
from django.views.decorators.http import require_safe

from .models import Order, OrderReview, OrderReviewPhoto


def review_data(review):
    return {
        "id": review.pk, "rating": review.rating, "comment": review.comment,
        "createdAt": review.created_at.isoformat(),
        "photo": reverse("review-photo", args=[review.pk]) + "?v=" + str(int(review.photo_updated_at.timestamp() * 1_000_000))
        if review.photo_updated_at else "",
    }


def shop_reviews(shop):
    reviews = OrderReview.objects.filter(order__shop=shop, order__status=Order.Status.DELIVERED)
    return {
        **reviews.aggregate(count=Count("pk"), average=Avg("rating")),
        "items": [review_data(review) for review in reviews.order_by("-created_at", "-pk")[:12]],
    }


@require_safe
def review_photo(request, review_id):
    photo = OrderReviewPhoto.objects.filter(
        review_id=review_id, review__order__status=Order.Status.DELIVERED, review__order__shop__active=True,
    ).first()
    if photo is None:
        raise Http404
    return HttpResponse(bytes(photo.content) if request.method == "GET" else b"", content_type="image/jpeg")
