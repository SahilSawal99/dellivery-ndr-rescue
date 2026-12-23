"""
Sign-in for the ops console: a password and a signed cookie.

There can be one shared password (OPS_PASSWORD, used for the public demo) and a
login for each person (OPS_USERS), whose name is then kept with what they do.

The cookie holds only an expiry time, a name and a signature made with
APP_SECRET, so it cannot be forged or extended, and nothing is stored on the
server. Changing someone's password signs them out.
"""
import hashlib
import hmac
import re
import threading
import time
from collections import defaultdict

COOKIE = "ops_session"
HOURS = 12
MAX_TRIES, TRY_WINDOW = 10, 300.0
MAX_TRIES_BY_ALL = 300  # in the same window, from however many addresses


class Auth:
    def __init__(self, password: str, secret: str, users: str = "") -> None:
        """`users` looks like "fatima=password one, ritu=password two"."""
        self._passwords = dict(self._user(pair) for pair in users.split(",") if pair.strip())
        self.has_names = bool(self._passwords)
        if password:
            self._passwords[""] = password  # the shared login has no name
        self._secret = secret.encode()
        self._failures: defaultdict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self._passwords)

    @staticmethod
    def _user(pair: str) -> tuple[str, str]:
        name, _, password = pair.strip().partition("=")
        if not re.fullmatch(r"[a-z0-9_-]{1,30}", name) or len(password) < 10:
            raise ValueError("OPS_USERS needs name=password pairs: simple lower-case names, passwords of 10 or more characters")
        return name, password

    def _sign(self, expires: str, name: str) -> str:
        return hmac.new(self._secret, f"{expires}.{name}.{self._passwords[name]}".encode(), hashlib.sha256).hexdigest()

    def too_many_tries(self, caller: str = "") -> bool:
        """Counted for each caller, so that a stranger guessing cannot lock the desk out."""
        now = time.time()
        with self._lock:
            self._failures = defaultdict(list, {who: recent for who, tries in self._failures.items()
                                                if (recent := [t for t in tries if now - t < TRY_WINDOW])})
            return len(self._failures.get(caller, ())) >= MAX_TRIES or sum(map(len, self._failures.values())) >= MAX_TRIES_BY_ALL

    def sign_in(self, password: str, name: str = "", caller: str = "") -> str | None:
        """A cookie value, or None if the name or password is wrong."""
        name = name.strip().lower()
        expected = self._passwords.get(name)
        if expected is None or not hmac.compare_digest(password.encode(), expected.encode()):
            with self._lock:
                self._failures[caller].append(time.time())
            return None
        expires = str(int(time.time()) + HOURS * 3600)
        return f"{expires}.{self._sign(expires, name)}" + (f".{name}" if name else "")

    def who(self, cookie: str | None) -> str | None:
        """The name in a valid cookie ("" for the shared login), or None."""
        expires, _, rest = (cookie or "").partition(".")
        signature, _, name = rest.partition(".")
        if not expires.isdigit() or name not in self._passwords:
            return None
        good = hmac.compare_digest(signature.encode(), self._sign(expires, name).encode()) and int(expires) > time.time()
        return name if good else None

    def valid(self, cookie: str | None) -> bool:
        return self.who(cookie) is not None
