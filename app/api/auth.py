"""Signing in and out of the console, and who somebody is."""
import re
from functools import partial

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..auth import COOKIE, HOURS
from ..config import DEMO_PASSWORD
from ..limits import caller
from ..service import SAMPLE, SHARED, Service
from .models import SignIn
from .site import Site


def _audit(service: Service, by: str, action: str) -> None:
    with service.db.session() as s:
        service.audit(s, by if re.fullmatch(r"[a-z0-9_-]{0,30}", by) else "?", action)


def routes(site: Site) -> APIRouter:
    api, config, service, auth, desk = APIRouter(), site.config, site.service, site.auth, site.desk

    @api.get("/api/ops/sign-in")
    def sign_in_hint() -> dict:
        """What the sign-in page should show: a name field, and the public demo password. Never any other password."""
        return {"names": auth.has_names, "demo_password": DEMO_PASSWORD if config.ops_password == DEMO_PASSWORD else None}

    @api.post("/api/ops/sign-in")
    def sign_in(body: SignIn, request: Request, response: Response) -> dict:
        if not auth.enabled:
            raise HTTPException(503, "The console has no password yet. Set OPS_PASSWORD on the server.")
        audit = partial(_audit, service, body.name.strip().lower() if auth.has_names else "")
        if auth.too_many_tries(caller(request)):
            raise HTTPException(429, "Too many wrong passwords. Try again in 5 minutes.")
        cookie = auth.sign_in(body.password, body.name, caller(request))
        if cookie is None:
            audit("SIGN_IN_FAILED")
            raise HTTPException(401, "Wrong name or password." if auth.has_names else "Wrong password.")
        audit("SIGNED_IN")
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(COOKIE, cookie, max_age=HOURS * 3600, httponly=True, samesite="strict", secure=https)
        return {"ok": True}

    ops, signed_in = site.ops(), site.signed_in

    @ops.get("/me")
    def me(name: str = Depends(signed_in)) -> dict:
        return {"name": name or SHARED, "role": auth.role(name), "people": site.people, "workers": site.workers, 
                "sla_minutes": config.desk_sla_minutes,
                "sample": config.sample_data, "start": SAMPLE if config.sample_data else desk.best_view(),
                "environment": config.app_env, "can_try": bool(config.tms_api_key) and not site.in_production,
                "may_delete": auth.may(name, "admin") and not (site.is_demo and not name)}

    @ops.post("/sign-out")
    def sign_out(response: Response) -> dict:
        response.delete_cookie(COOKIE)
        return {"ok": True}

    api.include_router(ops)
    return api
