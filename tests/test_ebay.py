"""Offline checks for the observation-only eBay tiles."""
from datetime import datetime, timedelta, timezone
import json
from unittest import TestCase
from urllib.parse import urlsplit

from gpuwatch import ebay, policy

NOW = datetime(2026, 12, 24, 15, tzinfo=timezone.utc)
SLUG = "rtx-pro-6000-blackwell"
MAX_Q = "PNY NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition 96GB GDDR7"
FULL = "NVIDIA RTX PRO 6000 Blackwell Workstation 96GB GDDR7 600W"


def listing(title=MAX_Q, token="a" * 20, **fields):
    return dict({"id": token, "title": title, "item_usd": 9250, "delivered_usd": 9275,
                 "storage_gb": None, "shipping_usd": 25, "ends_at": None,
                 "click_url": f"https://buyaigear.com/go/l/{token}?c=api",
                 "seller": {"name": "test", "feedback": 101, "positive_pct": 99.5},
                 "condition": "New", "condition_class": "new", "buying_options": ["FIXED_PRICE"]},
                **fields)


def feed(*items, slug=SLUG, date=NOW):
    return {"product": {"slug": slug}, "as_of": date.isoformat(), "items": list(items)}


class EbaySamples(TestCase):
    def test_keeps_one_per_edition_without_activating_alerts(self):
        data = feed(listing(), listing(token="b" * 20), listing(FULL, token="c" * 20))
        rows = ebay._parse(data, SLUG, NOW)
        self.assertEqual([r["title"] for r in rows], [MAX_Q, FULL])
        self.assertEqual(rows[0]["url"], listing()["click_url"])
        self.assertEqual(rows[0]["price"], 9250)
        self.assertEqual(rows[0]["quote_source"], "BuyAIGear")
        classified = policy.classify(rows)
        self.assertEqual(len(classified), 2)
        self.assertTrue(all(not r["stock_known"] and r["reason"] == "Price reference" for r in classified))
        history = {rows[0]["url"]: 10000}
        self.assertEqual(policy.changes(classified, history), history)
        self.assertFalse(any(r["fresh"] for r in classified))

    def test_ineligible_listing_rejected_even_if_api_filter_says_new(self):
        for item in [listing(condition="Used"), listing(condition_class="refurbished"),
                     listing(buying_options=["FIXED_PRICE", "AUCTION"]), listing(buying_options=None),
                     listing(seller={"name": "s", "feedback": 99, "positive_pct": 100}),
                     listing(seller={"name": "s", "feedback": 900, "positive_pct": 98.7}),
                     listing(ends_at=NOW.isoformat()), listing(item_usd=float("nan")),
                     listing(item_usd=True), listing(item_usd=-100), None, {}]:
            with self.subTest(item=item):
                self.assertFalse(ebay._parse(feed(item), SLUG, NOW))

    def test_rejects_mismatched_ids_and_untrusted_redirects(self):
        correct = listing()["click_url"]
        for url in (correct.replace(".com/", ".com.example/"), correct + "&other=1",
                    correct + "#private", correct.replace("https", "http"), None):
            self.assertFalse(ebay.valid_link(url))
            self.assertFalse(ebay._parse(feed(listing(click_url=url)), SLUG, NOW))
        self.assertFalse(ebay._parse(feed(listing(token="c" * 20, click_url=correct)), SLUG, NOW))

    def test_rejects_contradictory_hardware_and_accessories(self):
        for title in [MAX_Q + " 600W", FULL + " VCNRTXPRO6000BQ-PB", MAX_Q + " server", MAX_Q + " 48GB",
                      MAX_Q + " broken", "Box only " + MAX_Q, "2x " + MAX_Q, "For " + MAX_Q,
                      MAX_Q + " no warranty", "NVIDIA RTX A6000 48GB", "NVIDIA RTX PRO 6000 96GB Blackwell"]:
            with self.subTest(title=title):
                self.assertFalse(ebay._parse(feed(listing(title)), SLUG, NOW))

    def test_exact_system_title_and_ssd_required(self):
        for slug, title in [("dgx-spark", "NVIDIA DGX Spark GB10 128GB 4TB SSD"),
                            ("asus-ascent-gx10", "ASUS Ascent GX10 GB10 128GB 4TB"),
                            ("mac-studio-m5-ultra-512gb", "Apple Mac Studio M5 Ultra 80-core GPU 512GB 4TB SSD"),
                            ("mac-studio-m4-max-128gb", "Apple Mac Studio M4 Max 40-core GPU 128GB 4TB SSD")]:
            with self.subTest(slug=slug):
                data = feed(listing(title, storage_gb=4000), slug=slug)
                self.assertEqual(len(ebay._parse(data, slug, NOW)), 1)
                for other, disk in [(title, 2000), (title, None), (title + " 256GB", 4000),
                                    (title + " 2TB", 4000), ("Case for " + title, 4000)]:
                    self.assertFalse(ebay._parse(feed(listing(other, storage_gb=disk), slug=slug), slug, NOW))

    def test_feed_must_be_recent_and_for_the_requested_product(self):
        for data in [feed(slug="rtx-5090"), feed(date=NOW.replace(tzinfo=None)),
                     feed(date=NOW + timedelta(hours=1)), feed(date=NOW - timedelta(hours=5))]:
            with self.assertRaises(ValueError):
                ebay._parse(data, SLUG, NOW)

    def test_scan_uses_only_listing_endpoints_and_limits_each_page(self):
        calls = []

        def fetch(url):
            calls.append(url)
            slug = urlsplit(url).path.split("/")[-2]
            items = []
            if slug == SLUG:
                items.append(listing(FULL, "b" * 20) if "q=600W" in url else listing())
            return json.dumps(feed(*items, slug=slug, date=datetime.now(timezone.utc)))

        rows, notes = ebay.scan(fetch)
        self.assertFalse(notes)
        self.assertEqual([r["title"] for r in rows], [MAX_Q, FULL])
        self.assertLessEqual(len(calls), len(ebay.PRODUCTS) + 1)
        self.assertTrue(all(url.startswith(ebay.API) and "/listings?" in url and "limit=5" in url for url in calls))

    def test_network_failure_stops_requests(self):
        calls = []

        def fetch(url):
            calls.append(url)
            raise OSError("unavailable")

        rows, notes = ebay.scan(fetch)
        self.assertFalse(rows)
        self.assertEqual(len(notes), 1)
        self.assertEqual(len(calls), 1)
