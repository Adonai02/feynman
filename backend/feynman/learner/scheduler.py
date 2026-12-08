from datetime import date, datetime, time, timedelta, timezone

from fsrs import Card, Rating, Scheduler

_scheduler = Scheduler()
_scheduler_no_fuzz = Scheduler(enable_fuzzing=False)


def rating_for(passed: bool, attempt_no: int, score: float, confidence: str | None = None) -> Rating:
    """Map a resolved check to an FSRS rating. A pass the learner was unsure of comes back sooner
    (rated Hard): unsure correct answers are the ones most often lost without another look
    (Butler, Karpicke & Roediger 2008)."""
    if not passed:
        return Rating.Again
    if attempt_no >= 2 or confidence == "low":
        return Rating.Hard
    if score >= 0.9:
        return Rating.Easy
    return Rating.Good


def review(
    card_json: str | None, rating: Rating, now: datetime, fuzz: bool = True
) -> tuple[str, datetime]:
    card = Card.from_json(card_json) if card_json else Card()
    scheduler = _scheduler if fuzz else _scheduler_no_fuzz
    card, _ = scheduler.review_card(card, rating, review_datetime=now)
    return card.to_json(), card.due


EXAM_GAP_FRACTION = 0.15


def cap_due_for_exam(due: datetime, now: datetime, exam_date: str | None, mode: str) -> datetime:
    """In have-to mode, every review lands before the exam, and not only in its last days.

    The best gap between a review and the test is roughly 10-20% of the time left when the test is
    one to three months away, and a gap that is too long costs much less than one that is too short
    (Cepeda et al. 2008). So the latest allowed review is 15% of the remaining days before the exam,
    and never later than the day before. Each review recomputes this, so reviews close in on the exam.
    """
    if mode != "have_to" or not exam_date:
        return due
    exam = date.fromisoformat(exam_date)
    days_left = (exam - now.astimezone().date()).days
    if days_left <= 0:
        return due  # exam already happened; schedule normally
    gap = max(1, round(days_left * EXAM_GAP_FRACTION))
    latest = datetime.combine(exam - timedelta(days=gap), time(9, 0)).astimezone(timezone.utc)
    latest = max(latest, now)
    return min(due, latest)
