"""Adding, changing and trying the settings of a brand."""
import re
from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy import func, select

from . import agent
from .agent import NEEDS_DESK, OPTED_OUT, RESOLVED, Order, suggestions
from .brands import ACTIONS, STANDARD, Answer, Rules, one_line, tidy
from .dates import SLOTS
from .db import BrandSettings, Conversation
from .desk_core import DeskCore, NotAllowed, iso
from .reader import system_prompt
from .replies import LANGUAGES, TONES, day_name, say
from .service import SAMPLE, NotFound

BRAND_NAME = re.compile(r"[^\W_][\w .,&'’+!()/-]{0,59}")
MAX_BRANDS = 200
CALLED = {"tone": "tone", "languages": "languages", "actions": "what the agent may do", "answers": "business rules", "notes": "notes for the AI"}


class BrandDesk(DeskCore):
    def brands(self) -> dict[str, Any]:
        """Every brand that was added or had a customer, with its settings, and how each tone sounds."""
        with self.db.session() as s:
            names = self._with_customers(s)
            saved = {row.brand: row for row in s.scalars(select(BrandSettings))}
        return {"brands": [{**self._brand(name, saved.get(name)), "customers": names[name]} for name in sorted({*names, *saved}, key=str.lower)],
                "ai_model": self.service.reader is not None,
                "examples": {tone: say("hello", "en", tone, name="Asha", brand="{brand}", item="Kurta", amount=399) for tone in TONES}}

    @staticmethod
    def _with_customers(s) -> Counter:
        brand = Conversation.order["brand"].as_string()
        return Counter(dict(s.execute(select(brand, func.count()).where(Conversation.source != SAMPLE).group_by(brand)).all()))

    def add_brand(self, name: str, by: str = "") -> str:
        """A new brand with the standard settings, or a removed one with its old settings. Returns its name."""
        name = one_line(name)
        if not BRAND_NAME.fullmatch(name):
            raise NotAllowed("Use letters, numbers and simple signs for the brand's name, 60 at most.")
        with self.service._lock("brands"), self.db.session() as s:
            saved = {row.brand.lower(): row for row in s.scalars(select(BrandSettings))}
            row = saved.get(name.lower())
            if (row and row.active) or (not row and name.lower() in map(str.lower, self._with_customers(s))):
                raise NotAllowed(f"{name} is already on the list.")
            if len(saved) >= MAX_BRANDS:
                raise NotAllowed(f"There can be {MAX_BRANDS} brands at most.")
            if row:
                row.active, row.changed_at, row.changed_by = True, self.service._now(), by
            else:
                row = self._standard(name, by)
                s.add(row)
            self.service.audit(s, by, "BRAND_ADDED", row.brand)
            return row.brand

    def remove_brand(self, name: str, by: str = "") -> None:
        """
        Nobody new is contacted for it. Conversations that are open go on with its
        settings, because those customers were promised an answer. A brand that never
        had a customer is really deleted.
        """
        with self.service._lock("brands"), self.db.session() as s:
            row, customers = s.get(BrandSettings, name), self._with_customers(s)[name]
            if row is None and not customers:
                raise NotFound(name)
            if customers:
                row = row or s.merge(self._standard(name, by))
                row.active, row.changed_at, row.changed_by = False, self.service._now(), by
            else:
                s.delete(row)
            self.service.audit(s, by, "BRAND_REMOVED", name, "its settings are kept" if customers else "it had no customers")

    def _standard(self, name: str, by: str) -> BrandSettings:
        return BrandSettings(brand=name, tone=STANDARD.tone, languages=list(STANDARD.languages), actions=list(STANDARD.actions),
                             answers=[], notes="", active=True, changed_at=self.service._now(), changed_by=by)

    @staticmethod
    def _brand(name: str, row: BrandSettings | None) -> dict[str, Any]:
        rules = row or STANDARD
        return {"name": name, "tone": rules.tone, "languages": list(rules.languages), "actions": list(rules.actions),
                "answers": list(rules.answers), "notes": rules.notes, "active": row.active if row else True,
                "changed_at": iso(row.changed_at) if row else None, "changed_by": row.changed_by if row else ""}

    def set_brand(self, name: str, tone: str, languages: list[str], actions: list[str], by: str = "",
                  answers: list[dict[str, Any]] | None = None, notes: str | None = None) -> None:
        """`answers` and `notes` are the brand's business rules. None leaves them as they are."""
        if name not in {brand["name"] for brand in self.brands()["brands"]}:
            raise NotFound(name)
        if answers is not None:
            answers = self._tidy(answers, name)
        languages, actions = [x for x in LANGUAGES if x in languages], [x for x in ACTIONS if x in actions]
        if tone not in TONES or not languages:
            raise NotAllowed("Choose a tone and at least one language.")
        with self.service._lock(f"brand:{name}"), self.db.session() as s:
            row = s.get(BrandSettings, name)
            if row is None:
                row = self._standard(name, by)
                s.add(row)
            new = {"tone": tone, "languages": languages, "actions": actions}
            if answers is not None:
                new["answers"] = answers
            if notes is not None:
                new["notes"] = notes.replace("\x00", "").strip()
            changed = [CALLED[key] for key, value in new.items() if getattr(row, key) != value]
            for key, value in new.items():
                setattr(row, key, value)
            row.changed_at, row.changed_by = self.service._now(), by
            self.service.audit(s, by, "BRAND_CHANGED", name, ", ".join(changed) or "saved without a change")

    @staticmethod
    def _tidy(answers: list[dict[str, Any]], brand: str) -> list[dict[str, Any]]:
        try:
            return tidy(answers, brand)
        except ValueError as exc:
            raise NotAllowed(str(exc)) from None

    def try_brand(self, name: str, tone: str, languages: list[str], actions: list[str], answers: list[dict[str, Any]],
                  notes: str, text: str = "") -> dict[str, Any]:
        """
        What the agent would say with these settings, before anyone saves them:
        the first message of a made-up customer who was not at home. Without the
        AI model, and nothing is stored or sent.
        """
        rules = Rules(tone, tuple(languages), tuple(actions), tuple(map(Answer.load, self._tidy(answers, name))), notes.strip())
        result: dict[str, Any] = {"prompt": system_prompt(rules, name)}
        if text := one_line(text):
            order = Order(name, "Kurta", 399, "CUSTOMER_NOT_REACHABLE", "", "Pune", "", "Asha")
            step, language = agent.handle(order, agent.new_state() | {"awaiting": "start"}, text, rules.language("en"), lambda _: True, rules)
            reading, unknown = step.reading, (say("not_understood", language), say("redirect", language, brand=name))
            result["says"] = " ".join(step.replies) or say("opted_out", language)
            result["by"] = ("rule" if reading and reading.by == "brand" else "unknown" if result["says"].startswith(unknown)
                            else "reader" if reading and reading.intent != "unclear" else "agent")
            result["because"] = str(reading) if result["by"] in ("rule", "reader") else ""
        return result

    def try_agent(self, texts: list[str]) -> dict[str, Any]:
        """
        The front page's "write as a customer": the real agent and a made-up order. The page sends
        everything the visitor wrote, so nothing is stored here. Nothing is sent to an AI or to the
        TMS either: `would` names what a yes would now have written there.
        """
        order, state, language = Order("Snitch", "Kurta", 399, "CUSTOMER_NOT_REACHABLE", "", "Pune", "", "Asha"), agent.new_state(), "en"
        state["awaiting"] = "start"
        for text in texts:
            step, language = agent.handle(order, state, text, language, lambda _: True)
            if step.writes or step.status in (OPTED_OUT, NEEDS_DESK, RESOLVED):
                break
        day = state["day"] and date.fromisoformat(state["day"])
        wish = ("stop" if step.status == OPTED_OUT else "person" if step.status == NEEDS_DESK else "return" if state["rto"]
                else "online" if state["prepaid"] else "address" if state["address"] else "day" if day or state["slot"] else "")
        does_not_suit = [what if what in SLOTS else f"{day_name(date.fromisoformat(what[:10]), 'en')} {what[11:]}".strip()
                         for what in state.get("refused", ())]
        return {"says": " ".join(step.replies) or (say("opted_out", language) if step.status == OPTED_OUT else ""), "language": language,
                "wish": wish, "day": day_name(day, "en") if day else "", "slot": state["slot"] or "", "not": does_not_suit,
                "for_the_courier": "; ".join(filter(None, map(state.get, ("leave_with", "about_call", "about_change")))),
                "by": "reader" if step.reading and step.reading.intent != "unclear" else "rules",
                "asks_for_yes": state["awaiting"] == "confirm" and not step.writes, "would": [action for action, _ in step.writes],
                "answers": [] if step.writes else suggestions(order, state, step.status, language)}
