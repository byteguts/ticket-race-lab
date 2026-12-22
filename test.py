import json
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from server import PORT, request, run


def api(path, x=None):
    return request(PORT, "/" + path, x)


def cycle(count, mode, pause, n=2, verbose=True):
    event = api("start", {"count": count, "mode": mode, "paused": pause})["event"]
    gate = threading.Barrier(n, timeout=15)

    def buy(k):
        gate.wait()
        return api(
            "buy",
            {
                "event": event,
                "buyer": ["Maya", "Chris"][k] if k < 2 else "Fan" + str(k),
            },
        )

    with ThreadPoolExecutor(n) as pool:
        calls = [pool.submit(buy, i) for i in range(n)]
        waiting = []
        if pause:
            try:
                for _ in range(120):
                    snap = api("state")
                    waiting = snap["waiting"]
                    if len(waiting) == count and snap["active"] == 2:
                        break
                    time.sleep(0.025)
                assert len(waiting) == count and snap["tickets"] == []
                if verbose:
                    print(
                        "Before insert   ",
                        "  ".join(w[0] for w in waiting),
                        " | tickets in DB: 0",
                        flush=True,
                    )
            finally:
                api("release", {})
        out = [f.result() for f in calls]
    state = api("state")
    codes = Counter(r["status"] for r in out)
    assert len({r["pid"] for r in out}) == count
    assert len(state["tickets"]) == codes[201] and codes[201] + codes[409] == n
    assert all(t[2] == "B12" for t in state["tickets"])
    if mode == "unique" or count == 1:
        assert codes[201] == 1
    elif pause:
        assert codes[201] == 2
    if verbose:
        print(f"HTTP 201: {codes[201]:2}    HTTP 409: {codes[409]:2}")
        for t in state["tickets"]:
            print(f"Seat {t[2]}     ticket #{t[0]}    {t[1]}")
    return dict(
        before=waiting, clients=n, created=codes[201], conflicts=codes[409], **state
    )


def suite():
    results = []
    for count, mode in [(1, "local"), (2, "local"), (2, "unique")]:
        print(f"Paused    | {count} x {mode} | 3 runs", flush=True)
        for _ in range(3):
            results.append(cycle(count, mode, True, 2, False))
    for count, mode in [(1, "local"), (2, "local"), (2, "unique")]:
        print(f"Unpaused | {count} x {mode} | 20 runs with 20 clients", flush=True)
        batch = [cycle(count, mode, False, 20, False) for _ in range(20)]
        results += batch
        print("Double sales:", sum(r["created"] > 1 for r in batch), "/ 20", flush=True)
    with open("results.json", "w", encoding="utf8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with run():
            suite()
    elif sys.argv[1] == "state":
        s = api("state")
        print("Processes:", s["nodes"])
        for i, buyer, seat in s["tickets"]:
            print(f"#{i}    {buyer:<8} {seat}")
        print("Tickets for B12:", len(s["tickets"]))
    else:
        if (
            len(sys.argv) != 4
            or sys.argv[1] not in ("1", "2")
            or sys.argv[2] not in ("local", "unique")
            or not sys.argv[3].isdigit()
            or not 2 <= int(sys.argv[3]) <= 32
        ):
            sys.exit(
                "Usage for a running lab: python test.py {1,2} {local,unique} CLIENTS (2 to 32)"
            )
        count = int(sys.argv[1])
        mode = sys.argv[2]
        n = int(sys.argv[3])
        cycle(count, mode, False, n)
