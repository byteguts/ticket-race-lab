"""End-to-end check of the sale, a page reload and a fresh event."""

import os

from playwright.sync_api import expect, sync_playwright

import server


def exercise(page, mode, expected):
    page.select_option("#count", "2")
    page.select_option("#mode", mode)
    page.check("#pause")
    before = server.lab.event
    page.click("#start")
    page.wait_for_function("old => state.event > old && state.paused", arg=before)
    page.click("#seat0")
    page.click("#seat1")
    page.click("#go")
    page.wait_for_function("state.waiting.length===2")
    page.click("#go")
    page.wait_for_function(
        "n => !state.paused && state.tickets.length === n && !pending.some(Boolean)",
        arg=expected,
    )
    tickets = server.lab.state()["tickets"]
    assert len(tickets) == expected
    page.reload()
    expect(page.locator("#title")).to_have_text("Seat sold")
    expect(page.locator("#status")).to_have_text("Tickets saved: " + str(expected))
    expect(page.locator("#cards button")).to_have_count(0)
    for ticket, buyer, seat in tickets:
        assert seat == "B12"
        idx = {"Maya": 0, "Chris": 1}[buyer]
        expect(page.locator("#cards .card").nth(idx)).to_contain_text(
            f"Ticket #{ticket:04}"
        )
    if expected == 1:
        other = 1 if tickets[0][1] == "Maya" else 0
        expect(page.locator("#cards .card").nth(other)).to_contain_text("Seat taken")
    page.click("#m")
    for ticket, buyer, _ in tickets:
        expect(page.locator("#monitor .table").first).to_contain_text(buyer)
    page.click("#s")
    page.uncheck("#pause")
    page.click("#go")
    expect(page.locator("#seat0")).to_be_enabled()
    assert server.lab.state()["tickets"] == []
    print("PASS", mode, expected, "ticket(s), reload, reset")


def main():
    with server.run(), sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=os.getenv("LAB_BROWSER") or None, headless=True
        )
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 900})
            page.goto(f"http://127.0.0.1:{server.PORT}/")
            page.wait_for_selector("#seat0")
            for mode, count in [("local", 2), ("unique", 1)]:
                exercise(page, mode, count)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
