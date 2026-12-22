"""Local lab only. No payments or real user data."""

import contextlib
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import psycopg

import sale

ROOT = Path(__file__).parent.resolve()
HOST = "127.0.0.1"
PORT = int(os.getenv("TICKET_LAB_PORT", "47170"))


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=180).strip()


def db(name="operator"):
    return psycopg.connect(
        os.environ["TICKET_LAB_DSN"],
        application_name=name,
        autocommit=True,
        connect_timeout=3,
    )


class HTTP(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, status=200, mime="application/json"):
        buf = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(buf)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(buf)

    def payload(self):
        return json.loads(self.rfile.read(int(self.headers["content-length"])))


class Cashier(HTTP):
    def do_POST(self):
        x = self.payload()
        with db("box-" + self.server.node) as conn:
            if x["mode"] == "replay":
                row, code = sale.replay(conn, x["event"], "B12", x["buyer"], x["op"])
            else:
                fn = sale.local if x["mode"] == "local" else sale.unique
                row = fn(conn, x["event"], "B12", x["buyer"])
                code = 201 if row else 409
        self.send(
            {
                "node": self.server.node,
                "buyer": x["buyer"],
                "ticket": row[0] if row else None,
                "pid": os.getpid(),
                "event": x["event"],
            },
            code,
        )


def request(port, path, data=None):
    con = HTTPConnection(HOST, port, timeout=95)
    try:
        con.request(
            "GET" if data is None else "POST",
            path,
            None if data is None else json.dumps(data),
            {"Content-Type": "application/json"},
        )
        r = con.getresponse()
        return dict(json.loads(r.read()), status=r.status)
    finally:
        con.close()


class Server(ThreadingHTTPServer):
    request_queue_size = 128


class Lab:
    def __init__(self):
        self.guard = threading.RLock()
        self.active = 0
        self.gate = None
        self.event = 0
        self.results = []
        self.nodes = {}
        with db() as c:
            c.execute("""CREATE TABLE tickets (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                event int NOT NULL, seat text NOT NULL, buyer text NOT NULL)""")
        self.start(1, "local", False)

    def release(self):
        with self.guard:
            if self.gate:
                self.gate.commit()
                self.gate.close()
                self.gate = None

    def start(self, count, mode, paused):
        with self.guard:
            if count not in (1, 2) or mode not in ("local", "unique", "replay"):
                raise ValueError("Unknown mode")
            if self.active:
                raise ValueError("Wait for active requests to finish")
            self.release()
            with db() as c:
                c.execute("TRUNCATE tickets")
                c.execute("ALTER TABLE tickets DROP CONSTRAINT IF EXISTS one_seat")
                c.execute("ALTER TABLE tickets DROP COLUMN IF EXISTS operation")
                if mode == "replay":
                    c.execute("ALTER TABLE tickets ADD COLUMN operation uuid NOT NULL")
                    c.execute("ALTER TABLE tickets ADD UNIQUE (buyer, operation)")
                if mode != "local":
                    c.execute(
                        "ALTER TABLE tickets ADD CONSTRAINT one_seat UNIQUE (event, seat)"
                    )
            self.event += 1
            self.count, self.mode, self.turn = count, mode, 0
            self.results = []
            if paused:
                self.gate = db("test-pause")
                self.gate.autocommit = False
                self.gate.execute("LOCK TABLE tickets IN SHARE MODE")
            return {"event": self.event}

    def buy(self, x):
        with self.guard:
            if not isinstance(x.get("buyer"), str) or not x["buyer"].strip():
                return {"error": "Buyer required", "status": 400}
            if x.get("event") != self.event:
                return {"stale": True, "status": 409}
            op = None
            if self.mode == "replay":
                import uuid

                try:
                    op = str(uuid.UUID(str(x.get("op"))))
                except ValueError:
                    return {"error": "Expected a UUID request key", "status": 400}
            node = self.turn % self.count
            self.turn += 1
            self.active += 1
            payload = {
                "buyer": str(x["buyer"])[:25],
                "event": self.event,
                "mode": self.mode,
                "op": op,
            }
        try:
            r = request(PORT + 1 + node, "/buy", payload)
            r["op"] = op
            r["drop"] = bool(x.get("drop") is True and r["status"] == 201)
            with self.guard:
                self.results.append(r)
            return r
        finally:
            with self.guard:
                self.active -= 1

    def state(self):
        with self.guard, db() as c:
            wait = c.execute("""SELECT application_name, pid,wait_event
              FROM pg_stat_activity WHERE application_name LIKE 'box-%'
              AND wait_event_type='Lock' AND query ILIKE '%INSERT INTO tickets%'
              ORDER BY application_name""").fetchall()
            tickets = c.execute(
                "SELECT id, buyer, seat FROM tickets ORDER BY id"
            ).fetchall()
            return {
                "event": self.event,
                "mode": self.mode,
                "count": self.count,
                "active": self.active,
                "turn": self.turn,
                "paused": bool(self.gate),
                "waiting": wait,
                "tickets": tickets,
                "nodes": self.nodes,
                "results": self.results[:],
            }


class Gateway(HTTP):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/state":
            snapshot = lab.state()
            try:
                return self.send(snapshot)
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                # A page reload may cancel a read-only poll before we send the response.
                return
        types = {
            "/": "text/html",
            "/retry.html": "text/html",
            "/app.js": "text/javascript",
        }
        if path in types:
            file = "index.html" if path == "/" else path[1:]
            return self.send(
                (ROOT / file).read_bytes(), mime=types[path] + "; charset=utf-8"
            )
        self.send({}, 404)

    def do_POST(self):
        if (
            self.headers.get("Host") != f"{HOST}:{PORT}"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send({}, 403)
        if (
            self.headers.get("Origin", f"http://{HOST}:{PORT}")
            != f"http://{HOST}:{PORT}"
        ):
            return self.send({}, 403)
        x = self.payload()
        if self.path == "/buy":
            result = lab.buy(x)
            # Local fault injection. The worker has already committed.
            if result.get("drop"):
                self.close_connection = True
                self.connection.shutdown(socket.SHUT_RDWR)
                self.connection.close()
                return
            self.send(result, result["status"])
        elif self.path == "/release":
            lab.release()
            self.send({})
        elif self.path == "/start":
            try:
                self.send(lab.start(x["count"], x["mode"], x["paused"]))
            except (KeyError, ValueError, AssertionError):
                self.send({"error": "busy"}, 409)
        else:
            self.send({}, 404)


@contextlib.contextmanager
def run():
    global lab
    server = Server((HOST, PORT), Gateway)
    pwd = secrets.token_hex(24)
    cid = docker(
        "run",
        "-d",
        "--rm",
        "--label",
        "byteguts=ticket-race-lab",
        "--tmpfs",
        "/var/lib/postgresql/data:rw,size=256m",
        "-p",
        "127.0.0.1::5432",
        "-e",
        "POSTGRES_PASSWORD=" + pwd,
        "postgres:16-alpine",
    )
    ps = []
    try:
        port = int(docker("port", cid, "5432/tcp").rsplit(":", 1)[1])
        os.environ["TICKET_LAB_DSN"] = (
            f"postgresql://postgres:{pwd}@127.0.0.1:{port}/postgres"
        )
        for _ in range(80):
            try:
                with db() as c:
                    print("PostgreSQL", c.execute("SHOW server_version").fetchone()[0])
                break
            except psycopg.Error:
                time.sleep(0.35)
        else:
            raise RuntimeError("Database unavailable")
        lab = Lab()
        for i, k in enumerate("AB", 1):
            proc = subprocess.Popen(
                [sys.executable, __file__, "worker", k, str(PORT + i)]
            )
            ps.append(proc)
            for _ in range(60):
                if proc.poll() is not None:
                    raise RuntimeError("Port already in use")
                try:
                    socket.create_connection((HOST, PORT + i), 0.25).close()
                    break
                except OSError:
                    time.sleep(0.15)
            else:
                raise RuntimeError("Worker failed to start")
            lab.nodes[k] = proc.pid
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(f"http://{HOST}:{PORT}", lab.nodes, flush=True)
        try:
            yield
        finally:
            lab.release()
            server.shutdown()
    finally:
        server.server_close()
        for p in ps:
            p.terminate()
            p.wait()
        docker("stop", "--time", "2", cid)


if __name__ == "__main__":
    if sys.argv[1:2] == ["worker"]:
        s = Server((HOST, int(sys.argv[3])), Cashier)
        s.node = sys.argv[2]
        s.serve_forever()
    else:
        with run():
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                pass
