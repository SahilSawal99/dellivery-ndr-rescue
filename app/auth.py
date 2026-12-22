"""
Sign-in for the ops console: one shared password and a signed cookie.

The cookie holds only an expiry time and a signature made with APP_SECRET, so
it cannot be forged or extended, and nothing is stored on the server. Enough
for a pilot; a real rollout needs a login per person.
"""
import hashlib
import hmac
import threading
import time

COOKIE = "ops_session"
HOURS = 12
MAX_TRIES, TRY_WINDOW = 10, 300.0


class Auth:
    def __init__(self, password: str, secret: str) -> None:
        self._password, self._secret = password, secret.encode()
        self._failures: list[float] = []
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self._password)

    def _sign(self, expires: str) -> str:
        # The password is part of the signature, so changing it signs everyone out.
        return hmac.new(self._secret, f"{expires}.{self._password}".encode(), hashlib.sha256).hexdigest()

    def too_many_tries(self) -> bool:
        with self._lock:
            self._failures = [t for t in self._failures if time.time() - t < TRY_WINDOW]
            return len(self._failures) >= MAX_TRIES

    def sign_in(self, password: str) -> str | None:
        """A cookie value, or None if the password is wrong."""
        if not self.enabled or not hmac.compare_digest(password.encode(), self._password.encode()):
            with self._lock:
                self._failures.append(time.time())
            return None
        expires = str(int(time.time()) + HOURS * 3600)
        return f"{expires}.{self._sign(expires)}"

    def valid(self, cookie: str | None) -> bool:
        if not self.enabled or not cookie or "." not in cookie:
            return False
        expires, signature = cookie.split(".", 1)
        return expires.isdigit() and hmac.compare_digest(signature, self._sign(expires)) and int(expires) > time.time()
