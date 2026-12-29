"""Slot grid logic (from time4padel buildSlots / rangeIsFree)."""

from dataclasses import dataclass
from datetime import date

from app.schemas import SlotItem
from time4padel_shared import clock


@dataclass(frozen=True, slots=True)
class OpenHours:
    open: float
    close: float


@dataclass(frozen=True, slots=True)
class ExistingBlock:
    start: float
    durationMin: int
    by: str = ""  # Private | Public


def compare_ranks(a: str, b: str) -> float:
    return float(a) - float(b)


def build_slot_items(
    open_hours: OpenHours,
    day: str,
    existing: list[ExistingBlock],
) -> list[SlotItem]:
    o, c = open_hours.open, open_hours.close
    now = clock.now()
    now_h = now.hour + now.minute / 60.0
    slot_day, today = date.fromisoformat(day), now.date()
    out: list[SlotItem] = []
    h = o
    while h < c:
        end = h + 0.5
        state = "free"
        for r in existing:
            r_end = r.start + r.durationMin / 60.0
            if h < r_end and end > r.start:
                state = "taken"
                break
        if slot_day < today or (slot_day == today and h < now_h):
            state = "closed"
        out.append(SlotItem(h=h, end=end, state=state))
        h += 0.5
    return out


def slots_for_range(slots: list[SlotItem], start_h: float, duration_min: int) -> list[SlotItem]:
    end_h = start_h + duration_min / 60.0
    return [s for s in slots if s.h >= start_h and s.end <= end_h]


def range_is_free(slots: list[SlotItem], start_h: float, duration_min: int) -> bool:
    r = slots_for_range(slots, start_h, duration_min)
    need = int(duration_min / 30)
    return len(r) == need and all(s.state == "free" for s in r)
