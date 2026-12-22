# One seat, two tickets

A reproducible Python and PostgreSQL lab from **Byteguts**. Take the last seat at a concert, issue two different tickets for it, then repeat the same experiment with a database constraint. Finally, drop a successful response and see what the buyer can recover.

**Start with the evidence** if you have five minutes and Python 3.11. You can audit the episode offline before installing anything.

```sh
python verify.py
python -m unittest -v test_evidence
python verify.py --csv runs.csv
```

The verifier matches successful HTTP responses with committed ticket IDs, buyers, process IDs and events. It checks all 1,218 purchase requests in the recorded suite, the separate on-screen examples and the two retry traces. It refuses to overwrite a CSV. Eight tests include intentionally inconsistent inputs so you can see which errors the verifier catches.

| Routing and rule | Paused writes, 2 buyers | Normal timing, 20 buyers |
| --- | ---: | ---: |
| A only, local lock | 0/3 | 0/20 |
| A and B, local locks | 3/3 | **13/20** |
| A and B, unique event and seat | 0/3 | **0/20** |

Each fraction counts runs in which more than one ticket was issued for B12. Run 9 passed and run 10 failed in the second row. An earlier recording produced 10/20 with the same setup. Your numbers will vary. Neither sample estimates the risk at a real ticket seller. The controlled reproduction is the regression test.

## Run it yourself

Use Python 3.11, Docker with Linux containers, and three free loopback ports starting at 47170. The app starts a disposable PostgreSQL 16 container from the official image and two local Python workers. Run all commands from this directory. No API keys, cloud login, Node or external database are required.

```sh
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# On Windows PowerShell, use .\.venv\Scripts\Activate.ps1 instead
python -m pip install -r requirements.txt
docker pull postgres:16-alpine
python server.py
```

Open http://127.0.0.1:47170/ on a desktop browser. Run one lab at a time. If those ports are busy, set the environment variable TICKET_LAB_PORT to another free base port before starting any command. The UI shares one experiment across tabs. **New run clears the lab table** and leaves its identity sequence in place. Press Ctrl+C in the terminal to stop workers and remove the database. Keep this deliberately simplified service on your own machine and use fictional buyers.

### 1. Catch two writers in the act

1. Choose **2 processes**, **Local lock**, **Pause writes**, then **New run**. Select seat 12 for Maya and Chris. Click **Buy both at once**.
2. Wait until two sessions are waiting to insert. In **PostgreSQL**, the ticket table should still be empty. Optionally run `python inspect_db.py sessions` in another activated terminal.
3. Return to **Sales** and click **Release lock**. Both buyers get a ticket. In the other terminal, run `python inspect_db.py duplicates`, then `python inspect_db.py migrate`. The rehearsal is expected to exit with an error on duplicate rows. It never commits the change.
4. Repeat with **UNIQUE (event, seat)**. You should see a 201 and a 409. Which buyer wins depends on timing. Try a single process with the local lock and expect only **one** blocked writer before release.

### 2. Lose the response after commit

Open http://127.0.0.1:47170/retry.html after finishing the previous run. Choose **UNIQUE only**, buy once and retry. The gateway closes the connection after A commits. B returns 409. Compare the buyer with the database row. Choose **UNIQUE + request key** for a fresh run and repeat. This time B returns 200 with the very same ticket A issued in that run. Refreshing the page loses the in-memory key.

### 3. Compare a fresh suite against the recording

Stop the interactive server first. Run with assertions enabled, without Python's -O flag.

```sh
python test.py
python analyze.py
python verify.py results.json --csv fresh.csv
python transactions.py
python retry_test.py
```

The first command launches a fresh lab, runs 9 paused and 60 unpaused trials and replaces **results.json**. The recorded data under **evidence/** stays intact. The verifier accepts a different unpaused total. The transaction test observes a waiting insert and tries both commit and rollback. Retry tests cover missing keys, mismatched buyers, changed inputs and concurrent retries across workers.

For a single unpaused round against a **running** demo, use `python test.py 2 local 20`, then `python test.py state`. Starting a round resets the lab. For a repeatable comparison across different client counts see [the experiment guide](docs/experiment.md).

## Where to start reading

- [sale.py](sale.py) has the three strategies. [schema.sql](schema.sql) shows the core invariant. The server applies the equivalent DDL as modes change.
- [server.py](server.py) routes requests, starts workers, manages the pause and injects one lost response. [app.js](app.js) and [retry.html](retry.html) are the two browser clients.
- [test.py](test.py), [transactions.py](transactions.py), [retry_test.py](retry_test.py) and [verify.py](verify.py) contain the probes and checks. The workflow under .github runs these on a Linux runner.
- [Experiment guide](docs/experiment.md) explains the traces and includes a small assignment. [Design review](docs/design-review.md) covers cancellations, migrations and retry boundaries.

The concert, buyers and ticket seller are fictional. Requests, database writes and observed waits are real. This lab has no authentication, billing, payment retries or recovery after a database restart.

## Optional browser regression test

To verify the sales UI after a reload, stop the demo and use the same virtual environment.

```sh
python -m pip install playwright
python -m playwright install chromium
python browser_test.py
```

The test reproduces the controlled race in both modes. It checks the number of committed tickets, reloads the page, checks both buyer cards against PostgreSQL and starts a fresh event. The retry page has a separate policy. A reload there loses the in-memory request key, so the browser cannot safely infer the result from a buyer name.
