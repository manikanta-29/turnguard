"""Verify the generated report in real Chromium at two viewport sizes."""
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def verify(browser, width, height):
    page = browser.new_page(viewport={"width":width, "height":height}, has_touch=width < 500)
    page.goto(Path("report.html").resolve().as_uri())
    count = page.locator("details:visible").count()
    assert count > 0
    search = page.get_by_role("searchbox")
    search.fill("late after transfer")
    page.get_by_role("combobox").select_option(label="Fixed")
    row = page.locator("details:visible").first
    row.locator("summary").click()
    expect(row.locator("section").first).to_contain_text("unexpected database write")
    expect(row.locator("section").last).to_contain_text("All expectations met")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    search.fill("unknown scenario id")
    expect(page.locator("#count")).to_have_text("0 calls shown")
    search.fill("")
    page.get_by_role("combobox").select_option(label="All")
    expect(page.locator("details:visible")).to_have_count(count)
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
        for size in [(1440, 900), (390, 844)]:
            verify(browser, *size)
            print("Passed", size)
        browser.close()
