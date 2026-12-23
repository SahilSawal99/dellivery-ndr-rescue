"""
Sign-in for the ops console: a password and a signed cookie.

There can be one shared password (OPS_PASSWORD, used for the public demo) and a
login for each person (OPS_USERS), whose name is then kept with what they do.
A person can also have a role. Without one they are an admin, as before.

    viewer  reads everything and changes nothing
    agent   works on conversations
    admin   also changes brands, reads the audit log and deletes personal data

The cookie holds only an expiry time, a name and a signature made with
APP_SECRET, so it cannot be forged or extended, and nothing is stored on the
server. Changing someone's password signs them out.
"""
import hashlib
import hmac
import re
import time

from .limits import Limit

COOKIE = "ops_session"
HOURS = 12
MAX_TRIES, TRY_WINDOW = 10, 300.0
ROLES = ("viewer", "agent", "admin")  # each may also do what the ones before it may
MAX_TRIES_BY_ALL = 300  # in the same window, from however many addresses


class Auth:
    def __init__(self, password: str, secret: str, users: str = "", make_limit=lambda name, count, seconds: Limit(count, seconds)) -> None:
        """`users` looks like "fatima=password one, ritu:agent=password two"."""
        people = [self._user(pair) for pair in users.split(",") if pair.strip()]
        self._passwords = {name: password for name, _, password in people}
        self._roles = {name: role for name, role, _ in people}
        self.names = sorted(self._passwords)
        self.has_names = bool(self._passwords)
        if password:
            self._passwords[""] = password  # the shared login has no name
        self._secret = secret.encode()
        # Counted for each caller, so that a stranger guessing cannot lock the desk out.
        self._wrong = make_limit("wrong password", MAX_TRIES, TRY_WINDOW)
        self._wrong_by_all = make_limit("wrong password by anyone", MAX_TRIES_BY_ALL, TRY_WINDOW)

    @property
    def enabled(self) -> bool:
        return bool(self._passwords)

    @staticmethod
    def _user(pair: str) -> tuple[str, str, str]:
        who, _, password = pair.strip().partition("=")
        name, colon, role = who.partition(":")
        if not re.fullmatch(r"[a-z0-9_-]{1,30}", name) or len(password) < 10 or (colon and role not in ROLES):
            raise ValueError("OPS_USERS needs name=password or name:role=password pairs: simple lower-case names, "
                             f"passwords of 10 or more characters, and one of the roles {', '.join(ROLES)}")
        return name, role or "admin", password

    def may(self, name: str, role: str) -> bool:
        return ROLES.index(self.role(name)) >= ROLES.index(role)

    def role(self, name: str) -> str:
        return self._roles.get(name, "admin")

    def _sign(self, expires: str, name: str) -> str:
        return hmac.new(self._secret, f"{expires}.{name}.{self._passwords[name]}".encode(), hashlib.sha256).hexdigest()

    def too_many_tries(self, caller: str = "") -> bool:
        return self._wrong.full(caller) or self._wrong_by_all.full()

    def sign_in(self, password: str, name: str = "", caller: str = "") -> str | None:
        """A cookie value, or None if the name or password is wrong."""
        name = name.strip().lower()
        expected = self._passwords.get(name)
        if expected is None or not hmac.compare_digest(password.encode(), expected.encode()):
            self._wrong.wait(caller)
            self._wrong_by_all.wait()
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
