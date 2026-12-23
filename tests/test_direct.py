import json
import unittest
from unittest.mock import Mock

from gpuwatch import direct, policy


class DirectPrices(unittest.TestCase):
    def test_exact_marketplace_price_is_observation_only(self):
        html = """<h1>NVIDIA GeForce RTX 5090</h1><div>$1,999.00</div>
        GPU Memory Size: 32 GB GDDR7 MPN: NVGFT590 Add to Cart $1,999.00
        <script>price="$500.00"</script> Similar Products $3,500.00"""
        url = direct.DIRECT_LINKS["RTX 5090", 32]["NVIDIA"]
        row, = policy.classify([direct._marketplace(html, url)])
        self.assertEqual(row["price"], 1999)
        self.assertEqual(row["reason"], "Stock unverified")
        for bad in ("MSRP", "per month", "refurbished", "CAD", "$2,500.00", "from"):
            with self.assertRaises(ValueError):
                direct._marketplace(html.replace("$1,999.00", bad + " $1,999.00"), url)
        for wrong in (html.replace("NVGFT590", "OTHER"), html.replace("32 GB", "24 GB")):
            with self.assertRaises(ValueError):
                direct._marketplace(wrong, url)

    def test_marketplace_variants_and_references(self):
        self.assertEqual(len(direct.REFERENCE_ROWS), 7)
        for row in direct.REFERENCE_ROWS:
            self.assertNotIn("in_stock", row)
            self.assertEqual(row["seller"], "NVIDIA")
            mpn, title = direct._MARKET[row["url"]]
            gb = policy.memory(title)
            html = f"{title} MPN: {mpn} GPU Memory Size: {gb} GB ${row['price']:,.2f}"
            parsed = direct._marketplace(html, row["url"])
            self.assertEqual(policy.classify([parsed])[0]["gb"], gb)
            self.assertEqual(parsed["price"], row["price"])

    def test_pny_excludes_partners_and_wrong_currency(self):
        key = ("RTX PRO 5000", 72)
        url = direct.DIRECT_LINKS[key]["PNY"]
        offer = {"@type": "Offer", "price": "8200", "priceCurrency": "USD",
                 "seller": {"name": "PNY"}, "url": url, "itemCondition": "https://schema.org/NewCondition"}

        def parse(**changes):
            data = {"@type": "Product", "name": "RTX PRO 5000 72GB Blackwell", "offers": dict(offer, **changes)}
            return direct._pny(f'<script type="application/ld+json">{json.dumps(data)}</script>', url, key)
        self.assertEqual(parse()["price"], 8200)
        for change in (dict(seller={"name": "Dealer"}), dict(priceCurrency="CAD"),
                       dict(url=url+"-other"), dict(itemCondition="UsedCondition")):
            with self.assertRaises(ValueError):
                parse(**change)

    def test_no_historical_price_in_live_scan_or_repeated_failures(self):
        fetch = Mock(side_effect=TimeoutError("unavailable"))
        rows, notes = direct.scan(fetch)
        self.assertEqual(rows, [])
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(len(notes), 2)
