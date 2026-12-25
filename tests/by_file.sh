#!/usr/bin/env bash
# Every test, several files at a time. The same as `pytest`, in a quarter of the time.
#
#     bash tests/by_file.sh [files at a time]
#
# On PostgreSQL every test wipes its database, so each file needs its own. SERVER is the address without the database's
# name (postgresql+psycopg://user:password@host:port), and CREATE_DB the command that creates one, for example "createdb".
one() {
  name=$(basename "$1" .py)
  if [ -n "$SERVER" ]; then $CREATE_DB "$name" || exit 1; export TEST_DATABASE_URL="$SERVER/$name"; fi
  if said=$(pytest -q "$1" 2>&1); then echo "$1: $(tail -1 <<< "$said")"; else echo "$said"; exit 1; fi
}
export -f one
ls tests/test_*.py | xargs -P "${1:-4}" -I{} bash -c 'one {}'
