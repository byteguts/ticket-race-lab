# How to read the experiment

```mermaid
flowchart LR
 M[Maya] --> G[HTTP gateway]
 C[Chris] --> G
 G --> A[Python process A]
 G --> B[Python process B]
 A --> D[(PostgreSQL tickets)]
 B --> D
 T[Optional test session] -. holds SHARE .-> D
```

Both workers run from the start. Only routing changes. Each has one module-level threading.Lock. That lock covers the whole local check and transaction. The transaction context exits first, so a second thread using the same lock sees the committed result. A thread in another process has its own lock.

The controlled run uses a separate SHARE table lock that permits the availability queries but delays writes. The observer polls pg_stat_activity until the expected writers are waiting. Two local workers reaching INSERT proves that neither lookup found a ticket. Once released, both can commit. With UNIQUE in place both reach INSERT directly and at most one succeeds. The test pauses the writers to expose an ordering. During the unpaused suite a barrier starts the clients together without holding a table lock.

A different kind of wait appears in transactions.py. B tries the same unique pair while A's insert is uncommitted. A commit leaves no returned row for B. A rollback lets B insert. Selling the same seat for another event still works. A ticket number gap alone says nothing about the number of sales. Inspect rows and responses together.

## Data map

- evidence/episode.json contains 69 fresh events. Each record includes before (blocked session snapshots), count (routed workers), mode, clients, results and tickets. An empty before means the unpaused group. Ticket tuples are arranged as [id, buyer, seat]. The event is on the enclosing record. The results array is in completion order.
- evidence/earlier.csv contains counts for the earlier 60 unpaused runs. It is an aggregate, so individual responses cannot be checked against it.
- evidence/double.json and fixed.json are the two separate UI captures for the same seat. In the first, Chris had ticket 2 and Maya had ticket 3. In the next, Chris had ticket 4.
- evidence/retries.json comes from a separate session. The operator recorded 201 before the gateway disconnected the browser. The browser saw a network error, followed by either 409 or 200. IDs restart in a fresh database. Demo operation UUIDs identify synthetic requests.
- verify.py checks consistency and counts. These checks cannot establish provenance independently of the files.

## Exercise • change the load

Run `python matrix.py --clients 2 4 8 16 --runs 5 --output matrix.csv` with the interactive lab stopped. Each row represents one fresh event and includes elapsed wall time for the whole round. Compare the number of double bookings, grouped by strategy and client count. Do not treat the elapsed column as a database benchmark. It includes setup, HTTP, connection and teardown work within the round.

Predict what adding more client threads changes. With two local workers, can the lab ever create three tickets for one event? Trace who owns each lock and when the transaction ends. Compare the first file with a second run using a different filename.

```sh
python matrix.py --clients 2 4 8 16 --runs 5 --output second.csv
```

The script creates a new file each time. Choose fresh paths if a file already exists. A clean unpaused run cannot establish correctness. The controlled trial in test.py still matters.
