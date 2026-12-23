"""
Keeps TMS keys encrypted (envelope encryption).

Every TMS key has its own random data key, which encrypts it. The data key is
stored beside it, itself encrypted with a master key. Master keys come from
CREDENTIAL_KEYS and are never in the database, so a copy of the database alone
opens nothing. To rotate: put a new master key first and keep the old one behind
it; rotate() then locks every data key again with the new one, at the next start.

Only Service asks the vault to open a key, and only to call the TMS.
"""
import base64
import hashlib
import hmac
import logging
import os
from collections.abc import Mapping
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import select

from .db import Credential, Database, new_id, now, upsert

log = logging.getLogger(__name__)
FROM_APP_SECRET = "app-secret"  # noqa: S105 (the name of the master key we make when CREDENTIAL_KEYS is empty)
NONCE = 12


class VaultError(Exception):
    """A stored key cannot be opened: its master key is missing, or somebody changed the row."""


def _encrypt(key: bytes, data: bytes, about: str) -> str:
    """`about` is not secret, but it is sealed in: a row copied over another one does not open."""
    nonce = os.urandom(NONCE)
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, data, about.encode())).decode()


def _decrypt(key: bytes, text: str, about: str) -> bytes:
    data = base64.b64decode(text)
    try:
        return AESGCM(key).decrypt(data[:NONCE], data[NONCE:], about.encode())
    except InvalidTag:
        raise VaultError("a stored TMS key does not open with this master key") from None


def master_keys(listed: str, app_secret: str) -> dict[str, bytes]:
    """
    CREDENTIAL_KEYS looks like "2027=<base64 of 32 bytes>, 2026=<...>"; the first one is in use.
    The one made from APP_SECRET comes last, so that a server can start without any and move on later.
    """
    keys = {}
    for pair in filter(str.strip, listed.split(",")):
        name, _, value = pair.strip().partition("=")
        try:
            keys[name] = base64.b64decode(value, validate=True)
        except ValueError:
            keys[name] = b""
        if not name or len(keys[name]) != 32:
            raise ValueError("CREDENTIAL_KEYS needs name=key pairs, each key 32 random bytes in base64 (openssl rand -base64 32)")
    keys.setdefault(FROM_APP_SECRET, HKDF(SHA256(), 32, None, b"tms credentials").derive(app_secret.encode()))
    return keys


class Vault:
    def __init__(self, db: Database, keys: str = "", app_secret: str = "local-development") -> None:  # noqa: S107
        self.db, self._masters, self._secret = db, master_keys(keys, app_secret), app_secret.encode()
        self._current = next(iter(self._masters))
        self._open: dict[str, str] = {}  # in memory only, so that every message does not decrypt it again

    def fingerprint(self, api_key: str) -> str:
        """Recognises a key without opening anything. Keyed, so it says nothing to who only has the database."""
        return hmac.new(self._secret, b"tms key " + api_key.encode(), hashlib.sha256).hexdigest()

    def seal(self, api_key: str) -> dict[str, Any]:
        """A new row for the credentials table."""
        row_id, data_key = new_id(), AESGCM.generate_key(256)
        return {"id": row_id, "fingerprint": self.fingerprint(api_key), "master": self._current, "created_at": now(),
                "data_key": _encrypt(self._masters[self._current], data_key, f"data key {row_id}"),
                "secret": _encrypt(data_key, api_key.encode(), f"tms key {row_id}")}

    def store(self, s, api_key: str) -> str:
        """The id of this key's row. The same key is stored once, also when two servers do it together."""
        s.execute(upsert(s, Credential).values(self.seal(api_key)).on_conflict_do_nothing())
        return s.scalar(select(Credential.id).where(Credential.fingerprint == self.fingerprint(api_key)))

    def open(self, credential_id: str) -> str:
        if credential_id not in self._open:
            with self.db.session() as s:
                row = s.get(Credential, credential_id)
            if row is None:
                raise VaultError("this TMS key was deleted")
            if len(self._open) >= 500:
                self._open.pop(next(iter(self._open)))
            self._open[credential_id] = self.unseal(vars(row))
        return self._open[credential_id]

    def unseal(self, row: Mapping[str, Any]) -> str:
        return _decrypt(self._data_key(row), row["secret"], f"tms key {row['id']}").decode()

    def _data_key(self, row: Mapping[str, Any]) -> bytes:
        if row["master"] not in self._masters:
            raise VaultError(f"the master key {row['master']!r} is not in CREDENTIAL_KEYS")
        return _decrypt(self._masters[row["master"]], row["data_key"], f"data key {row['id']}")

    def rotate(self) -> int:
        """Lock every data key with the master key in use. The TMS keys themselves are never opened."""
        moved = 0
        with self.db.session() as s:
            for row in s.scalars(select(Credential).where(Credential.master != self._current)):
                try:
                    data_key = self._data_key(vars(row))
                except VaultError as exc:
                    log.error("a TMS key could not be moved to the new master key: %s", exc)
                    continue
                row.data_key, row.master = _encrypt(self._masters[self._current], data_key, f"data key {row.id}"), self._current
                moved += 1
        return moved
