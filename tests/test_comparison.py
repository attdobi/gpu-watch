"""Offline regression tests for price sources, model variants and alert isolation."""
from datetime import datetime
import re
from unittest import TestCase

from gpuwatch import amazon, bestbuy, comparison, policy, public, tracker, value
from tests.test_monitor import card

CHECKED = "2026-12-22T17:45:00-08:00"


class Comparisons(TestCase):
    def test_mac_titles_and_store_urls(self):
        title = "Apple Mac Studio M5 Ultra 256GB 64-core GPU 8TB SSD"
        self.assertTrue(amazon._standalone(title))
        for extra in (" 80-core GPU", " 4TB", " dock", " upgrade", " 512GB"):
            self.assertFalse(amazon._standalone(title + extra))
        row = card(seller="Micro Center", url="https://www.microcenter.com/product/1?storeid=1&zip=01234")
        self.assertEqual(comparison.product_link(row), "https://www.microcenter.com/product/1?storeid=195")

    def test_radeon_is_comparison_only(self):
        for name, size, bandwidth in value.RADEON_SPECS:
            title = f"AMD {name} {size}GB GDDR6 Graphics Card"
            self.assertTrue(amazon._standalone(title))
            rows = policy.classify([card(title=title, price=1999)])
            item, = value.rank(rows, {"gb_each": 24})
            self.assertEqual(item["model"], name)
            self.assertEqual(item["reference_gb_s"], bandwidth)
            self.assertEqual(item["reason"], "Comparison only")
            self.assertFalse(public.tier(item))
            self.assertIsNone(public.target(name, size))
            self.assertNotIn("value", item)
            self.assertEqual(policy.changes(rows, {}), {})
            self.assertIn("GDDR6", public.group(comparison.configuration(item), rows))

    def test_radeon_mismatch_and_accessories(self):
        for title in ("AMD Radeon AI PRO R9700 48GB", "AMD Radeon PRO W7900 32GB",
                      "AMD Radeon PRO W7800 32GB 48GB", "Stand for AMD Radeon PRO W7900 48GB",
                      "AMD Radeon PRO W7900 48GB W7800", "AMD Radeon PRO W7900 48GB Xeon workstation",
                      "AMD Radeon AI PRO R9700 32GB graphics card with 2TB SSD",
                      "AMD Radeon AI PRO R9700 32GB RTX 5090", "Radeon PRO W7800 fan replacement 32GB"):
            self.assertIsNone(policy.model_for(title), title)

    def test_fallback_never_replaces_price_or_resets_alerts(self):
        current = card(title="NVIDIA RTX 5090 Founders Edition 32GB", price=4250,
                       url=bestbuy.URLS["RTX 5090"], seller="Best Buy")
        saved = comparison.references([current], {}, CHECKED)
        self.assertNotIn(current["url"], {r["url"] for r in saved})
        self.assertTrue(saved)
        for row in saved:
            self.assertFalse(row["stock_known"] or row["in_stock"] or public.tier(row))
        state = {r["url"]: 1000 for r in saved}
        self.assertEqual(policy.changes(saved, state), state)
        expired = comparison.references([], dict(references=saved), "2026-12-29T00:00:00-08:00")
        self.assertEqual(expired, [])

    def test_stale_direct_price_does_not_leak_or_refresh(self):
        old = card(price=1001, delivery="Shipping to 01234", url="https://www.centralcomputer.com/g?zip=01234")
        saved = comparison.references([], dict(checked=CHECKED, listings=[old]), CHECKED)
        row, = [r for r in saved if r["price"] == 1001]
        self.assertFalse(row["delivery"])
        later = comparison.references([], dict(checked=CHECKED, references=[row]), "2026-12-28T00:00:00-08:00")
        self.assertEqual(next(r["observed"] for r in later if r["price"] == 1001), CHECKED)
        html = comparison.store_prices([], later)
        self.assertNotIn("01234", html)
        self.assertNotIn("Verified pickup", html)

    def test_variants_and_seller_separation(self):
        refs = comparison.references([], {}, CHECKED)
        html = public.render(dict(checked=CHECKED, listings=[], references=refs, issues=[]))
        panels = dict(re.findall(r'<details [^>]*id="([^"]+)"[^>]*>(.*?)</details>', html, re.S))
        for key, amount in (("256-64", "12,999"), ("256-80", "14,299"), ("512-80", "25,799")):
            panel = panels["mac-studio-m5-ultra-" + key]
            self.assertIn(amount, panel)
            self.assertNotIn("NVIDIA Marketplace", panel)
            self.assertNotIn("PNY via", panel)
        ws = panels["rtx-pro-6000-96-workstation"]
        self.assertIn("PNY via NVIDIA", ws)
        self.assertIn("$14,079.99", ws)
        self.assertNotIn("$14,079.99", panels["rtx-pro-6000-96-max-q"])
        self.assertIn("Sold out", panels["rtx-5090-32"])


class Tracker(TestCase):
    now = datetime.fromisoformat("2026-12-22T20:00:00-05:00")
    markup = """<tr><td>$<!-- -->7,249.99</td><td>$226.56</td><td>In Stock</td><td>New</td>
    <td>amazon.com</td><td><a href="https://www.amazon.com/dp/B0GMRSMNGB?tag=test">
    GeForce RTX 5090 OC Graphics Card 32GB</a><span> · Dec 22, 7:41 PM ET</span></td></tr>"""

    def parse(self, text):
        return list(tracker._parse(text, "rtx-5090", self.now))

    def test_recent_third_party_price(self):
        row, = policy.classify(self.parse(self.markup))
        self.assertEqual(row["price"], 7249.99)
        self.assertEqual(row["url"], "https://www.amazon.com/dp/B0GMRSMNGB")
        self.assertEqual(row["reason"], "Price reference")
        self.assertFalse(row["stock_known"] or row["in_stock"])
        state = {row["url"]: 2000}
        self.assertEqual(policy.changes([row], state), state)
        self.assertFalse(any(r["url"] == row["url"] for r in comparison.references(
            [row], {}, "2026-12-23T16:42:00-08:00")))

    def test_bad_and_stale_quotes(self):
        for before, after in (("Dec 22", "Dec 20"), ("Dec 22", "Dec 23"), ("New", "Used"),
                              ("32GB", "16GB"), ("GeForce", "Laptop GeForce"),
                              ("www.amazon.com", "www.amazon.com.example.org"),
                              ("7,249.99", "7,249.99/mo"), ("In Stock", "Check Amazon")):
            self.assertFalse(self.parse(self.markup.replace(before, after)))
        out, = self.parse(self.markup.replace("In Stock", "Out of Stock · Alert"))
        self.assertTrue(out["sold_out"])

    def test_year_rollover_and_tracking_redirect(self):
        now = datetime.fromisoformat("2027-01-01T01:00:00-05:00")
        self.assertTrue(tracker._observed("Dec 31, 11:59 PM ET", now).startswith("2026-12-31"))
        link = "https://click.linksynergy.com/deeplink?murl=https%3A%2F%2Fwww.newegg.com%2Fp%2FN82"
        self.assertEqual(tracker._link("newegg.com", link), "https://www.newegg.com/p/N82")
        self.assertIsNone(tracker._link("newegg.com", link.replace("newegg", "example")))
