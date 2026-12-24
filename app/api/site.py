"""What all the endpoints share: the settings, the service, and the question of who is asking."""
import re
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request

from .. import webhooks
from ..auth import COOKIE, Auth
from ..background import Pace
from ..config import DEMO_PASSWORD, PRODUCTION, Settings
from ..consent import Consents
from ..daily import Daily
from ..desk import Desk
from ..limits import caller
from ..links import LinkEnded, NoLink
from ..pilot import Pilot
from ..service import SHARED, NotFound, Service
from ..sessions import Sessions

WHATSAPP_PATH = "/api/webhooks/whatsapp"
WRONG_LINKS = 20  # in 5 minutes, from one address
CHAT_ID = re.compile("[0-9a-f]{32}")


class Site:
    def __init__(self, config: Settings, service: Service) -> None:
        self.config, self.service = config, service
        self.desk, self.pace = Desk(service, config.prices, config.desk_sla_minutes), Pace(config.sleepy_database)
        service.only_brand = config.pilot_brand
        self.pilot = Pilot(service, config.prices, config.desk_sla_minutes)
        self.consents, self.daily = Consents(service), Daily(service)
        service.consent_required = config.whatsapp_consent_required
        service.held_back = config.app_env == PRODUCTION and not all(need["done"] for need in self.pilot.needs(config))
        self.sessions = Sessions(service.db)
        self.auth = Auth(config.ops_password, config.app_secret, config.ops_users, service.limit, self.sessions, config.ops_totp)
        self.per_chat, self.per_caller = service.limit("chat", 60), service.limit("caller", 300)  # a minute
        self._wrong_links = service.limit("wrong chat link", WRONG_LINKS, 300)
        self.webhook_part = webhooks.secret_part(config.app_secret)
        self.in_production = config.app_env == PRODUCTION
        self.desk.backups_expected = self.in_production
        self.is_demo = config.ops_password == DEMO_PASSWORD  # everybody has this password, so it cannot delete anything
        self.people = [*self.auth.names, *([SHARED] if config.ops_password else [])]
        self.workers = [name for name in self.people if self.auth.may(name, "agent")]  # who a case can be given to

    # -- customers -----------------------------------------------------------------------

    def opened_chat(self, request: Request, x_chat_key: Annotated[str, Header()] = "") -> str:
        """The conversation behind the link's key. Only wrong keys are counted, so that nobody can lock a customer out."""
        try:
            return self.service.links.open(x_chat_key)
        except (NoLink, LinkEnded) as exc:
            self._wrong_links.check(caller(request))
            if isinstance(exc, LinkEnded):
                raise HTTPException(410, "This link has ended. Please ask for a new one.") from None
            raise NotFound("chat link") from None

    def allow_message(self, conversation_id: str, request: Request) -> None:
        if not CHAT_ID.fullmatch(conversation_id):
            raise NotFound(conversation_id)
        self.per_caller.check(caller(request))
        self.per_chat.check(conversation_id)

    # -- colleagues ------------------------------------------------------------------------

    def signed_in(self, ops_session: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> str:
        """Who is asking. Every console endpoint needs it."""
        name = self.auth.who(ops_session)
        if name is None:
            raise HTTPException(401, "Please sign in.")
        return name

    def may(self, role: str):
        """For endpoints that not everybody may use. Hands over the name, as signed_in does."""
        def check(name: str = Depends(self.signed_in)) -> str:
            if not self.auth.may(name, role):
                raise HTTPException(403, f"Your login may not do this. It needs the role {role}.")
            return name
        return check

    def not_the_public_login(self, name: str, what: str) -> None:
        """Everybody has the demo's password, so what one visitor does there must not spoil it for the others."""
        if self.is_demo and not name:
            raise HTTPException(403, f"The public demo login cannot {what}.")

    def ops(self) -> APIRouter:
        """A group of console endpoints. Nobody reaches one of them without signing in."""
        return APIRouter(prefix="/api/ops", dependencies=[Depends(self.signed_in)])
