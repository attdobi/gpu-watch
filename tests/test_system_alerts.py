"""End-to-end checks for system pricing, public comparisons and alert isolation."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json

from gpuwatch import __main__ as runner, comparison, policy, public, value
from gpuwatch.studio_extra import PARTS
from tests.test_monitor import card

STAMP = "2026-12-24T14:05:00-08:00"
MAC = PARTS[0]  # 128 GB memory and 512 GB SSD
SPARK = "PNY NVIDIA DGX Spark GB10 128GB 4TB SSD"
EBAY = "https://buyaigear.com/go/l/0123456789abcdefabcd?c=api"


def apple(part=MAC, price=5099, **fields):
    return card(title=part.title, price=price, seller="Apple", stock_known=False,
                url=part.urls()["Apple"], **fields)


def qualifying(*items):
    rows = value.rank(policy.classify(items), {"gb_each": 24})
    return [r for r in rows if r["url"] in policy.changes(rows, {})]


class SystemAlerts(TestCase):
    def test_exact_apple_discount_in_both_directions(self):
        mac = card(title=MAC.title, price=4844.05)
        row, = qualifying(mac, apple())
        self.assertEqual((row["gb"], row["storage"], row["target_usd"]), (128, "512GB", 4844.05))
        self.assertEqual(public.tier(row), "System deal")
        self.assertFalse(qualifying(dict(mac, price=4844.06), apple()))
        self.assertFalse(qualifying(mac))
        self.assertFalse(qualifying(mac, apple(PARTS[1], 5399)))
        self.assertFalse(qualifying(mac, apple(), apple(price=5899)))
        self.assertFalse(qualifying(mac, apple(quote_source="Last seen", observed=STAMP)))
        self.assertFalse(qualifying(mac, dict(apple(), url="https://www.apple.com.invalid/config")))
        self.assertFalse(qualifying(dict(mac, delivery=""), apple()))
        self.assertFalse(qualifying(dict(mac, stock_known=False), apple()))

    def test_mac_legacy_and_whole_system_ceiling(self):
        old = "Mac Studio, M5 Ultra Chip, 36-core CPU, 80-core GPU, 512GB memory, 8TB storage"
        row, = qualifying(card(title=old, price=25000))
        self.assertEqual(public.tier(row), "Within budget")
        self.assertEqual(comparison.panel_id(comparison.configuration(row)), "mac-studio-m5-ultra-512-80")
        big = next(p for p in PARTS if p.chip == "M5 Ultra" and p.ssd == "16TB")
        self.assertFalse(qualifying(card(title=big.title, price=25001), apple(big, 29799)))
        retiree = card(title="Mac Studio M3 Ultra 80-core GPU 512GB 1TB SSD", price=9024.05)
        row, = qualifying(retiree)
        self.assertEqual(row["apple_usd"], 9499)
        self.assertFalse(qualifying(dict(retiree, price=9024.06)))

    def test_gb10_and_6000_thresholds(self):
        for title, amount in ((SPARK, 4699), ("ASUS Ascent GX10 GB10 128GB 2TB SSD", 4699),
                              ("RTX PRO 6000 Blackwell Max-Q 96GB", 10000),
                              ("RTX PRO 6000 Blackwell Workstation 96GB", 10000),
                              ("RTX 6000 Ada 48GB", 5000), ("NVIDIA RTX A6000 48GB", 5000)):
            with self.subTest(title=title):
                row, = qualifying(card(title=title, price=amount))
                self.assertFalse(qualifying(card(title=title, price=amount + .01)))
                self.assertFalse(qualifying(card(title=title, price=amount, special_order=True)))
                self.assertIn(comparison.configuration(row), public.MODELS)
                self.assertEqual(public.worth_it(row), amount != 4699)
                self.assertEqual(policy.changes([row], {row["url"]: amount}), {row["url"]: amount})
                self.assertFalse(row["fresh"])

    def test_accessories_servers_and_memory_conflicts(self):
        for name in ("RTX 6000 Ada 48GB server", "RTX A6000 48GB Xeon PC",
                     "RTX 6000 Ada 48GB 96GB", "RTX A6000 48GB cooler",
                     "RTX PRO 6000 Blackwell Workstation passive 96GB",
                     "RTX 6000 48GB", "RTX PRO 6000 Ada 48GB",
                     "MSI EdgeXpert 128GB 4TB SSD", SPARK + " 1TB", SPARK + " stand",
                     MAC.title + " 2TB", MAC.title + " 32-core GPU",
                     "Mac Studio M5 Max 40-core GPU 512GB SSD", MAC.title + " used"):
            self.assertIsNone(policy.model_for(name), name)

    def test_system_and_gpu_rankings_are_independent(self):
        rows = policy.classify([card(title=SPARK, price=3999),
                                card(price=1999, url="https://www.centralcomputer.com/gpu")])
        html = public.render(dict(checked=STAMP, listings=rows, issues=[]))
        self.assertIn("<h1>RTX 5090", html)
        self.assertIn('class="system-pick" href="#nvidia-dgx-spark-128-4tb"', html)
        self.assertIn("128 GB unified · 4 TB SSD", html)
        self.assertIn("DGX &amp; GB10", html)
        self.assertEqual(html.count('class="entry good"'), 2)
        self.assertIn('<b>1</b> GPU deal', html)

    def test_ebay_only_in_store_tiles_no_alerts_or_retention(self):
        entry = card(title=SPARK, seller="eBay", quote_source="BuyAIGear", observed=STAMP,
                     price=2200, url=EBAY)
        rows = policy.classify([entry, card(title=SPARK, price=6599)])
        self.assertFalse(comparison.product_link(dict(entry, url=EBAY + "&zip=12345")))
        self.assertFalse(comparison.product_link(dict(entry, url="https://example.com/bad")))
        with TemporaryDirectory() as d, redirect_stdout(StringIO()), patch.object(
                runner, "collect", return_value=(rows, [])), patch.object(
                runner, "notification_status", return_value=("notifier", "")), patch.object(runner, "notify") as notify:
            folder = Path(d)
            self.assertEqual(runner.check(folder, True), 0)
            notify.assert_not_called()
            for name in ("latest.json", "history.jsonl", "observed.json", "alerted.json"):
                self.assertNotIn(EBAY, (folder / name).read_text())
            for name in ("latest.public.html", "latest.html"):
                self.assertIn(EBAY, (folder / name).read_text())
            html = (folder / "latest.public.html").read_text()
            panel = html.split('id="nvidia-dgx-spark-128-4tb"', 1)[1].split("</details>")[0]
            self.assertIn("$6,599", panel.split("</summary>")[0])
            self.assertNotIn("$2,200", panel.split("</summary>")[0])
            self.assertIn("affiliate link", panel)
            self.assertIn("No verified deals", html)

    def test_alert_pipeline_then_suppression_and_price_cut(self):
        mac = card(title=MAC.title, price=4800)
        with TemporaryDirectory() as d, redirect_stdout(StringIO()), patch.object(
                runner, "collect", side_effect=lambda: (policy.classify([apple(), mac]), [])), patch.object(
                runner, "notification_status", return_value=("notifier", "")), patch.object(runner, "notify") as notify:
            folder = Path(d)
            for price in (4800, 4800, 4750):
                mac["price"] = price
                self.assertEqual(runner.check(folder, True), 0)
            self.assertEqual(notify.call_count, 2)
            self.assertEqual(json.loads((folder / "alerted.json").read_text()), {mac["url"]: 4750})
            self.assertIn("System deal", (folder / "latest.public.html").read_text())
