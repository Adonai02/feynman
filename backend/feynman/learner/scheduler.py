from datetime import date, datetime, time, timedelta, timezone

from fsrs import Card, Rating, Scheduler

_scheduler = Scheduler()
_scheduler_no_fuzz = Scheduler(enable_fuzzing=False)


def rating_for(passed: bool, attempt_no: int, score: float) -> Rating:
    """Map a resolved check to an FSRS rating (plan, core rule 3)."""
    if not passed:
        return Rating.Again
    if attempt_no >= 2:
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


def cap_due_for_exam(due: datetime, now: datetime, exam_date: str | None, mode: str) -> datetime:
    """In have-to mode, every review lands before the exam (at the latest the day before)."""
    if mode != "have_to" or not exam_date:
        return due
    exam = date.fromisoformat(exam_date)
    if exam <= now.astimezone().date():
        return due  # exam already happened; schedule normally
    latest = datetime.combine(exam - timedelta(days=1), time(9, 0)).astimezone(timezone.utc)
    latest = max(latest, now)
    return min(due, latest)
