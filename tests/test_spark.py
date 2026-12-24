"""Offline fixtures for US GB10 retail listings."""
import json
from unittest import TestCase
from unittest.mock import patch

from gpuwatch import policy, spark
from gpuwatch.config import CONFIG


def product(name, sku, price=3500, **offer):
    data = {"@type": "Product", "sku": sku, "name": name,
            "offers": {"@type": "Offer", "priceCurrency": "USD", "price": price,
                       "availability": "https://schema.org/InStock", **offer}}
    return '<script type="application/ld+json">' + json.dumps(data) + '</script>'


URL = "https://www.centralcomputer.com/pny-spark.html"
NAME = "PNY NVIDIA DGX Spark GB10 128GB 4TB SSD"
STOCK = ('<li class="Storetilte_centent_Name"><a>Sunnyvale</a>'
         '<span class="instock">2</span></li>')
CARD = (f'<li class="item product product-item"><a class="product-item-link" href="{URL}">{NAME}</a>'
        'Model: NVDGXSPARK-PB Item: SYSNVIGXSPAR '
        f'<div data-price-amount="3500" data-price-type="finalPrice"></div>{STOCK}</li>')
DETAIL = (f'<meta property="og:url" content="{URL}">'
          '<meta property="product:price:amount" content="3500">'
          '<meta property="product:price:currency" content="USD">'
          '<meta property="product:availability" content="in stock">'
          + product(NAME, "SYSNVIGXSPAR", url=URL) + STOCK)


def local(card=CARD, detail=DETAIL):
    return spark._central({spark.LINKS[spark.CENTRAL]: card, URL: detail}.__getitem__)[0]


class SparkTests(TestCase):
    @patch.dict(CONFIG, gb10_max_usd=3500)
    def test_local_pickup_and_alert_deduplication(self):
        rows = policy.classify(local())
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["model"], row["gb"], row["storage"]), (spark.SPARK, 128, "4TB"))
        self.assertEqual(row["delivery"], "Pickup in Sunnyvale")
        self.assertFalse(row["reason"])
        updated = policy.changes(rows, {})
        self.assertTrue(row["fresh"])
        policy.changes(rows, updated)
        self.assertFalse(row["fresh"])

    def test_reject_accessories_bundles_conflicting_memory_or_price(self):
        for bad in (CARD.replace("128GB", "64GB"), CARD.replace("128GB", "64GB or 128GB"),
                    CARD.replace("4TB", "1TB"), CARD.replace("SYSNVIGXSPAR", "OTHER"),
                    CARD.replace(NAME, NAME + " Adapter"), CARD.replace(NAME, NAME + " 2-Pack"),
                    CARD.replace(NAME, NAME + " Open Box"), CARD.replace(URL, "https://example.org/item.html"),
                    CARD.replace("3500", "100")):
            with self.subTest(card=bad):
                self.assertFalse(local(bad))

    def test_unavailable_and_conflicting_evidence_never_alerts(self):
        for card, page in ((CARD.replace("Model:", "Special Order Model:"), DETAIL),
                           (CARD.replace(">2<", ">0<"), DETAIL),
                           (CARD, DETAIL.replace("Sunnyvale", "San Mateo")),
                           (CARD, DETAIL.replace("/InStock", "/OutOfStock")),
                           (CARD, DETAIL.replace("SYSNVIGXSPAR", "OTHER")),
                           (CARD, DETAIL.replace("USD", "CAD")),
                           (CARD, DETAIL.replace('"price":', '"itemCondition": "https://schema.org/UsedCondition", "price":'))):
            with self.subTest(card=card, detail=page):
                self.assertFalse(policy.changes(policy.classify(local(card, page)), {}))

    def test_compatible_systems_keep_original_model_and_drive(self):
        for part, (name, size, _) in spark.PARTS.items():
            row, = policy.classify([spark._row(spark.CENTRAL, URL, 3100, part)])
            self.assertEqual(row["model"], spark.SPARK if "DGX Spark" in name else name)
            self.assertEqual(row["storage"], f"{size}TB")
            self.assertEqual(row["gb"], 128)

    def test_nvidia_course_is_not_a_system_price(self):
        page = "NVIDIA DGX Spark GB10 128GB 4TB Free bonus course ($90 value) $3,999.00 Add to Cart"
        row = spark._marketplace(page)
        self.assertEqual(row["price"], 3999)
        self.assertFalse(row["stock_known"])
        for bad in (page.replace("$3,999.00", ""), page + " $120.00/mo", page.replace("128GB", "64GB"),
                    page.replace("4TB", "1TB"), page + " bundle"):
            with self.assertRaises(ValueError):
                spark._marketplace(bad)

    def test_micro_center_requires_santa_clara_new_and_direct(self):
        kwargs = dict(seller={"name": "Micro Center"}, itemCondition="https://schema.org/NewCondition",
                      availableAtOrFrom={"name": "Santa Clara Store"})
        page = product("NVIDIA DGX Spark 128 GB 4TB", "904870", **kwargs)
        self.assertEqual(spark._retail(page, "Micro Center")["delivery"], "Santa Clara pickup")
        self.assertFalse(spark._retail(page.replace("Santa Clara", "Tustin"), "Micro Center")["delivery"])
        for bad in (page.replace("Micro Center", "Other"), page.replace("NewCondition", "UsedCondition"),
                    page.replace("904870", "123456"), page + page):
            with self.assertRaises(ValueError):
                spark._retail(bad, "Micro Center")

    def test_verified_shipping_requires_matching_us_zip(self):
        offer = dict(seller={"name": "Best Buy"}, itemCondition="https://schema.org/NewCondition",
                     shippingDetails={"shippingDestination": {"postalCode": "90001", "addressCountry": "US"}})
        page = product(NAME, "13156856", **offer)
        with patch.object(spark, "POSTAL_CODE", "90001"):
            self.assertEqual(spark._retail(page, "Best Buy")["delivery"], "Shipping to 90001")
            self.assertFalse(spark._retail(page.replace("90001", "90002"), "Best Buy")["delivery"])
            self.assertFalse(spark._retail(page.replace('"US"', '"CA"'), "Best Buy")["delivery"])

    def test_asus_direct_is_a_price_without_local_stock(self):
        sku, part = next(iter(spark.ASUS_SKUS.items()))
        url = f"https://eshop.asus.com/us/{sku.lower()}-asus-ascent-gx10.html"
        page = (product(spark.GX10, sku, url=url)
                + f'<p>Product Name: {part} Part Number: {sku} GB10 Memory 128 GB LPDDR5x</p>')
        row = spark._oem(page, spark.ASUS, url, sku)
        self.assertTrue(row["in_stock"])
        self.assertFalse(row["delivery"])
        with self.assertRaises(ValueError):
            spark._oem(page.replace("128 GB", "64 GB"), spark.ASUS, url, sku)

    def test_tech_america_requires_matching_price_part_number_and_stock_label(self):
        part = "ATAGB10-9001"
        url = spark.TECH_ROOT + spark.TECH_PAGES[part] + "/" + part.lower()
        data = {"@type": "Product", "name": "Gigabyte AI TOP ATOM GB10 128GB 4TB",
                "mpn": part, "sku": part, "url": url,
                "offers": {"@type": "Offer", "url": url, "price": "3600", "priceCurrency": "USD",
                           "itemCondition": "https://schema.org/NewCondition",
                           "availability": "https://schema.org/InStock"}}
        page = ('<script type="application/ld+json">' + json.dumps(data) + '</script>'
                '<meta itemprop="price" content="3600">'
                '<p class="ItemNav-InStock">In Stock &amp; Ready to Ship</p>')
        row = spark._oem(page, spark.TECH, url, part)
        self.assertTrue(row["in_stock"])
        self.assertFalse(row["delivery"])
        self.assertFalse(spark._oem(page.replace("Ready to Ship", "Backordered"),
                                    spark.TECH, url, part)["stock_known"])
        for bad in (page.replace('content="3600"', 'content="3599"'), page.replace(part, "OTHER"),
                    page.replace("128GB", "64GB"), page.replace("NewCondition", "UsedCondition")):
            with self.assertRaises(ValueError):
                spark._oem(bad, spark.TECH, url, part)

    def test_store_failure_does_not_interrupt_other_checks(self):
        def fetch(url):
            if url == spark.LINKS[spark.CENTRAL]:
                return CARD
            if url == URL:
                return DETAIL
            raise TimeoutError("offline")
        rows, errors = spark.scan(fetch)
        self.assertEqual([row["url"] for row in rows], [URL])
        self.assertTrue(any("NVIDIA" in note for note in errors))
