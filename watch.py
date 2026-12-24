from studio import PAGES,EXPER,studio_extract
import re
import sys
from urllib.parse import quote_plus,urlsplit
from playwright.sync_api import sync_playwright

from gpuwatch.config import CONFIG
from gpuwatch.policy import memory, model_for

LIMIT=CONFIG['max_usd']
STORES=['San Mateo','San Francisco','Sunnyvale','Santa Clara','East Bay']
SOURCES={
'Central Computers':'https://www.centralcomputer.com/catalogsearch/result/?q=',
'Micro Center':'https://www.microcenter.com/search/search_results.aspx?storeid=195&Ntt=',
'Best Buy':'https://www.bestbuy.com/site/searchpage.jsp?st=',
'B&H':'https://www.bhphotovideo.com/c/search?q=',
'NVIDIA':'https://marketplace.nvidia.com/en-us/consumer/graphics-cards/nvidia-geforce-rtx-5090/'}


def santa_clara_stock(body):
    """Parse a stock statement, never a store selector or a substring of '0 IN STOCK'."""
    text = " ".join(body.split())
    counts = re.findall(
        r"\b(\d+)\+?\s+(?:in\s+)?stock\s+(?:at|in)\s+(?:the\s+)?Santa Clara\b"
        r"|\bSanta Clara(?: Store)?[ :–-]+(\d+)\+?\s+in stock\b", text, re.I)
    if counts:
        return all(int(left or right) > 0 for left, right in counts)
    return bool(re.search(
        r"\bin stock (?:at|in) (?:the )?Santa Clara\b|\bSanta Clara(?: Store)?[ :–-]+in stock\b",
        text, re.I))


def model(name):
    if model_for(name) in ("RTX A6000", "RTX 6000 Ada"):
        return 48
    if "radeon" in name.lower():
        return memory(name) if (model_for(name) or "").startswith("Radeon") else None
    if re.search(r'open.box|refurb|used\b|laptop|notebook|gaming (pc|desktop)|ryzen|core (i\d|ultra)|water.?block|box only|server edition|bundle|prebuilt|for (nvidia )?(geforce )?rtx',name,re.I): return
    if re.search(r'rtx[\s-]*5090\b',name,re.I): return 32
    m=re.search(r'rtx[\s-]*pro[\s-]*(5000|5500|6000)\b',name,re.I)
    if m and re.search('blackwell|gddr7',name,re.I):
        for n in {'5000':[48,72],'5500':[84],'6000':[96]}[m[1]]:
            if re.search(fr'\b{n}\s*GB',name,re.I): return n

def parse(site,name,body,url):
    if site=='Micro Center' and not model(name) and re.search('RTX PRO',name,re.I):
        name+=' '+ ' '.join(re.findall(r'(?:48|72|84|96)\s*GB',body,re.I)[:1])
    gb=model(name)
    if not gb or not url.startswith('https://') or urlsplit(url).hostname!=urlsplit(SOURCES[site]).hostname: return
    # Strip discounts and financing before looking for the actual selling price.
    price_text = re.sub(
        r'(?:save(?: up to)?|savings|original price|was|regular price|msrp)\s*:?\s*\$\s*[\d,.]+'
        r'|\$\s*[\d,.]+\s*(?:/(?:mo|month)|per month|off\b|savings\b)', '', body, flags=re.I)
    current = re.findall(r'our price\s*:?\s*(\$\s*[\d,.]+)', price_text, re.I)
    if current:
        price_text = ' '.join(current)
    amounts=re.findall(r'\$\s*(\d{1,3},\d{3}|\d{4,5})(?:\.(\d\d))?(?![\d,.])',price_text)
    prices = {float(a.replace(',', '') + '.' + (b or '00')) for a, b in amounts}
    price = prices.pop() if len(prices) == 1 else None
    stores=[]
    if site=='Central Computers':
        for s in STORES:
            m=re.search(r'(?im)^ *'+s+r' *\n(?:[^\n]*\n){0,4}? *(\d+)\+? *$',body)
            if m and int(m[1]): stores.append(s)
    yes=re.search(r'\bin stock\b|add to cart|buy now|in store \(view\)',body,re.I)
    no=re.search(r'out of stock|sold out|unavailable|back.?order|pre.?order|not in stock|open.box|refurbished|coming soon|special order|when in stock|\b0\+?\s+in stock\b',body,re.I)
    if site=='Micro Center':
        yes=santa_clara_stock(body)
        if yes and not no: stores=['Santa Clara']
    state='available' if stores or (yes and not no) else ('unknown' if site=='Micro Center' or not no else 'unavailable')
    return dict(site=site,title=name,gb=gb,usd=price,status=state,stores=stores,url=url)

def match(r):
    if "radeon" in r.get("title", "").lower():
        return False
    return r['status']=='available' and r['usd'] is not None and 0<r['usd']<=(CONFIG['studio_max_usd'] if r.get('sku') else CONFIG['pro_max_usd'] if r['gb']>32 else LIMIT)

def extract(page,site):
    if site=='NVIDIA':
        headline = page.locator('h1').first.inner_text()
        text = page.locator('body').inner_text()
        if re.search(r"\bMemory Size\s*:?\s*32\s*GB\b", text, re.I):
            headline += " 32GB"
        # A whole storefront can include multiple products or installment amounts.
        if len(set(re.findall(r"\$\s*[0-9][0-9,.]*", text))) != 1:
            return []
        cards = [(headline, text, page.url)]
    else:
        cards=page.evaluate(r"""() => {
          let result=[];
          for(let a of document.querySelectorAll('a[href]')){
            let name=(a.innerText||a.title||a.querySelector('img')?.alt||'').trim();
            if(!/rtx[\s-]*(pro[\s-]*)?(5090|5000|5500|a?6000)|radeon\s+(ai\s+)?pro\s+(r9[67]00|w7[89]00)/i.test(name)) continue;
            let box=a.closest('li.product-item,.product-item-info,.product_wrapper,.sku-item,[data-testid="product-card"],[data-selenium="miniProductPage"]');
            if(!box){
              box=a.parentElement;
              for(let i=0;i<5 && box && !/\$\s*\d/.test(box.innerText);i++) box=box.parentElement;
            }
            if(!box||box===document.body||box.innerText.length>5000) continue;
            let links=new Set([...box.querySelectorAll('a[href]')].filter(l=>/rtx[\s-]*(pro[\s-]*)?a?\d{4}|radeon\s+(ai\s+)?pro/i.test(l.innerText)).map(l=>l.pathname));
            if(links.size>1) continue;
            let body=box.innerText;
            for(let el of box.querySelectorAll('li,tr'))
              if(!el.innerText && /San Mateo|East Bay|Sunnyvale|Santa Clara|San Francisco/i.test(el.textContent))
                body+='\n'+el.textContent.trim().replace(/\n\s*/g,'\n');
            result.push([name,body,a.href]);
          }
          return result;
        }""")
    parsed = []
    for name, body, url in cards:
        item = parse(site, name, body, url)
        if item is None:
            continue
        # Store search cards may combine a new price and open-box or finance offers.
        if site == 'Micro Center':
            item['pickup_verified'] = bool(
                item['stores'] and re.search(r'our price\s*:?\s*\$', body, re.I)
                and re.search(r'\bnew\b', body, re.I)
                and not re.search(r'renewed|pre.?owned|used|refurb|open.box|as.is|like new', body, re.I)
            )
        parsed.append(item)
    return parsed


def _jobs():
    queries = ("RTX PRO 6000", "RTX 5090", "RTX PRO 5000", "RTX PRO 5500", "RTX 6000 Ada", "RTX A6000",
               "Radeon AI PRO", "Radeon PRO W7800", "Radeon PRO W7900")
    yield "NVIDIA", "5090", SOURCES["NVIDIA"]
    for site in ("Micro Center", "Best Buy", "B&H"):
        for query in queries:
            yield site, query, SOURCES[site] + quote_plus(query)
    for sku, url in PAGES.items():
        yield "B&H", sku, url
    yield "Expercom", "Expercom", EXPER


def _observation(item):
    pickup = item.get("pickup_verified", False)
    return {
        "title": item["title"],
        "seller": item["site"],
        "url": item["url"],
        "price": item["usd"],
        "in_stock": item["status"] == "available",
        # Generic add-to-cart labels are not reliable proof of stock or delivery.
        "stock_known": pickup or item["status"] == "unavailable",
        "delivery": "Santa Clara pickup" if pickup else "",
        "condition": "new" if pickup else "",
    }


def browser_scan():
    """Read public listings in one temporary browser without user cookies or cart actions."""
    found, issues, blocked = {}, [], set()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, timeout=12000)
        try:
            previous_site = None
            page = None
            for site, query, url in _jobs():
                # A blocked search results page tells us nothing about direct SKU pages.
                group = (site, "product" if query in PAGES else "search")
                if group in blocked:
                    continue
                if site != previous_site:
                    # An outstanding redirect after a failure must not disrupt the next retailer.
                    if page:
                        page.close()
                    page = browser.new_page(locale="en-US")
                    page.set_default_timeout(1800)
                    previous_site = site
                try:
                    response = page.goto(url, wait_until="domcontentloaded", timeout=6500)
                    if not response or not response.ok:
                        raise ValueError(f"HTTP {response.status if response else 'error'}")
                    if urlsplit(page.url).hostname != urlsplit(url).hostname:
                        raise ValueError("redirect to another host")
                    if re.search(r"access denied|just a moment|captcha|robot check|verify you are human",
                                 page.title(), re.I):
                        raise ValueError("verification required")
                    # Give client-rendered offers a short opportunity to appear.
                    page.wait_for_function(
                        r"() => /\$\s*\d|no results|no products found/i.test(document.body.innerText)"
                    )
                    if query in PAGES or query == "Expercom":
                        rows = studio_extract(page, query)
                    else:
                        rows = extract(page, site)
                    priced = [item for item in rows if item["usd"] and item["usd"] > 0]
                    if not priced:
                        issues.append(f"{site} {query}: no verifiable item price in browser.")
                    elif query == "Expercom":
                        missing = PAGES.keys() - {item.get("sku") for item in priced}
                        for sku in sorted(missing):
                            issues.append(f"Expercom {sku}: exact price-list row unverified. Stock unknown.")
                    for item in priced:
                        found[(item["url"], item.get("sku"))] = _observation(item)
                except Exception as exc:
                    blocked.add(group)
                    detail = (str(exc) or type(exc).__name__).splitlines()[0][:160].rstrip(".")
                    issues.append(f"{site} {query}: {detail}. Browser check inconclusive.")
        finally:
            browser.close()
    return list(found.values()), issues


if __name__ == "__main__":
    from gpuwatch.__main__ import main
    sys.exit(main())
