"""
Run this once after restoring a backup, before the server starts:

    python -m app.after_restore [days]

It uses the server's own settings. See docs/operations.md, "When the database is lost".
"""
import sys

from .config import settings
from .main import _own_service


def main() -> int:
    found = _own_service(settings).catch_up(int(sys.argv[1]) if len(sys.argv) > 1 else 14)
    print(f"Asked the TMS about {found['asked']} conversations. {found['stopped']} had said STOP since the backup, and "
          f"{found['to_desk']} were booked or sent back since, so a person has to look at them. {found['unknown']} got no answer.")
    return 1 if found["unknown"] else 0


if __name__ == "__main__":
    sys.exit(main())
