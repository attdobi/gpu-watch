from studio import PAGES,EXPER,studio_extract
import json,re,sys,subprocess,datetime
from pathlib import Path
from urllib.parse import quote_plus,urlsplit
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent
CONFIG=json.loads((ROOT/'settings.json').read_text())
LIMIT=CONFIG['max_usd']
STORES=['San Mateo','San Francisco','Sunnyvale','Santa Clara','East Bay']
SOURCES={
'Central Computers':'https://www.centralcomputer.com/catalogsearch/result/?q=',
'Micro Center':'https://www.microcenter.com/search/search_results.aspx?storeid=195&Ntt=',
'Best Buy':'https://www.bestbuy.com/site/searchpage.jsp?st=',
'B&H':'https://www.bhphotovideo.com/c/search?q=',
'NVIDIA':'https://marketplace.nvidia.com/en-us/consumer/graphics-cards/nvidia-geforce-rtx-5090/'}
def model(name):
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
    current=re.search(r'our price\s*:?\s*(\$\s*[\d,.]+)',body,re.I)
    price_text=current[1] if current else re.sub(r'(?:save|savings|original price|was)\s*:?\s*\$\s*[\d,.]+','',body,flags=re.I)
    amounts=re.findall(r'\$\s*(\d{1,3},\d{3}|\d{4,5})(?:\.(\d\d))?(?![\d,])',price_text)
    price=min([float(a.replace(',','')+'.'+(b or '00')) for a,b in amounts],default=None)
    stores=[]
    if site=='Central Computers':
        for s in STORES:
            m=re.search(r'(?im)^ *'+s+r' *\n(?:[^\n]*\n){0,4}? *(\d+)\+? *$',body)
            if m and int(m[1]): stores.append(s)
    yes=re.search(r'\bin stock\b|add to cart|buy now|in store \(view\)',body,re.I)
    no=re.search('out of stock|sold out|unavailable|back.?order|pre.?order|not in stock|open.box|refurbished|coming soon',body,re.I)
    if site=='Micro Center':
        yes=re.search(r'(?:[1-9]\d*\+? |in )stock\s+(?:at|in)\s+(?:the )?Santa Clara|Santa Clara.{0,25}\bin stock',body,re.I)
        if yes and not no: stores=['Santa Clara']
    state='available' if stores or (yes and not no) else ('unknown' if site=='Micro Center' or not no else 'unavailable')
    return dict(site=site,title=name,gb=gb,usd=price,status=state,stores=stores,url=url)

def match(r):
    return r['status']=='available' and r['usd'] is not None and 0<r['usd']<=(CONFIG['studio_max_usd'] if r.get('sku') else CONFIG['pro_max_usd'] if r['gb']>32 else LIMIT)

def extract(page,site):
    if site=='NVIDIA':
        cards=[(page.locator('h1').first.inner_text(),page.locator('body').inner_text(),page.url)]
    else:
        cards=page.evaluate(r"""() => {
          let result=[];
          for(let a of document.querySelectorAll('a[href]')){
            let name=(a.innerText||a.title||a.querySelector('img')?.alt||'').trim();
            if(!/rtx[\s-]*(pro[\s-]*)?(5090|5000|5500|6000)/i.test(name)) continue;
            let box=a.closest('li.product-item,.product-item-info,.product_wrapper,.sku-item,[data-testid="product-card"],[data-selenium="miniProductPage"]');
            if(!box){
              box=a.parentElement;
              for(let i=0;i<5 && box && !/\$\s*\d/.test(box.innerText);i++) box=box.parentElement;
            }
            if(!box||box===document.body||box.innerText.length>5000) continue;
            let links=new Set([...box.querySelectorAll('a[href]')].filter(l=>/rtx[\s-]*(pro[\s-]*)?\d{4}/i.test(l.innerText)).map(l=>l.pathname));
            if(links.size>1) continue;
            let body=box.innerText;
            for(let el of box.querySelectorAll('li,tr'))
              if(!el.innerText && /San Mateo|East Bay|Sunnyvale|Santa Clara|San Francisco/i.test(el.textContent))
                body+='\n'+el.textContent.trim().replace(/\n\s*/g,'\n');
            result.push([name,body,a.href]);
          }
          return result;
        }""")
    return [r for c in cards if (r:=parse(site,*c))]

def notify(msg):
    print(msg,flush=True)
    if sys.platform=='darwin':
        subprocess.run(['osascript','-e','on run argv','-e','display notification (item 1 of argv) with title "GPU Watch" sound name "Glass"','-e','end run',msg],check=True)

def scan():
    found={}; issues=[]
    jobs=[('NVIDIA','5090',SOURCES['NVIDIA'])]
    jobs.extend((s,q,u+quote_plus(q)) for q in ['RTX 5090','RTX PRO 5000','RTX PRO 5500','RTX PRO 6000'] for s,u in SOURCES.items() if s!='NVIDIA')
    jobs.extend(('Studio',sku,url) for sku,url in PAGES.items())
    jobs.append(('Studio','Expercom',EXPER))
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(locale='en-US')
        page.set_default_timeout(6000)
        for site,q,url in jobs:
            try:
                response=page.goto(url,wait_until='domcontentloaded',timeout=30000)
                if not response or not response.ok: raise ValueError('HTTP '+str(response.status if response else 'error'))
                page.wait_for_timeout(4500)
                if site=='Micro Center':
                    opt=page.locator('select option').filter(has_text='Santa Clara').first
                    if opt.count():
                        select=opt.locator('..')
                        val=opt.get_attribute('value')
                        if val and select.input_value()!=val:
                            select.select_option(value=val,force=True)
                            page.wait_for_timeout(4000)
                rows=studio_extract(page,q) if site=='Studio' else extract(page,site)
                if not rows or all(r['status']=='unknown' or not r['usd'] for r in rows):
                    issues.append([site,q,'No verifiable results. Check page or store selection.',url])
                for row in rows: found[row['url']]=row
            except Exception as exc: issues.append([site,q,str(exc)[:180],url])
        browser.close()
    return sorted(found.values(),key=lambda r:(-r['gb'],r['usd'] or float('inf'))),issues

def main():
    rows,issues=scan()
    path=ROOT/'latest.json'
    prev=json.loads(path.read_text()) if path.exists() else {}
    old={r['url']:r['usd'] for r in prev.get('listings',[]) if match(r)}
    report=dict(checked=datetime.datetime.now().astimezone().isoformat(),limits=CONFIG,listings=rows,issues=issues)
    temp=ROOT/'latest.tmp'
    temp.write_text(json.dumps(report,indent=2))
    temp.replace(path)
    with (ROOT/'history.jsonl').open('a') as f: f.write(json.dumps(report)+'\n')
    for r in rows:
        if match(r) and r['usd']<old.get(r['url'],float('inf')):
            notify('%d GB • $%.2f • %s %s — see latest.json'%(r['gb'],r['usd'],r['site']+' '+r.get('sku',''),', '.join(r['stores'])))
    if issues and (not prev.get('issues') or not rows): notify(f'{len(issues)} checks inconclusive. See latest.json.')
    print(report['checked'],len(rows),'rows',len(issues),'issues',flush=True)
if __name__=='__main__': main()
