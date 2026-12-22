"""Audit the recorded and fresh suites using only the Python standard library."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent / "evidence"
CONFIGS = ((1, "local"), (2, "local"), (2, "unique"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(p):
    return p.read_text(encoding="utf-8")


def check_calls(r):
    calls, seats = r["results"], r["tickets"]
    require(
        not r["waiting"] and not r["active"] and not r["paused"], "Run still active"
    )
    require(r["turn"] == len(calls), "Missing response")
    require({x["node"] for x in calls} == set("AB"[: r["count"]]), "Wrong worker set")
    require(len({x["pid"] for x in calls}) == r["count"], "Worker PID count mismatch")
    saved = []
    for x in calls:
        require(
            x["event"] == r["event"] and x["pid"] == r["nodes"][x["node"]],
            "Wrong event or process",
        )
        require(x["status"] in (201, 409) and not x["drop"], "Unexpected HTTP outcome")
        if x["status"] == 201:
            saved.append([x["ticket"], x["buyer"], "B12"])
        else:
            require(x["ticket"] is None, "Conflict disclosed a ticket")
    require(
        sorted(saved) == sorted(seats) and len({t[0] for t in seats}) == len(seats),
        "Ticket log differs from database",
    )
    require(1 <= len(seats) <= r["count"], "Unexpected number of tickets")
    if r["mode"] == "unique":
        require(len(seats) == 1, "Duplicate after UNIQUE")


def audit(batch):
    totals = Counter()
    bad = Counter()
    records = []
    seen = set()
    for i, r in enumerate(batch, 1):
        try:
            check_calls(r)
            require(r["event"] not in seen, "Duplicate run")
            seen.add(r["event"])
            n, m = r["count"], r["mode"]
            gated = bool(r["before"])
            key = n, m, gated
            require((n, m) in CONFIGS, "Unknown setup")
            clients = 2 if gated else 20
            require(len(r["results"]) == r["clients"] == clients, "Wrong batch size")
            require(
                len({x["buyer"] for x in r["results"]}) == clients, "Repeated buyer"
            )
            tickets = len(r["tickets"])
            require(
                r["created"] == tickets and r["conflicts"] == clients - tickets,
                "Wrong status totals",
            )
            if gated:
                require(
                    sorted(w[0] for w in r["before"])
                    == ["box-" + letter for letter in "AB"[:n]],
                    "Missing blocked writer",
                )
                require(
                    tickets == (n if m == "local" else 1),
                    "Controlled reproduction failed",
                )
            totals[key] += 1
            bad[key] += int(tickets > 1)
            records.append(
                (n, m, int(gated), totals[key], clients, tickets, clients - tickets)
            )
        except (ValueError, KeyError, TypeError, IndexError) as err:
            raise ValueError(f"Run {i} failed verification. {err}") from err
    for n, m in CONFIGS:
        require(
            totals[n, m, True] == 3 and totals[n, m, False] == 20, "Incomplete suite"
        )
    return records, bad


def retry(items):
    require(len(items) == 2, "Missing retry cases")
    for mode, item in zip(("unique", "replay"), items):
        r = item["state"]
        require(
            r["mode"] == mode and item["browser_error"] == "net::ERR_EMPTY_RESPONSE",
            "Wrong retry case",
        )
        first, again = r["results"]
        require(
            first["drop"] and not again["drop"] and first["status"] == 201,
            "Response was not lost after creation",
        )
        require(
            (first["node"], again["node"]) == ("A", "B")
            and first["pid"] != again["pid"],
            "Expected a worker switch",
        )
        require(
            first["buyer"] == again["buyer"] == "Maya"
            and first["event"] == again["event"] == r["event"],
            "Retry changed the purchase",
        )
        require(
            r["tickets"] == [[first["ticket"], "Maya", "B12"]],
            "Retry changed the ticket",
        )
        if mode == "unique":
            require(
                again["status"] == 409
                and again["ticket"] is None
                and not first["op"]
                and not again["op"],
                "Unexpected unkeyed result",
            )
        else:
            require(
                first["op"]
                and first["op"] == again["op"]
                and again["status"] == 200
                and first["ticket"] == again["ticket"],
                "Replay mismatch",
            )


def check_capture(src, r, check):
    expected = {"double": "local", "fixed": "unique"}[src]
    require(r["mode"] == expected and r["count"] == 2, "Wrong recorded setup")
    require(
        len(r["results"]) == 2
        and {c["buyer"] for c in r["results"]} == {"Maya", "Chris"},
        "Unexpected buyer set",
    )
    check_calls(r)
    require(r["tickets"] == check, "Recording changed")


def recorded():
    for src, check in [
        ("double", [[2, "Chris", "B12"], [3, "Maya", "B12"]]),
        ("fixed", [[4, "Chris", "B12"]]),
    ]:
        r = json.loads(read(HERE / (src + ".json")))
        check_capture(src, r, check)
    retry(json.loads(read(HERE / "retries.json")))
    rows = list(csv.DictReader(read(HERE / "earlier.csv").splitlines()))
    require(len(rows) == 60, "Missing earlier results")
    for n, m in CONFIGS:
        subset = [r for r in rows if (int(r["workers"]), r["strategy"]) == (n, m)]
        require(
            [int(r["run"]) for r in subset] == list(range(1, 21))
            and all(
                r["clients"] == "20" and r["tickets"] in ("1", "2") for r in subset
            ),
            "Earlier run list mismatch",
        )
        require(
            sum(int(r["tickets"]) > 1 for r in subset)
            == (10 if (n, m) == (2, "local") else 0),
            "Earlier totals changed",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "suite",
        nargs="?",
        type=Path,
        help="Fresh results.json, or omit to verify the recording",
    )
    parser.add_argument(
        "--csv", type=Path, help="Write per-run counts to a new CSV file"
    )
    args = parser.parse_args()
    rows, bad = audit(json.loads(read(args.suite or HERE / "episode.json")))
    if args.suite is None:
        recorded()
        counts = [r[5] for r in rows if r[:3] == (2, "local", 0)]
        require(
            bad[2, "local", False] == 13 and counts[8:10] == [1, 2],
            "Episode totals or runs 9 and 10 changed",
        )
        print(
            "Verified both screen captures, both retries and the earlier recording (10/20)."
        )
    print(f"{len(rows)} runs, {sum(r[4] for r in rows)} purchase requests")
    for n, m in CONFIGS:
        print(
            f"{n} x {m:7} | double bookings with pause {bad[n, m, True]}/3 | without pause {bad[n, m, False]}/20"
        )
    if args.csv:
        with args.csv.open("x", encoding="utf8", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                [
                    "workers",
                    "strategy",
                    "paused",
                    "run",
                    "clients",
                    "created",
                    "conflicts",
                ]
            )
            w.writerows(rows)


if __name__ == "__main__":
    main()
