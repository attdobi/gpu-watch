"""Exact 8 TB configurations. Reject option prices and ambiguous stock."""
import re
from urllib.parse import urlsplit
SKUS={
 'Z1U500071':(256,64,'1997819-REG/apple_ms_m5u_08_mac_studio_m5_ultra'),
 'Z1U50009R':(256,80,'1997829-REG/apple_ms_m5u_18_mac_studio_m5_ultra'),
 'Z1U5000TM':(512,80,'2011224-REG/apple_z1u5_04_mac_studio_m5_ultra')}
PAGES={k:'https://www.bhphotovideo.com/c/product/'+v[2]+'.html' for k,v in SKUS.items()}
EXPER='https://expercom.com/pages/price-list'

def studio_row(sku,body,url):
    if not url.startswith("https://"):
        return
    gb,cores,_=SKUS[sku]
    body=body.replace('\xa0',' ')
    if not re.search(r'\b'+sku+r'\b',body,re.I): return
    if not all(re.search(s,body,re.I) for s in ('Mac Studio','M5 Ultra',fr'\b{gb}\s*GB\b',r'\b8\s*TB\b')): return
    # Do not attribute a different variant's price or stock to the requested SKU.
    gpu_counts = set(re.findall(r'\b(\d+)[ -]core\s+GPU\b', body, re.I))
    if gpu_counts and gpu_counts != {str(cores)}:
        return
    if any(other in body.upper() for other in SKUS if other != sku):
        return
    if urlsplit(url).hostname=='expercom.com':
        site='Expercom'
    elif urlsplit(url).hostname=='www.bhphotovideo.com' and urlsplit(url).path==urlsplit(PAGES[sku]).path:
        site='B&H'
    else: return
    # A five-digit whole-machine price, never an upgrade, savings or monthly payment.
    prices=[]
    for line in body.splitlines():
        if re.search(r'sav(?:e|ings)|was |original price|per month|/mo|[+\-−]\s*\$',line,re.I): continue
        for m in re.finditer(r'\$\s*(\d{2},?\d{3})(?:\.(\d\d)|00)?(?![\d.,])',line):
            prices.append(float(m[1].replace(',','')+'.'+(m[2] or '00')))
    price = prices[0] if len(set(prices)) == 1 else None
    status='unknown'
    if re.search(r'out of stock|coming soon|pre.?order|back.?order|special order|when in stock|unavailable|not in stock',body,re.I):
        status='unavailable'
    elif re.search(r'\bin stock\b|ships today',body,re.I): status='available'
    return dict(site=site,title=f'Mac Studio M5 Ultra {cores}-core GPU {gb}GB 8TB {sku}',gb=gb,
                usd=price,status=status,stores=[],url=url,sku=sku)

def studio_extract(page,sku):
    if sku=='Expercom':
        data=page.locator('tr').evaluate_all("""rows=>rows.map(r=>[r.innerText,r.querySelector('a[href]')?.href])""")
        return [r for body,url in data for key in SKUS if key in body and
                (r:=studio_row(key,body,url or EXPER+'#'+key))]
    body=page.locator('body').inner_text()
    # Ignore other products further down the page.
    body=re.split(r'Frequently Bought Together|Recommended Accessories|Similar Items|'
                  r'Protect Your Gear|Business Financing Options',body,flags=re.I)[0]
    r=studio_row(sku,body,page.url)
    return [r] if r else []
