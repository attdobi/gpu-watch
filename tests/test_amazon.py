import unittest

from gpuwatch import amazon


def card(title="GeForce RTX 5090 32GB Graphics Card", price="3,499.99", asin="B000000001"):
    return (f'<div data-asin="{asin}" data-component-type="s-search-result">'
            f'<h2 aria-label="{title}">Item</h2><span class="a-price" data-a-size="xl">'
            f'<span class="a-offscreen">${price}</span></span></div>')


class AmazonPrices(unittest.TestCase):
    def test_observations_only_and_deduplicate(self):
        rows, issues = amazon.scan(lambda url: card() + card("RTX PRO 5000 Blackwell 72GB GPU", asin="B100000002"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["price"], 3499.99)
        self.assertEqual(rows[0]["url"], "https://www.amazon.com/dp/B000000001")
        self.assertIn("No alerts", issues[0])
        for item in rows:
            self.assertFalse(item["in_stock"] or item["stock_known"] or item["delivery"] or item["condition"])

    def test_excludes_accessories_pcs_and_other_cards(self):
        titles = ["Water Block for GeForce RTX 5090 32GB GPU", "RTX 5090 32GB External GPU",
                  "RTX 5090 32GB GPU Prebuilt Gaming PC", "RTX 5090 Laptop GPU 32GB", "RTX 5080 16GB GPU",
                  "RTX 5090 32GB GPU Desktop Ryzen", "RTX PRO 6000 Blackwell 96GB Server GPU",
                  "RTX PRO 5000 48GB GPU", "RTX PRO 5500 Blackwell 48GB GPU", "RTX 5090 32GB GPU (Renewed)"]
        self.assertEqual(list(amazon._parse("".join(card(t) for t in titles))), [])

    def test_pro_models(self):
        for title in ("RTX PRO 5000 Blackwell 48GB GPU", "RTX PRO 5500 Blackwell 84 GB Graphics Card",
                      "RTX PRO 6000 Blackwell 96 GB Max-Q GPU", "RTX PRO 6000 Blackwell 96GB Workstation GPU"):
            self.assertTrue(amazon._standalone(title))

    def test_ambiguous_prices(self):
        for markup in (card() + "/mo", card().replace("a-price", "a-price a-text-price"),
                       card(price="45"), card(price="1,5.00"), card() + card().split("</h2>")[-1]):
            self.assertEqual(list(amazon._parse(markup)), [])

    def test_blocked_search(self):
        rows, issues = amazon.scan(lambda url: "Service unavailable")
        self.assertEqual(rows, [])
        self.assertEqual(len(issues), len(amazon.QUERIES))


if __name__ == "__main__":
    unittest.main()
