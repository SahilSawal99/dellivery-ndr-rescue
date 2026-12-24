"""The settings of each brand."""
from fastapi import APIRouter, Depends

from .models import BrandChoice, BrandName, BrandTrial
from .site import Site


def routes(site: Site) -> APIRouter:
    ops, desk, admin = site.ops(), site.desk, site.may("admin")

    @ops.get("/brands")
    def brands() -> dict:
        return desk.brands()

    @ops.post("/brands")
    def set_brand(body: BrandChoice, by: str = Depends(admin)) -> dict:
        desk.set_brand(**body.model_dump(), by=by)
        return desk.brands()

    @ops.post("/brands/add")
    def add_brand(body: BrandName, by: str = Depends(admin)) -> dict:
        return {"added": desk.add_brand(body.name, by), **desk.brands()}

    @ops.post("/brands/remove")
    def remove_brand(body: BrandName, by: str = Depends(admin)) -> dict:
        desk.remove_brand(body.name, by)
        return desk.brands()

    @ops.post("/brands/try")
    def try_brand(body: BrandTrial) -> dict:
        """What the agent would say with these settings. Nothing is saved."""
        return desk.try_brand(**body.model_dump())
    return ops
