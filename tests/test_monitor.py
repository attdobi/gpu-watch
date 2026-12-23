from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from gpuwatch import __main__ as runner, policy
from schedule import configuration


def card(**changes):
    row = dict(title="RTX 5090 32GB Graphics Card", seller="Central Computers",
               price=4000, condition="new", in_stock=True, delivery="Pickup in San Mateo",
               url="https://www.centralcomputer.com/example")
    return dict(row, **changes)


class MonitorTests(unittest.TestCase):
    def test_configuration(self):
        daily = configuration("daily")
        self.assertEqual(daily["StartCalendarInterval"], {"Hour": 8, "Minute": 0})
        self.assertNotIn("StartInterval", daily)
        self.assertTrue(daily["ProgramArguments"][1].endswith("/watch.py"))

    def test_exact_hardware(self):
        for name in ("RTX PRO 5000 Blackwell 48GB", "RTX PRO 5000 Blackwell 72GB",
                     "RTX PRO 5500 Blackwell 84GB", "RTX PRO 6000 Blackwell Max-Q 96GB",
                     "Mac Studio M5 Ultra 256GB 64-core GPU 8TB", "Mac Studio M5 Ultra 512GB 80-core GPU 8TB"):
            self.assertTrue(policy.model_for(name), name)
        for name in ("RTX PRO 6000 Blackwell 96GB server edition", "RTX PRO 5500 48GB",
                     "RTX 5090 32GB laptop", "RTX 5090 32GB bundle", "RTX 5090 24GB",
                     "Mac Studio M5 Ultra 512GB 64-core GPU 8TB", "Mac Studio M5 Ultra 256GB 64-core GPU 4TB"):
            self.assertIsNone(policy.model_for(name), name)

    def test_limits_and_delivery(self):
        self.assertFalse(policy.classify([card()])[0]["reason"])
        for change in [dict(price=4000.01), dict(stock_known=False), dict(in_stock=False),
                       dict(condition="used"), dict(delivery="Pickup in Dallas"),
                       dict(delivery="Continental US"), dict(seller="Micro Center")]:
            self.assertTrue(policy.classify([card(**change)])[0]["reason"])
        with patch.object(policy, "POSTAL_CODE", "00000"):
            self.assertFalse(policy.classify([card(delivery="Shipping to 00000")])[0]["reason"])

    def test_alert_history(self):
        rows = policy.classify([card()])
        state = policy.changes(rows, {})
        self.assertTrue(rows[0]["fresh"])
        for missing in ([], policy.classify([card(stock_known=False)])):
            self.assertEqual(policy.changes(missing, state), state)
        policy.changes(rows, state)
        self.assertFalse(rows[0]["fresh"])
        self.assertEqual(policy.changes(policy.classify([card(in_stock=False)]), state), {})
        rows[0]["price"] -= 5
        policy.changes(rows, state)
        self.assertTrue(rows[0]["fresh"])

    def test_banner_disabled_and_recovery(self):
        with tempfile.TemporaryDirectory() as d, redirect_stdout(StringIO()), patch.object(
            runner, "collect", side_effect=lambda: (policy.classify([card()]), [])
        ), patch.object(runner, "notify") as notify, patch.object(runner, "notification_status") as status:
            folder = Path(d)
            status.return_value = (None, "disabled")
            self.assertEqual(runner.check(folder, True), 0)
            notify.assert_not_called()
            self.assertFalse((folder / "alerted.json").exists())
            status.return_value = ("notifier", "")
            self.assertEqual(runner.check(folder, True), 0)
            self.assertEqual(runner.check(folder, True), 0)
            notify.assert_called_once()
            history = [json.loads(x) for x in (folder / "history.jsonl").read_text().splitlines()]
            self.assertEqual([x["listings"][0]["fresh"] for x in history], [True, False, False])
            self.assertEqual(json.loads((folder / "latest.json").read_text()), history[-1])
            self.assertIn("1 qualifying offer", (folder / "latest.html").read_text())
