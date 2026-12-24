"""Run a single read-only stock check. No accounts, carts or purchases."""
import argparse
import concurrent.futures
import datetime as dt
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
from urllib.request import Request, urlopen

from . import amazon, amd, apple, bestbuy, comparison, direct, nvidia, stockmaid, stores, tracker
from . import ebay, spark, studio_extra, workstation_extra
from .systems import is_system
from .config import CONFIG, ROOT, WORKSTATION
from .policy import classify, changes
from .value import rank

SOURCES = (stores, apple, nvidia, amazon, amd, bestbuy, direct, tracker, stockmaid,
           spark, studio_extra, workstation_extra, ebay)


def fetch(url):
    agent = "GPUWatch/1.0 (personal retail availability checker)"
    if url.startswith("https://buyaigear.com/api/v1/"):
        agent = "GPUWatch/1.0 (+https://github.com/attdobi/gpu-watch)"
    request = Request(url, headers={"User-Agent": agent})
    with urlopen(request, timeout=14) as response:
        if not response.url.startswith("https://"):
            raise ValueError("non-HTTPS response")
        body = response.read(10_000_001)
        if len(body) > 10_000_000:
            raise ValueError("oversized response")
        return body.decode("utf-8", "replace")


def collect():
    from watch import browser_scan
    rows, issues = [], []
    with concurrent.futures.ThreadPoolExecutor(len(SOURCES) + 1) as pool:
        jobs = {pool.submit(source.scan, fetch): source for source in SOURCES}
        browser = pool.submit(browser_scan)
        # Prefer the exact structured offer when a search page repeats its URL.
        for job in [browser, *jobs]:
            source = "retailer browser" if job is browser else jobs[job].__name__
            try:
                listings, errors = job.result()
                rows.extend(listings)
                issues.extend(errors)
                print(f"{source}  {len(listings)} listings, {len(errors)} notes", flush=True)
            except Exception as error:
                issues.append(f"{source}: {error}")
    # A third-party quote must never replace or contradict a direct stock check.
    direct_rows = classify(r for r in rows if not r.get("quote_source"))
    urls = {r["url"] for r in direct_rows}
    quotes = classify(r for r in rows if r.get("quote_source") and r["url"] not in urls)
    return direct_rows + quotes, sorted(issues)


def save(path, text):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def notification_status():
    binary = shutil.which("terminal-notifier") or "/opt/homebrew/bin/terminal-notifier"
    try:
        status = subprocess.run([binary, "-diagnose"], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.SubprocessError) as error:
        return None, f"Mac notifications unavailable ({error})."
    result = re.search(r"authorization[ \t]+(.+)", status.stdout + status.stderr)
    if not result or result[1].strip() not in ("authorized", "provisional"):
        return None, "Mac banners are off. Allow terminal-notifier in System Settings → Notifications for local alerts."
    return binary, ""


def notify(binary, deals, target):
    first = deals[0]
    tier = first.get("value", {}).get("tier")
    title = f"GPU Watch · {tier} · {first['model']}" if tier else "GPU Watch · " + first["model"]
    if is_system(first["model"]):
        title += f" · {first['gb']} GB / {first['storage']}"
    elif first["model"] == "RTX PRO 6000":
        title += " " + comparison.configuration(first)[2]
    if len(deals) > 1:
        title += f" +{len(deals) - 1}"
    line = f"${first['price']:,.2f} at {first['seller']} · {first['delivery']}"
    if first.get("apple_usd") and first["price"] < first["apple_usd"]:
        line += f" · ${first['apple_usd'] - first['price']:,.2f} below Apple"
    link = first["url"] if len(deals) == 1 else target.as_uri()
    subprocess.run([binary, "-title", title, "-message", line, "-group", "gpu-watch",
                    "-open", link], check=True, timeout=25)


def check(folder, alerts):
    from .public import render as public_report
    from .report import render
    history = folder / "alerted.json"
    previous = json.loads(history.read_text()) if history.exists() else {}
    rows, issues = collect()
    # Show current eBay listings only in the two HTML reports. Their shipping
    # estimates are not for our destination. Never rank or archive these rows.
    marketplace = [r for r in rows if r["seller"] == "eBay" and comparison.product_link(r)]
    rows = [r for r in rows if r["seller"] != "eBay"]
    offers = rank([row for row in rows if not row.get("quote_source")], WORKSTATION)
    seen = folder / "observed.json"
    observed = json.loads(seen.read_text()) if seen.exists() else {}
    updated = changes(offers, previous)
    pending = [r for r in offers if r["fresh"]]
    # Reports track observations independently of macOS banner authorization.
    snapshot = changes(offers, observed)
    if alerts:
        binary, message = notification_status()
        if message:
            issues.append(message)
            print(message, flush=True)
    timestamp = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    latest = folder / "latest.json"
    try:
        prior = json.loads(latest.read_text()) if latest.exists() else {}
        quotes = comparison.references(rows, prior, timestamp)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        issues.append(f"Could not reuse previous price references: {exc}")
        quotes = comparison.references(rows, {}, timestamp)
    data = dict(timestamp=timestamp, offers=offers, issues=issues, workstation=WORKSTATION,
                references=quotes, marketplace=marketplace)
    listings = []
    for row in offers:
        status = "unknown" if not row["stock_known"] else "available" if row["in_stock"] else "unavailable"
        locations = row["delivery"].removeprefix("Pickup in ").split(", ") if row["delivery"].startswith("Pickup in ") else []
        if row["delivery"] == "Santa Clara pickup":
            locations = ["Santa Clara"]
        listings.append(dict(row, site=row["seller"], usd=row["price"], status=status, stores=locations))
    record = dict(checked=timestamp, limits=CONFIG, listings=listings, issues=issues, references=quotes)
    report = folder / "latest.html"
    save(report, render(data))
    save(latest, json.dumps(record, indent=2, allow_nan=False))
    with (folder / "history.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, allow_nan=False) + "\n")
    save(seen, json.dumps(snapshot, indent=2))
    published = True
    try:
        save(folder / "latest.public.html", public_report(dict(record, marketplace=marketplace)))
    except Exception as error:
        # Keep serving the last complete page. A rendering error must not suppress alerts.
        print(f"Public snapshot failed: {error}", file=sys.stderr)
        published = False
    deals = [r for r in offers if r["fresh"]]
    print(f"{timestamp}  {len(offers)} matched listings, {len(deals)} new or reduced")
    for row in deals:
        tier = row.get("value", {}).get("tier", "")
        print(f"{row['model']}  {tier}  ${row['price']:,.2f}  {row['seller']}  {row['delivery']}\n{row['url']}")
    print(report, flush=True)
    if not offers and issues:
        print("No verified product data. Check source errors in the report.", file=sys.stderr)
        return 2
    if alerts and binary:
        if pending:
            try:
                notify(binary, pending, report)
            except (OSError, subprocess.SubprocessError) as error:
                print(f"Notification failed. Will retry next run. {error}", file=sys.stderr)
                return 3
        save(history, json.dumps(updated, indent=2))
    return 0 if published else 4


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-notify", action="store_true", help="Save only the report and price history")
    args = parser.parse_args()
    os.umask(0o077)
    with (ROOT / "run.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("A check is already running.")
            return 1
        return check(ROOT, not args.no_notify)


if __name__ == "__main__":
    sys.exit(main())
