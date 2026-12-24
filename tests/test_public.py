"""Privacy and accuracy checks on the generated public document."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from gpuwatch import __main__ as runner, policy, public
from tests.test_monitor import card


def snapshot(*cards):
    return public.render(dict(checked="2026-12-23T00:00:00+00:00",
                              listings=policy.classify(cards),
                              issues=["B&H: local /Users/private/config", "private log detail"]))


class PublicReport(TestCase):
    def test_next_scan_uses_pacific_wall_clock(self):
        # An unscheduled afternoon run still refreshes after the 8 p.m. check.
        self.assertIn('data-next="2026-12-22T20:00:00-08:00"', snapshot())
        # The midnight-to-4 a.m. window crosses the spring daylight saving change.
        html = public.render(dict(checked="2026-03-08T00:03:00-08:00", listings=[], issues=[]))
        self.assertIn('data-next="2026-03-08T04:00:00-07:00"', html)

    def test_no_personal_data(self):
        with patch.object(policy, "POSTAL_CODE", "01234"):
            html = snapshot(card(price=1999, delivery="Shipping to 01234",
                                 url="https://www.centralcomputer.com/p?zip=01234#private",
                                 value={"workstation": "private workstation name"}))
        self.assertIn("Fulfillment verified", html)
        self.assertIn("RTX 5090 · 32 GB", html)
        self.assertIn('class="badge hot">Hot', html)
        self.assertIn('class="pick good">Worth it', html)
        self.assertIn('href="https://www.centralcomputer.com/p"', html)
        self.assertIn("B&amp;H", html)
        for needle in ("01234", "private", "/Users/", "workstation name", "Shipping to"):
            self.assertNotIn(needle, html)

    def test_unsafe_links_and_text(self):
        bad = ["https://www.centralcomputer.com.invalid/p", "https://x@www.centralcomputer.com/p",
               "https://other.com/p", "http://www.centralcomputer.com/p"]
        for link in bad:
            self.assertEqual(public.product_link(card(url=link)), "")
        html = snapshot(card(title="RTX 5090 32GB <script>alert(1)</script>"))
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)

    def test_uncertain_offer_never_wins(self):
        html = snapshot(card(price=1000, stock_known=False),
                        card(price=3500, url="https://www.centralcomputer.com/b"))
        self.assertIn("Wait for a better price", html)
        self.assertIn("Above MSRP", html)
        self.assertIn("Stock unverified", html)
        self.assertNotIn('class="badge hot"', html)
        self.assertIn("No prices confirmed", snapshot())
        self.assertIn("No verified deals", snapshot(card(price=1999, in_stock=False)))

    def test_mac_and_pass(self):
        html = snapshot(card(title="RTX PRO 5000 Blackwell 48GB", price=7999.99),
                        card(title="Mac Studio M5 Ultra 512GB 80-core GPU 8TB",
                             price=17000, url="https://www.centralcomputer.com/mac"))
        self.assertIn('class="badge pass">Pass', html)
        self.assertIn("512 GB unified", html)
        self.assertIn("Within budget", html)
        self.assertIn("Wait for a better price", html)
        self.assertIn("Not worth it", html)
        self.assertNotIn('class="pick good"', html)
        self.assertIn("1,200 GB/s", html)

    def test_atomic_snapshot_and_render_failure(self):
        with TemporaryDirectory() as path, redirect_stdout(StringIO()), redirect_stderr(StringIO()), \
                patch.object(runner, "collect", side_effect=lambda: (policy.classify([card()]), [])):
            folder = Path(path)
            self.assertEqual(runner.check(folder, False), 0)
            page = folder / "latest.public.html"
            original = page.read_text()
            self.assertIn("Verified pickup", original)
            with patch.object(public, "render", side_effect=ValueError("test")):
                self.assertEqual(runner.check(folder, False), 4)
            self.assertEqual(page.read_text(), original)
