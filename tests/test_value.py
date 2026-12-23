"""Offline reference-price, upgrade and delivery regression tests."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from gpuwatch import __main__ as runner, policy, report, value
from tests.test_monitor import card

PAIR = {"card": "Example <GPU>", "gb_each": 24}
PRO = {48: "5000", 72: "5000", 84: "5500", 96: "6000"}


def offer(gb, price, **kwargs):
    name = "RTX 5090" if gb == 32 else f"RTX PRO {PRO[gb]} Blackwell Workstation"
    return card(title=f"{name} {gb} GB", url=f"https://example.com/{gb}/{price}", price=price, **kwargs)


def ranked(*products):
    return value.rank(policy.classify(products), PAIR)


class ValueTests(unittest.TestCase):
    def test_priority_and_price_boundaries(self):
        rows = ranked(offer(48, 7999.99), offer(72, 7500), offer(84, 8100),
                      offer(96, 10000), offer(32, 1999.01), offer(32, 1999), offer(32, 1800))
        self.assertEqual([row["value"]["tier"] for row in rows],
                         ["Hot", "Hot", "96 GB target", "Consider", "Consider", "Above MSRP", "Pass"])
        self.assertEqual([r["price"] for r in rows], [1800, 1999, 10000, 8100, 7500, 1999.01, 7999.99])
        self.assertEqual(rows[-1]["value"]["usd_per_gb"], 166.67)
        for gb, limit in [(48, 5000), (72, 7500), (84, 8750)]:
            good, poor = ranked(offer(gb, limit), offer(gb, limit + .01))
            self.assertEqual(good["value"]["tier"], "Consider")
            self.assertEqual(poor["value"]["tier"], "Pass")
        self.assertEqual(ranked(offer(96, 10000.01))[0]["reason"], "Above limit")

    def test_unverified_and_irrelevant_cannot_be_hot(self):
        for kwargs in (dict(in_stock=False), dict(stock_known=False), dict(delivery=""),
                       dict(in_stock="false"), dict(stock_known="false"), dict(in_stock=None),
                       dict(condition="used"), dict(seller="Unverified")):
            row, = ranked(offer(32, 1999, **kwargs))
            self.assertNotIn("value", row)
            self.assertEqual(policy.changes([row], {}), {})
        for extra in ("box only", "riser", "cable", "gaming desktop", "RTX PRO 6000 Blackwell"):
            self.assertFalse(ranked(card(title=f"RTX 5090 32GB {extra}", price=1999)))
        self.assertFalse(ranked(card(price=True)))
        unknown, = ranked(offer(32, 1999, in_stock=None))
        history = {unknown["url"]: 1999}
        self.assertEqual(policy.changes([unknown], history), history)

    def test_pair_and_third_card(self):
        for gb, one, both in ((32, 56, 80), (48, 72, 96), (72, 96, 120), (96, 120, 144)):
            v = ranked(offer(gb, 1999))[0]["value"]
            self.assertEqual((v["with_one_gb"], v["with_both_gb"]), (one, both))
            self.assertEqual(v["replace_both_delta_gb"], gb - 48)

    def test_reference_is_separate_from_store_and_mac_memory(self):
        mac = card(title="Mac Studio M5 Ultra 512GB 80-core GPU 8TB", price=22000)
        gpu, mac = ranked(offer(48, 4000, bandwidth_gb_s=1310), mac)
        self.assertEqual(gpu["reference_gb_s"], 1344)
        self.assertIn("Seller lists 1,310 GB/s", report._item(gpu, True))
        self.assertNotIn("value", mac)
        self.assertEqual(mac["reference_gb_s"], 1200)
        unconfigured = value.rank(policy.classify([offer(48, 7999.99)]), None)
        self.assertNotIn("value", unconfigured[0])
        self.assertTrue(policy.changes(unconfigured, {}))

    def test_pass_is_quiet_then_alert_once_at_target(self):
        item = offer(48, 7999.99)
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), \
                patch.object(runner, "WORKSTATION", PAIR), \
                patch.object(runner, "collect", side_effect=lambda: (policy.classify([item]), [])), \
                patch.object(runner, "notification_status", return_value=("notify", "")), \
                patch.object(runner, "notify") as notify:
            folder = Path(folder)
            self.assertEqual(runner.check(folder, True), 0)
            notify.assert_not_called()
            html = (folder / "latest.html").read_text()
            self.assertIn("Wait for a better price", html)
            self.assertIn("Example &lt;GPU&gt;", html)
            self.assertIn("same total VRAM", html)
            self.assertNotIn("Qualifies", html)
            self.assertEqual(json.loads((folder / "alerted.json").read_text()), {})
            item["price"] = 5000
            runner.check(folder, True)
            runner.check(folder, True)
            notify.assert_called_once()
            self.assertEqual(notify.call_args.args[1][0]["value"]["tier"], "Consider")

    def test_hot_is_first_in_banner_and_report(self):
        rows = ranked(offer(72, 6000), offer(32, 1999), offer(96, 9500))
        with patch.object(runner.subprocess, "run") as run:
            runner.notify("notify", rows, Path("/tmp/test.html"))
            self.assertIn("Hot · RTX 5090", run.call_args.args[0][2])
        html = report.render(dict(offers=rows, workstation=PAIR, issues=[], timestamp=""))
        self.assertLess(html.index(">Hot<"), html.index(">96 GB target<"))
        self.assertLess(html.index(">96 GB target<"), html.index(">Consider<"))
