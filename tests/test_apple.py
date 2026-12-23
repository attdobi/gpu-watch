import json
import unittest

from gpuwatch import apple


TITLE = "Mac Studio - M5 Ultra 30-core CPU 64-core GPU - 256GB Memory - 8TB Storage"
LINK = "https://expercom.com/products/mac-studio-test"


def page(url, name=TITLE, **offer):
    data = dict(name=name, url=url, offers={"@type": "Offer", "priceCurrency": "USD",
                                           "seller": {"name": "Apple" if url.startswith(apple.APPLE) else "Expercom"},
                                           "price": "12999.00", **offer})
    return '<script type="application/ld+json">' + json.dumps({"@type": "Product", **data}) + '</script>'


def apple_landing():
    data = {
        "configDisplayValues": {"memory-dimensionMemory": {"variantOrder": ["96gb", "256gb", "512gb"]}},
        "products": [{"priceKey": "m5ultra-30-64"}, {"priceKey": "m5max-18-40"}]
    }
    return "productSelectionData: " + json.dumps(data) + ", nextField: 1"


def expercom_catalog(available=True):
    variant = {"price": "12999.00", "available": available}
    return json.dumps({"products": [
        {"title": TITLE.replace("8TB", "4TB")},
        {"title": TITLE.replace("256GB", "96GB")},
        {"title": TITLE, "handle": "mac-studio-test", "variants": [variant]}
    ]})


class MacStudioScan(unittest.TestCase):
    def test_apple_missing_stock_and_fallback_prices(self):
        def fetch(url):
            if url == apple.APPLE:
                return apple_landing()
            if url == apple.EXPERCOM:
                raise OSError("unavailable")
            if "256gb-memory" in url:
                return page(url)
            if "512gb-memory" in url:
                return page(apple.APPLE, "Mac Studio", **{"@type": "AggregateOffer", "lowPrice": 2499})
            raise ValueError("wrong SKU")

        rows, issues = apple.scan(fetch)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["price"], 12999)
        self.assertFalse(rows[0]["stock_known"])
        self.assertFalse(rows[0]["in_stock"])
        self.assertEqual(rows[0]["delivery"], "")
        self.assertIn("without verified stock", issues[0])
        self.assertIn("Expercom", issues[1])

    def test_catalog_confirms_item_and_california_shipping(self):
        shipping = {"shippingDestination": {"addressCountry": "US", "addressRegion": ["CA", "UT"]}}
        pages = {apple.APPLE: "Unavailable", apple.EXPERCOM: expercom_catalog(),
                 LINK: page(LINK, availability="https://schema.org/InStock", shippingDetails=shipping,
                            itemCondition="https://schema.org/NewCondition", seller={"name": "Expercom"})}
        rows, issues = apple.scan(pages.__getitem__)
        self.assertEqual(len(issues), 1)
        self.assertIn("Apple", issues[0])
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["in_stock"] and rows[0]["stock_known"])
        self.assertEqual(rows[0]["url"], LINK)
        self.assertIn("California", rows[0]["delivery"])
        self.assertEqual(rows[0]["condition"], "new")

    def test_conflicts_do_not_trigger(self):
        for data in [dict(availability="OutOfStock"), dict(availability="InStock", price=100),
                     dict(availability="InStock", priceCurrency="CAD"), dict(availability="InStock", price="nan"),
                     dict(availability="InStock", seller={"name": "Other Shop"})]:
            with self.subTest(**data):
                pages = {apple.APPLE: "Unavailable", apple.EXPERCOM: expercom_catalog(),
                         LINK: page(LINK, **data)}
                rows, issues = apple.scan(pages.__getitem__)
                self.assertEqual(rows, [])
                self.assertTrue(any("Expercom" in msg for msg in issues))

    def test_sold_out_and_unknown_condition(self):
        pages = {apple.APPLE: "Unavailable", apple.EXPERCOM: expercom_catalog(False),
                 LINK: page(LINK, availability="https://schema.org/OutOfStock")}
        rows, _ = apple.scan(pages.__getitem__)
        self.assertFalse(rows[0]["in_stock"])
        self.assertTrue(rows[0]["stock_known"])
        self.assertEqual(rows[0]["condition"], "")
        self.assertEqual(rows[0]["delivery"], "")

    def test_future_ultra_requires_eight_tb(self):
        self.assertTrue(apple._target("Mac Studio, M7 Ultra, 768GB memory, 8TB storage"))
        self.assertFalse(apple._target("Mac Studio, M7 Ultra, 768GB memory, 18TB storage"))
        self.assertFalse(apple._target("Mac Studio, M5 Max, 256GB memory, 8TB storage"))

    def test_unusable_sources(self):
        rows, issues = apple.scan(lambda url: "<html>Unavailable</html>")
        self.assertEqual(rows, [])
        self.assertEqual(len(issues), 2)


if __name__ == "__main__":
    unittest.main()
