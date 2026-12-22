"""Test retries after a lost response. Stop the demo first."""

from concurrent.futures import ThreadPoolExecutor
from http.client import RemoteDisconnected
from threading import Barrier
from uuid import uuid4

from server import PORT, db, request, run


def api(path, **kw):
    return request(PORT, "/" + path, kw or None)


def begin(mode):
    return api("start", count=2, mode=mode, paused=False)["event"]


def check(mode):
    event = begin(mode)
    args = {"event": event, "buyer": "Maya"}
    if mode == "replay":
        args["op"] = str(uuid4())
    try:
        api("buy", **args, drop=True)
    except RemoteDisconnected:
        pass
    else:
        raise AssertionError("Expected a disconnect before the response")
    first = api("state")
    assert first["results"][0]["node"] == "A" and first["results"][0]["drop"]
    number = first["tickets"][0][0]
    assert first["tickets"] == [[number, "Maya", "B12"]]
    result = api("buy", **args)
    assert result["node"] == "B"
    if mode == "replay":
        assert result["status"] == 200 and result["ticket"] == number
        for changes in ({"buyer": "Chris"}, {"op": str(uuid4())}):
            x = api("buy", **(args | changes))
            assert x["status"] == 409 and x["ticket"] is None
        assert api("buy", event=event, buyer="Maya")["status"] == 400
        # Same key and buyer with a different seat or event.
        import sale

        with db() as c:
            assert sale.replay(c, event, "B13", "Maya", args["op"]) == (None, 409)
            assert sale.replay(c, event + 1, "B12", "Maya", args["op"]) == (None, 409)
    else:
        assert result["status"] == 409 and result["ticket"] is None
    assert api("state")["tickets"] == first["tickets"]
    print(
        mode,
        "HTTP",
        result["status"],
        "ticket in response",
        result["ticket"],
        "in DB",
        number,
    )


def together():
    e = begin("replay")
    op = str(uuid4())
    gate = Barrier(2, timeout=10)

    def buy(_):
        gate.wait()
        return api("buy", event=e, buyer="Maya", op=op)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(buy, range(2))
    assert {a["node"], b["node"]} == {"A", "B"}
    assert {a["status"], b["status"]} == {200, 201}
    assert a["ticket"] == b["ticket"]
    assert api("state")["tickets"] == [[a["ticket"], "Maya", "B12"]]
    print("Concurrent calls with the same key returned one ticket.", a["ticket"])


if __name__ == "__main__":
    with run():
        check("unique")
        check("replay")
        together()
