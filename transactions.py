import time
from concurrent.futures import ThreadPoolExecutor

import sale
import server

if __name__ == "__main__":
    evidence = []
    with server.run(), ThreadPoolExecutor(1) as exe:
        for cancel in (False, True):
            event = server.lab.start(2, "unique", False)["event"]
            with server.db("A") as a, server.db("B") as b, server.db("observer") as c:
                a.autocommit = False
                row = a.execute(
                    "insert into tickets (event,seat,buyer) values (%s,'B12','Maya') returning id",
                    (event,),
                ).fetchone()
                future = exe.submit(sale.unique, b, event, "B12", "Chris")
                for n in range(100):
                    w = c.execute(
                        "SELECT wait_event_type, wait_event FROM pg_stat_activity WHERE application_name='B' AND wait_event_type='Lock'"
                    ).fetchone()
                    if w:
                        break
                    time.sleep(0.025)
                assert w and not future.done()
                if cancel:
                    a.rollback()
                else:
                    a.commit()
                r = future.result(timeout=3)
                assert bool(r) == cancel
                owner = c.execute(
                    "SELECT buyer FROM tickets WHERE event=%s AND seat='B12'", (event,)
                ).fetchall()
                assert owner == [("Chris" if cancel else "Maya",)]
                other = sale.unique(b, event + 100, "B12", "Chris")
                assert other
                evidence.append(
                    {
                        "end_A": "rollback" if cancel else "commit",
                        "wait_B": w,
                        "ticket_B": r,
                        "owner": owner[0][0],
                        "another_event": bool(other),
                    }
                )
    print(evidence)
