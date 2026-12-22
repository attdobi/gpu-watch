import unittest,shutil
from watch import *
class Checks(unittest.TestCase):
    def test_models(self):
        for n,gb in [(5000,48),(5000,72),(5500,84),(6000,96)]:
            self.assertEqual(model(f'RTX PRO {n} Blackwell {gb}GB'),gb)
        for bad in ['RTX 5090 laptop','RTX 5090 open box','RTX 5090 waterblock','RTX PRO 6000 Ada 48GB']:
            self.assertIsNone(model(bad))
    def test_limit(self):
        for price,status,expected in [('4,000.00','Add to Cart',True),('4,000.01','In Stock',False),('1999','Sold out',False),('3999','',False)]:
            self.assertEqual(match(parse('Best Buy','PNY RTX 5090','$'+price+' '+status,SOURCES['Best Buy'])),expected)
    def test_store(self):
        for s,expected in [('2 IN STOCK AT SANTA CLARA',True),('In stock at Dallas',False),('Out of stock at Santa Clara',False)]:
            self.assertEqual(match(parse('Micro Center','RTX 5090','$3,999 '+s,SOURCES['Micro Center'])),expected)
    def test_pro(self):
        for price,ok in [('8,999.99',True),('10,000.00',True),('10,000.01',False)]:
            r=parse('Micro Center','RTX PRO 5000 Blackwell','72GB GDDR7 4 IN STOCK at Santa Clara Store Original price $11,999.99 Save $3,000.00 Our price $'+price,SOURCES['Micro Center'])
            self.assertEqual(r['usd'],float(price.replace(',','')))
            self.assertEqual(match(r),ok)
    def test_central(self):
        class Fixture:
            def evaluate(self,script):
                return [['MSI RTX 5090','$3,999.99\nSan Mateo\nstreet\nphone\n2\nSunnyvale\n0\nEast Bay\n1','https://www.centralcomputer.com/card']]
        row=extract(Fixture(),'Central Computers')[0]
        self.assertEqual(row['stores'],['San Mateo','East Bay'])
        self.assertTrue(match(row))
    @unittest.skipUnless(sys.platform=='darwin','Mac browser test runs at installation')
    def test_browser(self):
        with sync_playwright() as p:
            b=p.chromium.launch()
            page=b.new_page()
            page.set_content('<li class="product-item"><a href="https://www.centralcomputer.com/card">MSI RTX 5090</a><div>$3,999.99</div><div>San Mateo<br>street<br>phone<br>2<br>Sunnyvale<br>0<br>East Bay<br>1</div></li>')
            row=extract(page,'Central Computers')[0]
            self.assertEqual(row['stores'],['San Mateo','East Bay'])
            self.assertTrue(match(row))
            b.close()
if __name__=='__main__': unittest.main()
