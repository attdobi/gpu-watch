# GPU Watch handoff

Updated December 24, 2026. [GPU Watch](https://gpuwatch.attiladobi.com/) runs on a Mac mini. The public repository is [attdobi/gpu-watch](https://github.com/attdobi/gpu-watch), branch `main`. Keep personal settings, archives, runtime reports and logs outside version control.

## System and workstation alerts

The December 24 expansion runs in the same scanner and uses the same web service. The public board now includes Mac Studio 128 GB and 512 GB SSD variants, DGX Spark and related 128 GB GB10 desktops, and the 48 GB RTX 6000 Ada and RTX A6000. The original 8 TB M5 Ultra and M7 Ultra rules are unchanged. See [qualification rules](README.md#what-qualifies) for the thresholds.

- `gpuwatch/systems.py` matches complete systems and sets the target from the exact configuration. A current Mac needs a matching Apple price for the new discount checks. The original prices for retired M4 Max and M3 Ultra configurations are documented separately.
- `gpuwatch/studio_extra.py`, `gpuwatch/spark.py` and `gpuwatch/workstation_extra.py` supply additional retailer checks. Keep configuration prices, dated references and unknown shipping separate from offers with verified fulfillment.
- `gpuwatch/ebay.py` reads current eBay listings through BuyAIGear. Only the rendered reports contain eBay tiles. Never send the scanner to affiliate URLs, keep these listings out of JSON history and verify shipping directly before calling one a deal. The independent daily check also searches eBay.
- Verify the [DGX Spark](https://gpuwatch.attiladobi.com/#nvidia-dgx-spark-128-4tb), [128 GB Mac Studio](https://gpuwatch.attiladobi.com/#mac-studio-m5-max-128-40-512gb) and [Max-Q](https://gpuwatch.attiladobi.com/#rtx-pro-6000-96-max-q) links and the three corresponding filters. A store error or a price without stock evidence is inconclusive.

## Updating the Mac mini

The dashboard ranks each configuration on every scan. The public site needs a fresh snapshot after a code update. From the installed GPU Watch directory on macOS, check the branch and any pending edits before updating. Keep local changes, settings and history intact.

```sh
git status --short --branch
git pull --ff-only origin main &&
  .venv/bin/python -m unittest -q &&
  .venv/bin/python watch.py --no-notify
```

The server reads the new snapshot on its next request. No service restart or scheduling change is needed. Confirm **Deal of the day** and **Best offers by model** appear at the public root. Open the [Max-Q link](https://gpuwatch.attiladobi.com/#rtx-pro-6000-96-max-q) and confirm it expands the 96 GB Max-Q row. If Git reports conflicting changes, reconcile those before running the scan.

## Code and history

The original ZIP contains a complete four-commit Git bundle ending at `56ddbba`. Its tracked files matched the extracted sources. The installed checkout preserves those commits. Revision `a11c026` integrates the Mac work and `d5c0e07` adds optional workstation comparisons. Use `git log -1 --oneline` and `git ls-remote origin refs/heads/main` to compare local and remote revisions before updating.

- `watch.py` and `studio.py` retain the browser checks and reject ambiguous prices. The `gpuwatch` package adds retailer-specific checks, hardware filters, separate observation and notification histories and an HTML report.
- `install.sh` and `schedule.py` manage one scanner. The four-hour schedule replaces the daily schedule. The alternate modes reuse the same job.
- `gpuwatch/public.py` renders a separate public snapshot from retail fields and allowlisted product links. The public dashboard applies the price targets without publishing the workstation comparison or raw scan records.
- `web_service.py` manages a separate per-user web service. It uses Waitress and reads the current snapshot on each request. The [setup guide](README.md#host-the-dashboard-on-macos) covers installation and the loopback address.
- `settings.json` preserves the original inclusive price limits. `.gitignore` excludes the optional local delivery settings and scan output. The [README](README.md) covers installation, operation, coverage and the full watchlist.
- Run `.venv/bin/python -m unittest -q` to check the scanner, Chromium integration, scheduling, publication and web service.
- The retailer tests cover zero units in Santa Clara, misleading discounts and monthly payments, conflicting Mac specifications, duplicate Expercom variants and missing SKUs. Memory bandwidth from Central Computers is recorded separately from the reference specifications.
- Expandable model rows compare Apple Store, Amazon, B&H Photo, Best Buy, NVIDIA Marketplace, PNY boards and local retailers by configuration. `gpuwatch/comparison.py` separates dated prices from current listings and retains the original observation dates. `gpuwatch/tracker.py` and `gpuwatch/stockmaid.py` provide supplemental checks. Best Buy's two 5090 SKUs were matched separately, including a page that also listed another retailer.
- AMD Radeon cards appear in the price comparison and the watchlist without a buy target or alerts. Exact Tech-America SKUs, Central Computers and retailer searches cover the initial models. The [README](README.md#compare-prices) describes how prices expire and which cards are tracked.

## Live verification

The installed job `local.blackwell.gpuwatch` runs `watch.py` at midnight, 4 a.m., 8 a.m., noon, 4 p.m. and 8 p.m. Pacific. The immediate launchd check finished at 5:11 p.m. Pacific on December 22 with exit code 0. The independent cloud check remains daily.

Cloudflare Tunnel forwards the public hostname to `local.blackwell.gpuwatch.web` on loopback. Chrome loaded the live site over HTTPS and the response matched `latest.public.html`. Both LaunchAgents depend on an active login session and an awake Mac. Updating `main` alone does not redeploy the Mac. After pulling a change to the web server, rerun `.venv/bin/python web_service.py install`. Template and scanner changes take effect on the next scan.

The December 22 afternoon scan recorded 34 distinct listings after merging duplicate Expercom URLs. One Central Computers RTX PRO 5000 48 GB offer passed the stock and price checks. The optional workstation comparison rated it Pass, so it remains visible without a new alert. Apple returned three configuration prices without verified stock. Expercom showed two unavailable configurations and no verified price-list row for Z1U5000TM. ASUS and Tech-America returned product data without a qualifying offer. Amazon US, B&H, Best Buy, Micro Center and NVIDIA returned errors or timed out on the local check. Treat those results as unknown.

Local notifications are enabled for terminal-notifier. A live alert was received and the repeat scan suppressed it. The independent cloud check has its own delivery settings.

## Remaining checks

- For an overdue scan, compare the website timestamp to `watch.log` and `history.jsonl`. Review `errors.log` and expand coverage notes in `latest.html`. A blocked page cannot establish absence of stock.
- Keep M7 Ultra news separate from verified retail inventory. Add exact product identifiers as they become available. No purchases or automated checkout.
