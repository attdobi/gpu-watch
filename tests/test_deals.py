"""Exercise the public recommendations using only offline retailer fixtures."""
from datetime import datetime, timedelta, timezone
from html import unescape
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from gpuwatch import policy, public
from tests.test_monitor import card


def page(*offers, references=()):
    return public.render(dict(checked="2026-12-24T12:00:00-08:00", issues=[],
                              listings=policy.classify(offers), references=policy.classify(references)))


def hero(html):
    header = html[html.index("<header"):html.index("</header>")]
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", header)).split()).lower()


def pro(edition, price, path):
    return card(title=f"RTX PRO 6000 Blackwell {edition} 96GB", price=price,
                url=f"https://www.centralcomputer.com/{path}")


class DailyDeals(TestCase):
    def test_boundary_and_priority(self):
        max_q = pro("Max-Q", 9000, "max-q")
        headline = hero(page(max_q, card(price=1999)))
        self.assertIn("deal of the day", headline)
        self.assertIn("worth it", headline)
        self.assertNotIn("not worth it", headline)
        self.assertIn("rtx 5090", headline)
        self.assertIn("max-q", hero(page(max_q, card(price=1999.01))))

    def test_memory_then_cheapest_verified_offer(self):
        small = card(title="RTX PRO 5000 Blackwell 48GB", price=3500)
        large = card(title="RTX PRO 5500 Blackwell 84GB", price=8750,
                     url="https://www.centralcomputer.com/large")
        self.assertIn("5500", hero(page(small, large)))
        headline = hero(page(small, large, pro("Workstation", 9200, "ws"),
                             pro("Max-Q", 9000, "a"), pro("Max-Q", 8900, "b"),
                             dict(pro("Max-Q", 8000, "unknown"), stock_known=False)))
        self.assertIn("max-q", headline)
        self.assertIn("$8,900", headline)

    def test_closest_verified_miss_uses_percent_over_target(self):
        # $300 over $5,000 is closer than $200 over $1,999.
        result = hero(page(card(price=2199), card(title="RTX PRO 5000 Blackwell 48GB",
                           price=5300, url="https://www.centralcomputer.com/48gb")))
        self.assertIn("not worth it", result)
        self.assertIn("5000", result)
        self.assertIn("$300", result)

    def test_unavailable_or_uncertain_offers_cannot_win(self):
        for change in (dict(in_stock=False), dict(stock_known=False), dict(delivery=""),
                       dict(sold_out=True), dict(special_order=True), dict(coming_soon=True),
                       dict(condition="used"), dict(title="AMD Radeon AI PRO R9700 32GB")):
            with self.subTest(change=change):
                self.assertIn("no verified deals", hero(page(card(price=1200, **change))))

    def test_reference_is_never_a_deal(self):
        old = card(price=1499, quote_source="Last seen", observed="2026-12-23")
        html = page(pro("Workstation", 9700, "ws"), references=[old])
        self.assertIn("$1,499", html)
        self.assertNotIn("$1,499", hero(html))
        self.assertIn("workstation", hero(html))

    def test_mac_budget_does_not_turn_a_gpu_miss_into_a_deal(self):
        mac = card(title="Mac Studio M5 Ultra 256GB 64-core GPU 8TB", price=12999,
                   url="https://www.centralcomputer.com/mac")
        for known in (True, False):
            with self.subTest(stock_known=known):
                result = hero(page(dict(mac, stock_known=known), card(price=2200)))
                self.assertIn("not worth it", result)
                self.assertIn("rtx 5090", result)

    def test_public_page_exposes_exact_configurations_without_a_picker(self):
        html = page(pro("Workstation", 9999, "ws"), pro("Max-Q", 9100, "max-q"))
        self.assertFalse("<select" in html, "Best prices should be visible without choosing a model")
        for suffix in ("rtx-pro-6000-96-workstation", "rtx-pro-6000-96-max-q",
                       "mac-studio-m5-ultra-256-64", "mac-studio-m5-ultra-256-80"):
            self.assertEqual(html.count(f'id="{suffix}"'), 1)

    def test_verified_price_wins_in_store_grid_too(self):
        html = page(pro("Max-Q", 9300, "retail"),
                    dict(pro("Max-Q", 8800, "unknown"), stock_known=False))
        section = html.split('id="rtx-pro-6000-96-max-q"', 1)[1].split("</details>", 1)[0]
        summary, details = section.split("</summary>")
        self.assertIn("$9,300", summary)
        self.assertNotIn("$8,800", summary)
        first_tile = details.split('class="stores"', 1)[1].split("</a>", 1)[0]
        self.assertIn('href="https://www.centralcomputer.com/retail"', first_tile)
        self.assertIn("$8,800", details.split("<ul>")[1])

    def test_historical_stock_is_never_presented_as_current(self):
        old = card(price=1499, sold_out=True, quote_source="Last seen", observed="2026-12-23")
        html = page(references=[old])
        summary = html.split('id="rtx-5090-32"', 1)[1].split("</summary>", 1)[0]
        self.assertIn("Price only", summary)
        self.assertIn("Dec 23", summary)
        self.assertNotIn("Unavailable", summary)
        self.assertNotIn("Worth it", summary)

    def test_verified_mac_is_not_a_gpu_deal(self):
        html = page(card(title="Mac Studio M7 Ultra 768GB 128-core GPU 8TB", price=20000))
        self.assertIn("no verified deals", hero(html))
        self.assertIn('id="mac-studio-m7-ultra-768-128"', html)
        self.assertIn("Within budget", html)
        self.assertNotIn('class="pick good"', html)

    @skipUnless(sys.platform == "darwin", "Uses the Mac monitor's installed Chromium")
    def test_phone_desktop_filters_and_age(self):
        from playwright.sync_api import sync_playwright

        with TemporaryDirectory() as directory, sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            tab = browser.new_page()
            tab.set_default_timeout(4000)
            report = Path(directory) / "test.html"
            now = datetime.now(timezone.utc)
            rows = policy.classify([pro("Max-Q", 9250, "retail"),
                                    dict(pro("Max-Q", 8500, "unknown"), stock_known=False)])
            report.write_text(public.render(dict(checked=now.isoformat(), listings=rows, issues=[])))
            anchor = "#rtx-pro-6000-96-max-q"
            tab.goto(report.as_uri() + anchor)
            self.assertTrue(tab.locator(anchor + " .stores").is_visible())
            for width in (320, 390, 768, 1280):
                tab.set_viewport_size(dict(width=width, height=844))
                self.assertTrue(tab.evaluate("document.documentElement.scrollWidth <= innerWidth"), width)
            tab.get_by_role("switch").check()
            self.assertEqual(tab.locator("li:visible").count(), 1)
            self.assertFalse(tab.locator(anchor + " .stores").is_visible())
            tab.get_by_role("button", name="AMD", exact=True).click()
            self.assertTrue(tab.locator("#empty").is_visible())
            tab.get_by_role("link", name="Compare stores ↓").click()
            self.assertTrue(tab.locator(anchor + " .stores").is_visible())
            old = (now - timedelta(hours=6)).isoformat()
            overdue = Path(directory) / "overdue.html"
            overdue.write_text(public.render(dict(checked=old, listings=rows, issues=[])))
            tab.goto(overdue.as_uri())
            self.assertEqual(tab.locator("h1").inner_text(), "Past price snapshot")
            self.assertFalse(tab.locator(".pick").is_visible())
            browser.close()
