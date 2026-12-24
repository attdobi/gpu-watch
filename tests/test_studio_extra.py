import json
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from gpuwatch import policy, studio_extra as studio


MAX = studio.PARTS[0]
APPLE = MAX.urls()["Apple"]
NAME = "Mac Studio, M5 Max Chip, 18-core CPU, 40-core GPU, 128GB memory, 512GB storage"
EXP = "https://expercom.com/products/mac-studio-128-512"
VARIANT = dict(id=321, sku=MAX.sku, available=True, price="4500.00")
ZIP = "95050"


def offer(seller, **fields):
    base = {"@type": "Offer", "priceCurrency": "USD", "price": "4500.00",
            "availability": "https://schema.org/InStock", "seller": {"name": seller},
            "itemCondition": "https://schema.org/NewCondition",
            "shippingDetails": {"shippingDestination": {"postalCode": ZIP, "addressCountry": "US"}}}
    return {**base, **fields}


def page(name, url, offers, sku=MAX.sku):
    product = {"@type": "Product", "name": name, "url": url, "offers": offers, "mpn": sku}
    return '<script type="application/ld+json">' + json.dumps(product) + '</script>'


def apple(name=NAME, url=APPLE, **fields):
    data = {"@type": "Offer", "priceCurrency": "USD", "price": 5099, **fields}
    return page(name, url, [data])


def expercom(**fields):
    return page(MAX.expercom_name, EXP, offer("Expercom", sku=MAX.sku, url=EXP + "?variant=321", **fields))


class StudioExtra(TestCase):
    def test_unique_product_map_and_unambiguous_memory_storage(self):
        self.assertEqual(len({p.sku for p in studio.PARTS}), 20)
        for part in studio.PARTS:
            with self.subTest(sku=part.sku):
                model = "Mac Studio " + part.chip
                self.assertEqual(policy.model_for(part.title), model)
                self.assertEqual(policy.memory(part.title), studio.CHIPS[part.chip][2])
                self.assertEqual(studio.links(model, part.ssd), part.urls())
        self.assertFalse(studio.links("Mac Studio M5 Ultra", "512GB"))

    def test_apple_requires_exact_variant_and_single_price(self):
        row = studio._direct(apple(), "Apple", APPLE, MAX)
        self.assertEqual((row["title"], row["price"]), (MAX.title, 5099))
        self.assertFalse(row["stock_known"])
        self.assertFalse(row["delivery"])
        for body in (apple(NAME.replace("128GB", "36GB")), apple(NAME.replace("512GB", "1TB")),
                     apple(NAME.replace("40-core", "32-core")), apple(url=studio.APPLE),
                     apple(price="NaN"), apple(price=0), apple(priceCurrency="CAD"),
                     page(NAME, APPLE, [offer("Apple"), offer("Apple")])):
            with self.subTest(body=body), self.assertRaises(ValueError):
                studio._direct(body, "Apple", APPLE, MAX)

    @patch.object(studio, "POSTAL_CODE", ZIP)
    @patch.object(policy, "POSTAL_CODE", ZIP)
    def test_sale_requires_cross_checked_variant_and_delivery(self):
        item = dict(title=MAX.expercom_name, handle=EXP.split("/")[-1], variants=[VARIANT])
        pages = {studio.EXPERCOM: json.dumps({"products": [item]}), EXP: expercom()}
        rows, notes = studio._shop(pages.__getitem__, "Expercom")
        self.assertFalse(notes)
        self.assertEqual(rows[0]["delivery"], "Shipping to " + ZIP)
        rows.append(studio._direct(apple(), "Apple", APPLE, MAX))
        result = policy.classify(rows)
        self.assertEqual(policy.changes(result, {}), {EXP: 4500})
        for wrong in (dict(price=1), dict(available=False), dict(sku="other"), dict(id=123)):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                studio._direct(expercom(), "Expercom", EXP, MAX, {**VARIANT, **wrong})

    @patch.object(studio, "POSTAL_CODE", ZIP)
    def test_shipping_country_or_region_is_not_zip_confirmation(self):
        for shipping in ({}, {"shippingDestination": {"addressCountry": "US", "addressRegion": ["CA"]}},
                         {"shippingDestination": {"postalCode": ZIP, "addressCountry": "CA"}},
                         {"shippingDestination": {"postalCode": ZIP, "addressCountry": "US"}, "doesNotShip": True}):
            with self.subTest(shipping=shipping):
                row = studio._direct(expercom(shippingDetails=shipping), "Expercom", EXP, MAX, VARIANT)
                self.assertFalse(row["delivery"])
        sold = studio._direct(expercom(availability="SoldOut"), "Expercom", EXP, MAX, dict(VARIANT, available=False))
        self.assertTrue(sold["stock_known"])
        self.assertFalse(sold["in_stock"] or sold["delivery"])

    def test_santa_clara_only(self):
        part = studio.PARTS[1]
        url = part.urls()["Micro Center"]
        for place, expected in (("Micro Center - Santa Clara", "Santa Clara pickup"),
                                ("Tustin", ""), ("Santa Clara nearby", "")):
            data = offer("Micro Center", availableAtOrFrom={"name": place})
            body = page(part.title, url.split("?")[0], data, part.sku)
            row = studio._direct(body, "Micro Center", url, part)
            self.assertEqual(row["delivery"], expected)

    def test_abt_uses_only_the_stores_own_seller_reference(self):
        part = studio.PARTS[1]
        url = part.urls()["Abt"]
        data = offer("Abt", availability="SoldOut")
        data["seller"] = {"@id": "https://www.abt.com/#organization"}
        body = page(part.title, url, data, part.sku)
        row = studio._direct(body, "Abt", url, part)
        self.assertTrue(row["stock_known"])
        self.assertFalse(row["in_stock"] or row["delivery"])
        with self.assertRaises(ValueError):
            studio._direct(body.replace("abt.com/#organization", "abt.com/#other"), "Abt", url, part)

    def test_direct_checks_refuse_wrong_product_or_seller(self):
        url = MAX.urls()["B&H"]
        for body in (page(MAX.title, url, offer("Adorama")),
                     page(MAX.title, url, offer("B&H"), sku="wrong"),
                     page(MAX.title, url, offer("B&H", itemCondition="UsedCondition")),
                     page(MAX.title, url, offer("B&H", url="https://other.example.com/")),
                     page(MAX.title + " special order", url, offer("B&H")),
                     page(MAX.title + " 64GB", url, offer("B&H")),
                     page(MAX.title + " 128GB SSD", url, offer("B&H"))):
            with self.subTest(body=body), self.assertRaises(ValueError):
                studio._direct(body, "B&H", url, MAX)

    def test_guides_are_references_only_and_discard_affiliate_links(self):
        data = {"@type": "AggregateOffer", "lowPrice": 5, "offers": [
            offer("B&H Photo", url="https://affiliate.example/link"), offer("Unknown"),
            offer("Adorama", itemCondition="https://schema.org/UsedCondition")]}
        body = page(MAX.guide_name, studio.GUIDES[0], data)
        quote, = studio._guide(body)
        self.assertEqual(quote["url"], MAX.urls()["B&H"])
        self.assertEqual(quote["price"], 4500)
        self.assertFalse(quote["stock_known"] or quote["in_stock"] or quote["delivery"])
        self.assertEqual(quote["quote_source"], "AppleInsider")
        self.assertFalse(policy.changes(policy.classify([quote]), {}))
        self.assertFalse(list(studio._guide(page(MAX.guide_name, "", data, sku="other"))))

    def test_blocked_merchant_stops_without_losing_other_sources(self):
        requests = []

        def fetch(url):
            requests.append(url)
            if url == APPLE:
                return apple()
            raise OSError("blocked")

        rows, issues = studio.scan(fetch)
        self.assertEqual([r["url"] for r in rows], [APPLE])
        self.assertEqual(sum("bhphotovideo.com" in url for url in requests), 1)
        self.assertTrue(any("Micro Center" in note for note in issues))

    def test_retired_product_does_not_stop_retailer(self):
        first, second = studio.PARTS[1:3]

        def fetch(url):
            if url == first.urls()["Abt"]:
                raise HTTPError(url, 404, "missing", {}, None)
            return page(second.title, url, offer("Abt Electronics"), second.sku)

        rows, issues = studio._shop(fetch, "Abt")
        self.assertEqual([r["title"] for r in rows], [second.title])
        self.assertIn(first.sku, issues[0])
