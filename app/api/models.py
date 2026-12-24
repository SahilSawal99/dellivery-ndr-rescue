"""What the endpoints accept. Anything else is refused before our code sees it."""
from datetime import date as Date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

Reason = Literal["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "CUSTOMER_REFUSED", "COD_NOT_READY"]


class StartRequest(BaseModel):
    awb: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    tms_api_key: str = Field(min_length=1, max_length=200)


NO_NUL = r"^[^\x00]*$"  # PostgreSQL does not take it, and would answer with an error


def _storable(text: str) -> str:
    """Without NUL, which PostgreSQL does not take."""
    text = text.replace("\x00", "")
    if not text.strip():
        raise ValueError("the message is empty")
    return text


class Trial(BaseModel):
    """What a visitor of the front page wrote so far."""
    texts: list[Annotated[str, Field(min_length=1, max_length=300), AfterValidator(_storable)]] = Field(min_length=1, max_length=6)


class MessageRequest(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=4000), AfterValidator(_storable)]


class DeskMessage(MessageRequest):
    sure: bool = False


class SignIn(BaseModel):
    name: str = Field("", max_length=30)
    password: str = Field(max_length=200)
    code: str = Field("", max_length=10)  # from their phone, if their login needs one


class Who(BaseModel):
    name: str = Field("", max_length=30)  # empty: the shared login


class Pause(BaseModel):
    paused: bool
    reason: Annotated[str, Field(max_length=200)] = ""


class NewIncident(BaseModel):
    kind: Literal["wrong_booking", "duplicate_booking", "privacy", "unauthorised", "wrong_message", "integration", "complaint"]
    note: str = Field("", max_length=1000)


class Numbers(BaseModel):
    numbers: list[Annotated[str, Field(max_length=30)]] = Field(min_length=1, max_length=500)


class NewConsent(Numbers):
    source: str = Field(max_length=60, pattern=NO_NUL)
    agreed_on: Date


class Finding(BaseModel):
    finding: Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(_storable)]


class NewAddress(BaseModel):
    line1: Annotated[str, Field(min_length=3, max_length=200), AfterValidator(_storable)]
    landmark: str = Field("", max_length=100)
    pincode: str = Field(max_length=10)


class DeskAction(BaseModel):
    action: Literal["reattempt", "rto", "address", "prepaid"]
    date: Date | None = None
    slot: Literal["morning", "afternoon", "evening"] | None = None
    address: NewAddress | None = None


class BusinessRule(BaseModel):
    asks: list[Annotated[str, Field(max_length=150)]] = Field(max_length=40)
    says: dict[Literal["en", "hinglish", "hi", "ta"], Annotated[str, Field(max_length=400)]]
    person: bool = False


class BrandChoice(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=NO_NUL)
    tone: Literal["friendly", "formal"]
    languages: list[Literal["en", "hinglish", "hi", "ta"]] = Field(min_length=1, max_length=4)
    actions: list[Literal["prepaid", "address", "rto"]] = Field(max_length=3)
    answers: list[BusinessRule] | None = Field(None, max_length=20)  # None: leave them as they are
    notes: str | None = Field(None, max_length=1500)


class BrandName(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=NO_NUL)


class Assignment(BaseModel):
    to: str = Field(max_length=30)


class ManyCases(Assignment):
    ids: list[Annotated[str, Field(pattern="^[0-9a-f]{32}$")]] = Field(min_length=1, max_length=100)


class Phone(BaseModel):
    phone: str = Field(min_length=10, max_length=20, pattern=r"^[+()\d\s-]+$")


class CaseStep(BaseModel):
    take_from: str = Field("", max_length=30)  # yes, from this colleague
    resolution: Literal["", "booked", "returned", "informed", "brand_takes_over", "not_reached", "duplicate", "other"] = ""


class CasePriority(BaseModel):
    priority: Literal["normal", "high"]


class NewNote(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(_storable)]


class BrandTrial(BrandChoice):
    answers: list[BusinessRule] = Field([], max_length=20)
    notes: str = Field("", max_length=1500)
    text: str = Field("", max_length=1000)


class TestShipment(BaseModel):
    reason: Reason
    brand: str = Field("", max_length=100, pattern=NO_NUL)  # one of ours; empty for whichever the sandbox picks
    language: Literal["en", "hi", "ta"]
