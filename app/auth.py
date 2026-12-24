"""
Sign-in for the ops console: a password and a signed cookie.

There can be one shared password (OPS_PASSWORD, used for the public demo) and a
login for each person (OPS_USERS), whose name is then kept with what they do.
A person can also have a role. Without one they are an admin, as before.

    viewer  reads everything and changes nothing
    agent   works on conversations
    admin   also changes brands, reads the audit log and deletes personal data

The cookie holds only times, a name and a signature made with APP_SECRET, so it
cannot be forged or extended. Changing someone's password signs them out, and
signing out ends the session on the server too (sessions.py), so a copy of the
cookie is worth nothing.

A person can also need a one-time code from an app on their phone (OPS_TOTP,
RFC 6238). `python -m app.auth fatima` makes the secret for it.
"""
import base64
import binascii
import hashlib
import hmac
import re
import secrets
import struct
import sys
import time
from urllib.parse import quote

from .limits import Limit
from .sessions import Sessions

COOKIE = "ops_session"
HOURS = 12
MAX_TRIES, TRY_WINDOW = 10, 300.0
ROLES = ("viewer", "agent", "admin")  # each may also do what the ones before it may
MAX_TRIES_BY_ALL = 300  # in the same window, from however many addresses


STEP = 30  # seconds that a one-time code counts, as every authenticator app has it


class CodeNeeded(Exception):
    """The password is right, and the code from their phone is missing or wrong."""


def one_time_code(secret: str, step: int) -> str:
    """RFC 6238 with SHA-1 and 6 digits, which is what the apps make."""
    digest = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 10**6:06d}"


def _key(secret: str) -> bytes:
    secret = secret.replace(" ", "").upper()
    return base64.b32decode(secret + "=" * (-len(secret) % 8))


class Auth:
    def __init__(self, password: str, secret: str, users: str = "", make_limit=lambda name, count, seconds: Limit(count, seconds),
                 sessions: Sessions | None = None, codes: str = "") -> None:
        """`users` looks like "fatima=password one, ritu:agent=password two"."""
        people = [self._user(pair) for pair in users.split(",") if pair.strip()]
        self._passwords = {name: password for name, _, password in people}
        self._roles = {name: role for name, role, _ in people}
        self.names = sorted(self._passwords)
        self.has_names = bool(self._passwords)
        if password:
            self._passwords[""] = password  # the shared login has no name
        self._codes = dict(self._code(pair) for pair in codes.split(",") if pair.strip())
        self._sessions = sessions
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

    def _code(self, pair: str) -> tuple[str, str]:
        name, _, secret = pair.strip().partition("=")
        try:
            strong = len(_key(secret)) >= 16
        except (binascii.Error, ValueError):
            strong = False
        if name not in self.names or not strong:
            raise ValueError("OPS_TOTP needs name=secret pairs for people in OPS_USERS. Make a secret with: python -m app.auth name")
        return name, secret

    def needs_code(self, name: str) -> bool:
        return name in self._codes

    def may(self, name: str, role: str) -> bool:
        return ROLES.index(self.role(name)) >= ROLES.index(role)

    def role(self, name: str) -> str:
        return self._roles.get(name, "admin")

    def _sign(self, expires: str, session: str, name: str) -> str:
        return hmac.new(self._secret, f"{expires}.{session}.{name}.{self._passwords[name]}".encode(), hashlib.sha256).hexdigest()

    def too_many_tries(self, caller: str = "") -> bool:
        return self._wrong.full(caller) or self._wrong_by_all.full()

    def sign_in(self, password: str, name: str = "", caller: str = "", code: str = "") -> str | None:
        """A cookie value, or None if the name or password is wrong. CodeNeeded if only the one-time code is missing or wrong."""
        name = name.strip().lower()
        expected = self._passwords.get(name)
        if expected is None or not hmac.compare_digest(password.encode(), expected.encode()):
            self._count_wrong(caller)
            return None
        if name in self._codes and not self._code_is_right(name, code):
            if code:
                self._count_wrong(caller)  # six digits can be guessed, if nobody counts
            raise CodeNeeded
        began = time.time()
        expires, session = str(int(began) + HOURS * 3600), f"{int(began * 1000):012x}{secrets.token_hex(6)}"
        return f"{expires}.{session}{self._sign(expires, session, name)}" + (f".{name}" if name else "")

    def _count_wrong(self, caller: str) -> None:
        self._wrong.wait(caller)
        self._wrong_by_all.wait()

    def _code_is_right(self, name: str, code: str) -> bool:
        """Phones run a little fast or slow, so the code before and after counts too. Each code counts once."""
        now, code = int(time.time()) // STEP, code.replace(" ", "")
        for step in (now, now - 1, now + 1):
            if hmac.compare_digest(one_time_code(self._codes[name], step).encode(), code.encode()):
                return self._sessions is None or self._sessions.first_use(name, step)
        return False

    def who(self, cookie: str | None) -> str | None:
        """The name in a valid cookie ("" for the shared login), or None."""
        expires, _, rest = (cookie or "").partition(".")
        signed, _, name = rest.partition(".")
        session, signature = signed[:24], signed[24:]
        if not expires.isdigit() or name not in self._passwords:
            return None
        if not hmac.compare_digest(signature.encode(), self._sign(expires, session, name).encode()) or int(expires) <= time.time():
            return None
        if self._sessions and self._sessions.ended(session, name, int(session[:12], 16) / 1000):
            return None
        return name

    def sign_out(self, cookie: str | None) -> None:
        """End this session, also for a copy of its cookie."""
        if self._sessions and self.who(cookie) is not None:
            self._sessions.end((cookie or "").partition(".")[2][:24])

    def sign_out_everywhere(self, name: str) -> None:
        if self._sessions:
            self._sessions.end_all(name)

    def valid(self, cookie: str | None) -> bool:
        return self.who(cookie) is not None


if __name__ == "__main__":
    who = (sys.argv[1:] or ["name"])[0]
    made = base64.b32encode(secrets.token_bytes(20)).decode()
    print(f"In OPS_TOTP:       {who}={made}")
    print(f"For the phone app: otpauth://totp/{quote('NDR desk')}:{quote(who)}?secret={made}&issuer={quote('NDR desk')}")
