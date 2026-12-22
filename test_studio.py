from studio import *
from watch import match
import unittest
class Studio(unittest.TestCase):
    def test_prices(self):
        for sku,(gb,cores,_) in SKUS.items():
            text=f'Mac Studio M5 Ultra {sku}\n{gb}GB Unified RAM | 8TB SSD\n256GB- $11,500.00\n'
            for price,expected in [('25,000.00',True),('25,000.01',False),('25,799',False),('12,999',True)]:
                row=studio_row(sku,text+'$'+price+'\nIn Stock',PAGES[sku])
                self.assertEqual(match(row),expected)
                self.assertEqual(row['gb'],gb)
            self.assertFalse(match(studio_row(sku,text+'$12,999\nAdd to Cart\nComing Soon',PAGES[sku])))
            self.assertIsNone(studio_row(sku,text.replace('8TB','16TB'),PAGES[sku]))
    def test_expercom(self):
        row=studio_row('Z1U500071','Mac Studio M5 Ultra 256GB 8TB Z1U500071 $12,999.00 Out of stock',EXPER)
        self.assertEqual(row['usd'],12999)
        self.assertFalse(match(row))
