"""Offline product pages for the 6000-series workstation checks."""
import json
from unittest import TestCase
from unittest.mock import patch

from gpuwatch import workstation_extra as cards


def cdw(sku=cards.WORKSTATION, stock="Item Backordered"):
    url = cards.CDW[sku]
    edition = "Max Q " if sku == cards.MAX_Q else ""
    return f"""
    <meta property="og:url" content="{url}">
    <h1>NVIDIA RTX PRO™ 6000 Blackwell {edition}Workstation Edition</h1>
    <span itemprop="mpn">{sku}</span><span itemprop="sku">{url.rsplit('/', 1)[1]}</span>
    96 GB GDDR7. Save $2,353.01. <div data-priceValue="19999">$19,999.00</div>
    <span class="price-type-selected" data-priceValue="17645.99">$17,645.99</span>
    <input data-is-current-tenant-cdwus="true" data-isDiscontinued="false" data-stockstatus="{stock}">
    <input id="StickyHeaderStockStatus" value="{stock}">
    <ui-inventory to-zip-code="10001"></ui-inventory> Add To Cart"""


def tech(sku=cards.MAX_Q, name="PNY NVIDIA RTX&#8482; PRO 6000 Graphic Card - 96 GB GDDR7", **overrides):
    url = cards.TECH_CARDS[sku]
    offer = {"@type": "Offer", "url": url, "priceCurrency": "USD", "price": "9100",
             "availability": "https://schema.org/InStock",
             "itemCondition": "https://schema.org/NewCondition", **overrides}
    product = {"@type": "Product", "sku": sku, "mpn": sku, "url": url,
               "name": f"{name} - {sku}", "offers": offer}
    return f"""
    <meta itemprop="availability" content="in_stock">
    <h1>{name}</h1>
    <script type="application/ld+json">{json.dumps(product)}</script>
    <p class="price">$9,100.00</p>
    <p class="ItemNav-InStock test">In Stock &amp; Ready to Ship</p>"""


class WorkstationPages(TestCase):
    def test_cdw_distinguishes_backorder_and_prices_from_discounts(self):
        row = cards._cdw(cdw(), cards.WORKSTATION)
        self.assertEqual(row["price"], 17645.99)
        self.assertTrue(row["stock_known"])
        self.assertFalse(row["in_stock"])
        row = cards._cdw(cdw(cards.MAX_Q, "In Stock"), cards.MAX_Q)
        self.assertIn("Max-Q", row["title"])
        self.assertTrue(row["in_stock"])
        self.assertFalse(row["delivery"])
        stale = cdw().replace('data-stockstatus="Item Backordered"', 'data-stockstatus="In Stock"')
        self.assertFalse(cards._cdw(stale, cards.WORKSTATION)["stock_known"])

    def test_cdw_rejects_wrong_edition_or_price(self):
        for page in (cdw(cards.MAX_Q), cdw().replace("Workstation", "Server"),
                     cdw().replace("96 GB", "24 GB"), cdw().replace("17,645.99", "17.00"),
                     cdw() + '<span class="price-type-selected" data-priceValue="6999">$6,999.00</span>'):
            with self.assertRaises(ValueError):
                cards._cdw(page, cards.WORKSTATION)

    def test_tech_exact_sku_selects_the_edition(self):
        self.assertIn("Workstation", cards._tech(tech(cards.WORKSTATION), cards.WORKSTATION)["title"])
        self.assertIn("Max-Q", cards._tech(tech(), cards.MAX_Q)["title"])
        name = "Lenovo NVIDIA RTX 6000 Ada Graphic Card - 48 GB GDDR6"
        row = cards._tech(tech("4X61L84590", name), "4X61L84590")
        self.assertIn("RTX 6000 Ada 48GB", row["title"])

    @patch.object(cards, "POSTAL_CODE", "12345")
    def test_tech_requires_explicit_zip_and_consistent_visible_stock(self):
        shipping = {"shippingDestination": {"addressCountry": "US", "postalCode": "12345"}}
        page = tech(shippingDetails=shipping)
        self.assertEqual(cards._tech(page, cards.MAX_Q)["delivery"], "Shipping to 12345")
        self.assertFalse(cards._tech(page.replace("12345", "23456"), cards.MAX_Q)["delivery"])
        self.assertFalse(cards._tech(tech(), cards.MAX_Q)["delivery"])
        page = page.replace("In Stock &amp; Ready to Ship", "Out Of Stock")
        conflict = cards._tech(page, cards.MAX_Q)
        self.assertFalse(conflict["stock_known"])
        self.assertFalse(conflict["delivery"])
        sold = cards._tech(page.replace("/InStock", "/OutOfStock"), cards.MAX_Q)
        self.assertTrue(sold["stock_known"])
        self.assertFalse(sold["in_stock"])

    def test_tech_rejects_ambiguous_or_unrelated_offers(self):
        for page in (tech(cards.WORKSTATION), tech().replace("96 GB", "48 GB"),
                     tech().replace("Graphic Card", "Server Graphic Card"),
                     tech().replace("GDDR7", "GDDR7 - Refurbished"),
                     tech().replace("$9,100.00", "$910.00"), tech() + tech(), tech(priceCurrency="CAD"),
                     tech(itemCondition="https://schema.org/UsedCondition"), tech(seller={"name": "Reseller"})):
            with self.assertRaises(ValueError):
                cards._tech(page, cards.MAX_Q)

    def test_one_failed_source_does_not_hide_the_other(self):
        def fetch(url):
            if url in cards.CDW.values():
                raise OSError("offline")
            if url == cards.TECH_CARDS[cards.MAX_Q]:
                return tech()
            return ""

        rows, notes = cards.scan(fetch)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["seller"], "Tech-America")
        self.assertEqual(len([n for n in notes if n.startswith("CDW")]), 1)
