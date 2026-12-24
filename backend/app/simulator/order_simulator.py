"""Deterministic, database-backed order lifecycle simulator.

Status progression is calculated purely from persisted `placed_at` timestamps
so orders continue advancing accurately across backend restarts and serverless
cold starts — no in-memory timers, background threads, or infinite loops.

Lifecycle:
    PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    (or CANCELLED before OUT_FOR_DELIVERY)
"""

from datetime import datetime, timedelta, timezone
from app.core.config import get_settings

STATUS_ORDER = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED", "PREPARING"}


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_stage_thresholds() -> list[tuple[str, int]]:
    """Return (status, seconds_since_placed) pairs from configuration."""
    settings = get_settings()
    return [
        ("PLACED", 0),
        ("ACCEPTED", settings.simulator_accepted_seconds),
        ("PREPARING", settings.simulator_preparing_seconds),
        ("OUT_FOR_DELIVERY", settings.simulator_out_for_delivery_seconds),
        ("DELIVERED", settings.simulator_delivered_seconds),
    ]


def compute_current_status(
    placed_at: datetime,
    stored_status: str,
    now: datetime | None = None,
) -> str:
    """Deterministically compute the order's current lifecycle status."""
    if stored_status == "CANCELLED":
        return "CANCELLED"

    current_time = _ensure_utc(now or datetime.now(timezone.utc))
    start_time = _ensure_utc(placed_at)
    elapsed_seconds = max(0.0, (current_time - start_time).total_seconds())

    computed = "PLACED"
    for status, threshold in get_stage_thresholds():
        if elapsed_seconds >= threshold:
            computed = status
    return computed


def is_valid_transition(old_status: str, new_status: str) -> bool:
    """Validate that an order status change respects lifecycle rules."""
    if old_status == new_status:
        return True
    if old_status in {"DELIVERED", "CANCELLED"}:
        return False
    if new_status == "CANCELLED":
        return old_status in CANCELLABLE_STATUSES
    try:
        return STATUS_ORDER.index(new_status) > STATUS_ORDER.index(old_status)
    except ValueError:
        return False


def build_status_history(
    placed_at: datetime,
    current_status: str,
    cancelled_at: datetime | None = None,
) -> list[dict]:
    """Build a timeline of reached and upcoming milestones for UI display."""
    start_time = _ensure_utc(placed_at)
    thresholds = get_stage_thresholds()
    history: list[dict] = []

    if current_status == "CANCELLED":
        history.append(
            {
                "status": "PLACED",
                "reached": True,
                "timestamp": start_time.isoformat(),
            }
        )
        history.append(
            {
                "status": "CANCELLED",
                "reached": True,
                "timestamp": _ensure_utc(cancelled_at or start_time).isoformat(),
            }
        )
        return history

    current_index = STATUS_ORDER.index(current_status) if current_status in STATUS_ORDER else 0
    for idx, (status, seconds) in enumerate(thresholds):
        milestone_time = start_time + timedelta(seconds=seconds)
        history.append(
            {
                "status": status,
                "reached": idx <= current_index,
                "timestamp": milestone_time.isoformat(),
            }
        )
    return history
