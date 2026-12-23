"""Retailer page shapes observed on the Mac. All fixtures are offline."""
import unittest
from unittest.mock import MagicMock, patch

from gpuwatch import apple, policy, report, stores
from studio import PAGES, studio_row
from tests.test_stores import CARD, DETAIL
import watch


class RetailerEdges(unittest.TestCase):
    def test_zero_or_other_branch_is_not_local_inventory(self):
        for stock in ("0 IN STOCK at Santa Clara Store", "0 \n in stock at Santa Clara",
                      "Santa Clara Store: 0 in stock", "Santa Clara · 2 in stock at Dallas",
                      "Out of stock at Santa Clara", "In stock in Denver"):
            with self.subTest(stock=stock):
                item = watch.parse("Micro Center", "RTX 5090 32GB", "New Our Price $3999 " + stock,
                                   watch.SOURCES["Micro Center"])
                self.assertFalse(item["stores"])
                self.assertFalse(watch.match(item))
        self.assertTrue(watch.santa_clara_stock("10+ IN STOCK at Santa Clara Store"))

    def test_price_and_stock_must_be_unambiguous(self):
        for listing in ("Save $3,000.00", "$2,999.00 per month", "$2,999.00 OFF",
                        "Our price $3999 Our price $4900", "Our price $3999.999"):
            with self.subTest(listing=listing):
                item = watch.parse("Micro Center", "RTX 5090 32GB", listing + " 2 IN STOCK at Santa Clara",
                                   watch.SOURCES["Micro Center"])
                self.assertIsNone(item["usd"])
        self.assertIsNone(policy.model_for("RTX 5090 AORUS AI BOX 32GB External Graphics Card"))

    def test_direct_nvidia_memory_and_conflicting_controls(self):
        page = MagicMock()
        page.url = watch.SOURCES["NVIDIA"]
        page.locator.return_value.first.inner_text.return_value = "NVIDIA GeForce RTX 5090"
        page.locator.return_value.inner_text.return_value = (
            "$1,999.00\nMemory Size :\n32 GB GDDR7\nAdd to Cart\nOut of Stock")
        item, = watch.extract(page, "NVIDIA")
        row, = policy.classify([watch._observation(item)])
        self.assertEqual(row["gb"], 32)
        self.assertEqual(row["reason"], "Unavailable")

    def test_mac_sku_must_match_configuration_and_price(self):
        sku = "Z1U5000TM"
        title = f"Apple Mac Studio M5 Ultra {sku} 512GB Unified RAM | 8TB SSD"
        self.assertIsNone(studio_row(sku, title + "\n64-Core GPU\n$20,000\nIn Stock", PAGES[sku]))
        row = studio_row(sku, title + "\n80-Core GPU\nSavings $10,000\n$25,799.00\nComing Soon",
                         PAGES[sku])
        self.assertEqual(row["usd"], 25799)
        self.assertFalse(watch.match(row))

    def test_blocked_search_does_not_skip_direct_pages(self):
        page = MagicMock()
        page.goto.side_effect = [ValueError("HTTP 403"), MagicMock(ok=True)]
        page.url = PAGES["Z1U500071"]
        page.title.return_value = "Mac Studio"
        page.locator.return_value.inner_text.return_value = (
            "Mac Studio M5 Ultra Z1U500071 256GB 8TB 64-Core GPU\nSpecial Order\n$12,999.00")
        jobs = [("B&H", "5090", watch.SOURCES["B&H"]), ("B&H", "Z1U500071", page.url)]
        with patch.object(watch, "_jobs", return_value=jobs), patch.object(watch, "sync_playwright") as pw:
            browser = pw.return_value.__enter__.return_value.chromium.launch.return_value
            browser.new_page.return_value = page
            rows, issues = watch.browser_scan()
        self.assertEqual(len(issues), 1)
        self.assertEqual(rows[0]["price"], 12999)
        self.assertFalse(rows[0]["in_stock"])

    def test_expercom_duplicates_and_conflicts(self):
        link = "https://expercom.com/products/mac-studio-m5-ultra-30-core-cpu-64-core-gpu-256gb-memory-8tb-storage"
        item = dict(title="Mac Studio M5 Ultra 64-core GPU 256GB 8TB", seller="Expercom",
                    price=12999, url=link, condition="new", delivery="", in_stock=False)
        variant = dict(item, url=link + "?variant=50509226770466")
        row, = policy.classify([variant, item])
        self.assertEqual(row["url"], link)
        self.assertEqual(row["reason"], "Unavailable")
        conflict, = policy.classify([item, dict(variant, in_stock=True)])
        self.assertFalse(conflict["stock_known"])
        self.assertEqual(policy.changes([conflict], {link: 12999}), {link: 12999})

    def test_mac_shipping_requires_explicit_destination(self):
        product = {"name": "Mac Studio M5 Ultra 64-core GPU 256GB 8TB", "offers": {
            "@type": "Offer", "price": 12999, "priceCurrency": "USD",
            "availability": "https://schema.org/InStock"}}
        with patch.object(apple, "POSTAL_CODE", "00000"), patch.object(policy, "POSTAL_CODE", "00000"):
            for code, denied, expected in [("00000", False, True), ("11111", False, False),
                                           ("00000", True, False), (None, False, False)]:
                destination = {"addressCountry": "US", "addressRegion": "CA", "postalCode": code}
                product["offers"]["shippingDetails"] = {
                    "shippingDestination": destination, "doesNotShip": denied}
                row, = policy.classify([apple._offer(product, "Apple", apple.APPLE)])
                self.assertEqual(not row["reason"], expected)

    def test_partial_expercom_results_leave_missing_skus_unknown(self):
        page = MagicMock()
        page.url = watch.EXPER
        page.title.return_value = "Price list"
        page.locator.return_value.evaluate_all.return_value = [
            ("Mac Studio M5 Ultra 64-core GPU 256GB 8TB Z1U500071 $12,999 Out of stock", watch.EXPER)]
        with patch.object(watch, "_jobs", return_value=[("Expercom", "Expercom", page.url)]), \
                patch.object(watch, "sync_playwright") as pw:
            pw.return_value.__enter__.return_value.chromium.launch.return_value.new_page.return_value = page
            rows, issues = watch.browser_scan()
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(issues), 2)
        self.assertTrue(any("Z1U5000TM" in line and "unknown" in line for line in issues))

    def test_product_bandwidth_does_not_use_pcie_speed(self):
        item, card = next(stores._central_cards(CARD))
        detail = DETAIL + "<th>PCIe Bandwidth</th><td>128 GB/s</td>"
        detail += "<th>Maximum Memory Bandwidth</th><td>1.31 TB/s</td>"
        stores._verify_central(item, card, lambda _: detail, False)
        self.assertEqual(item["bandwidth_gb_s"], 1310)
        self.assertIn("1,310 GB/s", report._item(item, True))
