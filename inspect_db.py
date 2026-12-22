"""Database checks and a rollback-only migration rehearsal."""

import subprocess
import sys

from server import docker

ids = docker("ps", "-q", "--filter", "label=byteguts=ticket-race-lab").split()
if len(ids) != 1:
    sys.exit("Start exactly one lab.")
queries = {
    "tickets": """SELECT id, buyer, event, seat
FROM tickets ORDER BY id;""",
    "duplicates": """SELECT event, seat, count(*) AS tickets
FROM tickets GROUP BY event, seat
HAVING count(*) > 1;""",
    "migrate": """BEGIN;
ALTER TABLE tickets
  ADD CONSTRAINT one_seat UNIQUE (event, seat);
ROLLBACK;""",
    "constraints": """SELECT conname, pg_get_constraintdef(oid)
FROM pg_constraint
WHERE conrelid = 'tickets'::regclass;""",
    "sessions": """SELECT application_name, pid, wait_event
FROM pg_stat_activity
WHERE application_name LIKE 'box-%'
  AND wait_event_type = 'Lock';""",
}
if len(sys.argv) != 2 or sys.argv[1] not in queries:
    sys.exit("Choose one of " + ", ".join(queries))
sql = queries[sys.argv[1]]
result = subprocess.run(
    [
        "docker",
        "exec",
        "-i",
        ids[0],
        "psql",
        "-v",
        "ON_ERROR_STOP=1",
        "-X",
        "-a",
        "-U",
        "postgres",
    ],
    input=sql + "\n",
    text=True,
    check=False,
)

sys.exit(result.returncode)
