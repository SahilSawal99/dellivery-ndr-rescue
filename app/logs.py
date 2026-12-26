"""
Logs: one JSON object per line, with personal data masked.

Every line written while handling a request carries that request's id. The same
id is sent back in the X-Request-ID header and in the text of a 500 error, so
"it broke, reference 3f2a..." leads straight to the lines that explain it. Each run
of a background job has an id of its own, which begins with "job-".
"""
import json
import logging
import traceback
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from .masking import mask

request_id: ContextVar[str] = ContextVar("request_id", default="-")


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
                "level": record.levelname, "logger": record.name, "request_id": request_id.get(),
                "message": mask(record.getMessage())}
        line |= getattr(record, "fields", {})
        if record.exc_info:
            line["error"] = mask(self._explain(record.exc_info[1]))
        return json.dumps(line, ensure_ascii=False, default=str)

    @classmethod
    def _explain(cls, error: BaseException, depth: int = 0) -> str:
        """
        Where it broke and what kind it was. The message is left out unless it is one of our own: PostgreSQL repeats
        the whole row in it ("Failing row contains ..."), and Python the text it could not read. Both can be what a customer wrote.
        """
        before = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        original = getattr(error, "orig", None)
        kind = f"{type(error).__name__} {type(original).__name__ if original else ''} {getattr(original, 'sqlstate', None) or ''}".strip()
        said = f": {error}" if type(error).__module__.startswith("app.") else " (message left out: it can hold personal data)"
        first = f"{cls._explain(before, depth + 1)}\nand then\n" if before and depth < 5 else ""
        return first + "".join(traceback.format_tb(error.__traceback__)) + kind + said


def set_up() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for name in ("uvicorn", "uvicorn.error"):  # let the server's own lines through our handler too
        logging.getLogger(name).handlers.clear()
        logging.getLogger(name).propagate = True
    # Uvicorn's access log prints full addresses, and a chat's address is the key
    # to it. main.py writes its own line, with the route instead of the address.
    logging.getLogger("uvicorn.access").disabled = True
