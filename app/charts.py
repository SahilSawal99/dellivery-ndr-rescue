"""
What the dashboard's charts are drawn from, and the cases behind each part of them.

Both use the same list of cases with the same words for each (`Case`). So a bar that says 9 opens a list of 9.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from math import sqrt
from statistics import median
from typing import Any

from sqlalchemy import select

from . import dates
from .agent import HUMAN, NEEDS_DESK, WAITING
from .core import DELIVERED, FAILED_AGAIN, RETURNED
from .db import Conversation, TmsWrite, utc
from .escalation import HIGH
from .figures import Figures
from .summary import tell

# Where a case stands. Each case is in exactly one. "booked": and nothing went wrong since. "ended": without a delivery or a return.
STAGES = ("delivered", "booked", "returned", "open", "ended")
REPLIED = (("5", 5), ("15", 15), ("60", 60), ("180", 180), ("720", 720))  # minutes until the first answer
LATER, NEVER = "later", "never"
MOST_DAYS = 45  # more than this are drawn as weeks
GROUPS = ("reason", "language", "brand", "city", "pincode")
PICKS = ("day", "stage", "reply", "time", "why", "outcome", *GROUPS)
ENOUGH, GAP, SURE = 20, 10, 2.6  # when a difference is worth saying: this many cases, percentage points, and standard errors


@dataclass(frozen=True)
class Case:
    """One conversation, in the words of the charts."""
    id: str
    day: date
    stage: str
    reason: str
    language: str
    brand: str
    city: str
    pincode: str
    reply: str  # one of REPLIED, LATER or NEVER; empty if nobody wrote to them
    time: str  # of their first answer, in India: weekday and two hours, "0-9" is Monday from 6 pm
    why: str  # it went to a person
    outcome: str
    minutes: float | None  # until the first answer
    order: tuple  # who comes first in a list

    def fits(self, by: str, value: str) -> bool:
        if by == "day":
            first, _, last = value.partition("..")
            return first <= self.day.isoformat() <= (last or first)
        return getattr(self, by) == value


class Charts(Figures):
    def _cases(self, source: str, brand: str = "", since: date | None = None, until: date | None = None) -> list[Case]:
        c, chosen = Conversation, self._chosen(source, brand, since, until)
        of = lambda name: c.order[name].as_string().label(name)
        with self.db.session() as s:
            rows = s.execute(select(c.id, c.created_at, c.updated_at, c.status, c.language, c.outcome, c.customer_replied_at, c.priority,
                                    c.desk_since, c.desk_reason, of("reason"), of("brand"), of("city"), of("pincode")).where(*chosen)).all()
            done = s.execute(select(TmsWrite.conversation_id, TmsWrite.action).join(c).where(*chosen, TmsWrite.status == "ok")).all()
            told = self._first_told(s, *chosen)
        booked, returned = ({i for i, action in done if action == name} for name in ("reattempt", "rto"))

        def stage(row: Any) -> str:
            if row.outcome == DELIVERED:
                return "delivered"
            if row.id in returned or row.outcome == RETURNED:
                return "returned"
            if row.status in (WAITING, NEEDS_DESK, HUMAN):
                return "open"
            return "booked" if row.id in booked and row.outcome != FAILED_AGAIN else "ended"

        def case(row: Any) -> Case:
            first, answered = told.get(row.id), row.customer_replied_at and utc(row.customer_replied_at)
            minutes = max(0.0, (answered - utc(first)).total_seconds() / 60) if answered and first else None
            here = answered and answered.astimezone(dates.IST)
            waits = row.status == NEEDS_DESK
            fast = next((key for key, most in REPLIED if minutes <= most), LATER) if minutes is not None else NEVER if first and not answered else ""
            return Case(id=row.id, day=utc(row.created_at).astimezone(dates.IST).date(), stage=stage(row), reason=row.reason, language=row.language,
                        brand=row.brand, city=row.city or "Not known", pincode=row.pincode or "Not known",
                        reply=fast, time=f"{here.weekday()}-{here.hour // 2}" if here else "", why=row.desk_reason if row.desk_since else "",
                        outcome=row.outcome, minutes=minutes,
                        order=(0 if waits and row.priority == HIGH else 1 if waits else 2 if row.status == HUMAN else 3,
                               utc(row.desk_since or row.updated_at).timestamp() if waits else -utc(row.updated_at).timestamp()))
        return [case(row) for row in rows]

    def dashboard(self, source: str = "pilot", brand: str = "", since: date | None = None, until: date | None = None) -> dict[str, Any]:
        board, cases = super().dashboard(source, brand, since, until), self._cases(source, brand, since, until)
        found = Counter((by, getattr(one, by), one.stage) for one in cases for by in GROUPS)
        stages = {by: {group["name"]: {stage: found[by, group["name"], stage] for stage in STAGES} for group in groups}
                  for by, groups in board["groups"].items()}
        replies = Counter(one.reply for one in cases if one.reply)
        return {**board, "charts": {
            "days": self._by_day(cases, until),
            "replies": [{"name": name, "customers": replies[name]} for name in (*(key for key, _ in REPLIED), LATER, NEVER)],
            "groups": stages,
            "times": dict(Counter(one.time for one in cases if one.time)),
            "stands_out": self._stands_out(cases)}}

    @staticmethod
    def _by_day(cases: list[Case], until: date | None) -> list[dict[str, Any]]:
        """Every day from the first case on, also the empty ones. Many days become weeks, from Monday to Sunday."""
        if not cases:
            return []
        first, last = min(one.day for one in cases), max(max(one.day for one in cases), min(until or dates.today(), dates.today()))
        step = 1 if (last - first).days < MOST_DAYS else 7
        if step == 7:
            first -= timedelta(days=first.weekday())
        columns = [{"from": day.isoformat(), "to": (day + timedelta(days=step - 1)).isoformat(), "stages": dict.fromkeys(STAGES, 0)}
                   for day in (first + timedelta(days=n) for n in range(0, (last - first).days + 1, step))]
        for one in cases:
            columns[(one.day - first).days // step]["stages"][one.stage] += 1
        return columns

    @staticmethod
    def _stands_out(cases: list[Case]) -> list[dict[str, Any]]:
        """
        What somebody would find in the charts after a while. With few cases nothing is said, and a group is only
        named when chance is a poor explanation: we compare many groups, and one of them always looks special.
        """
        found: list[dict[str, Any]] = []
        percent = lambda part, whole: round(100 * part / whole)
        minutes = [one.minutes for one in cases if one.minutes is not None]
        written_to = [one for one in cases if one.reply]
        if len(minutes) >= ENOUGH:
            in_an_hour = percent(sum(m <= 60 for m in minutes), len(minutes))
            found.append({"kind": "speed", "median": round(median(minutes)), "hour_percent": in_an_hour, "pick": []})
        settled = [one for one in cases if one.stage != "open"]
        good = lambda group: sum(one.stage in ("delivered", "booked") for one in group)
        gaps = []
        for by in ("reason", "language", "brand", "city"):
            for name in {getattr(one, by) for one in settled}:
                these = [one for one in settled if getattr(one, by) == name]
                others = [one for one in settled if getattr(one, by) != name]
                if name == "Not known" or min(len(these), len(others)) < ENOUGH:
                    continue
                here, there, all_ = good(these) / len(these), good(others) / len(others), good(settled) / len(settled)
                error = sqrt(all_ * (1 - all_) * (1 / len(these) + 1 / len(others)))
                if error and abs(here - there) * 100 >= GAP and abs(here - there) / error >= SURE:
                    gaps.append(((here - there) / error, {"kind": "gap", "by": by, "name": name, "customers": len(these), "pick": [f"{by}:{name}"],
                                                          "percent": round(100 * here), "others_percent": round(100 * there)}))
        gaps.sort(key=lambda gap: (gap[0], gap[1]["by"], gap[1]["name"]))
        found += [gap for score, gap in gaps[:1] if score < 0] + [gap for score, gap in gaps[-1:] if score > 0]
        silent = sum(one.reply == NEVER for one in written_to)
        if len(written_to) >= ENOUGH and silent:
            found.append({"kind": "silent", "customers": silent, "percent": percent(silent, len(written_to)), "pick": [f"reply:{NEVER}"]})
        again = sum(one.outcome == FAILED_AGAIN for one in cases)
        if again:
            found.append({"kind": "failed_again", "customers": again, "pick": [f"outcome:{FAILED_AGAIN}"]})
        return found

    def cases(self, source: str = "pilot", brand: str = "", since: date | None = None, until: date | None = None,
              picks: list[tuple[str, str]] | None = None, limit: int = 20) -> dict[str, Any]:
        """The cases behind what was clicked, each with its story. All of the picks have to fit. Who waits for a person comes first."""
        fitting = [one for one in self._cases(source, brand, since, until) if all(one.fits(*pick) for pick in picks or [])]
        fitting.sort(key=lambda one: one.order)
        ids, now = [one.id for one in fitting[:limit]], self.service._now()
        with self.db.session() as s:
            found = {c.id: c for c in s.scalars(select(Conversation).where(Conversation.id.in_(ids)))}
            told = self._first_told(s, Conversation.id.in_(ids))
            writes: dict[str, list[TmsWrite]] = {}
            for write in s.scalars(select(TmsWrite).where(TmsWrite.conversation_id.in_(ids)).order_by(TmsWrite.id)):
                writes.setdefault(write.conversation_id, []).append(write)
            return {"total": len(fitting), "cases": [
                {**self._summary(found[i]), "story": tell(found[i], writes.get(i, []), told.get(i), now, self.sla)} for i in ids if i in found]}

    def _summary(self, c: Conversation) -> dict[str, Any]:
        raise NotImplementedError  # desk.py
