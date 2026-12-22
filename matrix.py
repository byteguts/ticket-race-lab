"""Compare contention across client counts. Run with the interactive server stopped."""

import argparse
import csv
import time

from server import run
from test import cycle
from verify import CONFIGS, check_calls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", type=int, nargs="+", default=[2, 4, 8, 16])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--output", default="matrix.csv")
    args = parser.parse_args()
    if not 1 <= args.runs <= 50 or not all(2 <= n <= 32 for n in args.clients):
        parser.error("Use 1 to 50 runs and 2 to 32 clients.")
    if len(set(args.clients)) != len(args.clients):
        parser.error("Client counts must be distinct.")
    with open(args.output, "x", encoding="utf-8", newline="") as stream, run():
        writer = csv.writer(stream)
        writer.writerow(
            [
                "workers",
                "strategy",
                "clients",
                "run",
                "event",
                "created",
                "conflicts",
                "round_ms",
            ]
        )
        for n in args.clients:
            for workers, mode in CONFIGS:
                bad = 0
                for attempt in range(1, args.runs + 1):
                    start = time.perf_counter()
                    row = cycle(workers, mode, False, n, False)
                    elapsed = round((time.perf_counter() - start) * 1000, 2)
                    check_calls(row)
                    bad += row["created"] > 1
                    writer.writerow(
                        [
                            workers,
                            mode,
                            n,
                            attempt,
                            row["event"],
                            row["created"],
                            row["conflicts"],
                            elapsed,
                        ]
                    )
                stream.flush()
                print(
                    f"{n} buyers, {workers} x {mode} | double bookings {bad}/{args.runs}"
                )


if __name__ == "__main__":
    main()
