# GPU Watch

[Open GPU Watch](https://gpuwatch.attiladobi.com/) to compare Bay Area GPU and Mac Studio prices, stock and pickup locations. The dashboard ranks every model on each scan. Open any row to compare stores, pickup options and prices per GB. **Verified only** hides listings that failed any availability, fulfillment or price-limit check. A verified listing can still be too expensive to recommend.

The Mac mini checks retailers **every four hours** at midnight, 4 a.m., 8 a.m., noon, 4 p.m. and 8 p.m. Pacific. Scans and the website depend on the Mac being awake, online and signed in. GPU Watch never places orders.

## Compare prices

**Deal of the day** updates every four hours. It highlights the top verified GPU in the latest scan. Every qualifying model gets a green **Worth it** verdict. The RTX 5090 gets first priority at its target. RTX PRO cards follow in descending memory order, then by price. If no verified GPU meets its target, the dashboard shows the closest verified miss by percentage and the dollar gap. A scan with no verified GPUs has no winner.

**Best offers by model** shows one row per configuration. The cheapest verified offer takes precedence over cheaper unconfirmed listings. Prices above target get a **Not worth it** verdict even when stock is unknown. A promising price with incomplete checks needs confirmation. AMD is comparison only. Mac Studio uses a whole-system spending cap and stays out of the GPU ranking.

Open a row for store links and individual listings. [Max-Q](https://gpuwatch.attiladobi.com/#rtx-pro-6000-96-max-q) and [Workstation](https://gpuwatch.attiladobi.com/#rtx-pro-6000-96-workstation) have separate rows, as do different M5 Ultra GPU core counts. A **Check store** link is a manual lookup when a recent price is missing.

Listing and verification counts use direct listings from this scan. The GPU deal count covers distinct configurations. Store comparisons can also include dated observations. GPU Watch keeps these in `references` separately from `listings` in the scan JSON. A reference cannot trigger a notification, reset a previous alert or count as verified inventory.

- A current direct listing takes precedence over a reference for the same product URL. Last-seen retailer prices, including the initial December 22 page checks, expire after seven calendar days. A failed scan never renews their dates.
- [GPU Restock](https://www.gpurestock.com/coverage) supplies recent Amazon, B&H and Newegg price observations for selected RTX cards. Its quotes expire after 24 hours. [StockMaid](https://stockmaid.com/skus/6614151) provides a second check for the Founders Edition and PNY RTX 5090 at Best Buy. Only its current and previous UTC dates qualify for display.
- PNY is a board manufacturer. When a direct PNY offer is missing, **PNY via** identifies the seller of that board. NVIDIA Marketplace prices and Bay Area retail prices are separate. A marketplace price alone cannot verify local pickup.

### AMD for local inference

The AMD filter covers Radeon AI PRO R9700 and R9600 (32 GB), Radeon PRO W7800 (32 or 48 GB) and W7900 (48 GB). These are comparison-only, with no assumed purchase target. The dashboard shows listed prices and peak memory bandwidth, and each listing includes cost per GB. The workstation upgrade totals continue to cover NVIDIA cards only. Check the [AMD software support matrix](https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/native_linux/native_linux_compatibility.html) before planning a mixed-GPU workload. See AMD's [Radeon AI PRO](https://www.amd.com/en/products/graphics/workstations/radeon-ai-pro.html) and [professional GPU specifications](https://www.amd.com/en/products/specifications/professional-graphics.html) for the reference specifications.

## Install on a Mac

Use Git and Python 3.10 or later. The installer creates a virtual environment, installs Playwright and Chromium, runs the tests and starts a per-user LaunchAgent. The first scan runs immediately. Run these commands from a clone of this repository.

```sh
bash install.sh
tail -f watch.log
```

After the first scan, open `latest.html`. Click a product name to check current retailer inventory. Expand **Coverage notes** for blocked sites and ambiguous stock. An unavailable page leaves availability unknown.

For optional desktop banners, install Homebrew's `terminal-notifier` and grant it access to Notifications. If permission is off, scans and reports continue. A separate ChatGPT task, if configured, runs independently. The program does not use a ChatGPT or email account.

## Host the dashboard on macOS

Each scan writes a separate `latest.public.html` snapshot. Publishing is optional. To run the read-only local web service after installing the monitor, use the same virtual environment.

```sh
.venv/bin/python -m pip install -r requirements-web.txt
.venv/bin/python web_service.py install
curl -fsSI http://127.0.0.1:8767/
```

The service listens on loopback and serves only the public snapshot at `/` and `/index.html`. It returns HTTP 503 until the first snapshot is ready. Each new snapshot replaces the previous one atomically. If rendering fails, the last complete page stays available. The dashboard warns when a scan is over five hours old.

For public HTTPS, route a hostname through a reverse proxy such as Cloudflare Tunnel to `http://127.0.0.1:8767`. Keep tunnel credentials and DNS configuration outside the repository. The service excludes the local report, workstation settings, postal code, raw errors and history. Never serve the checkout as a directory.

## What qualifies

| Product | Configuration | Pre-tax limit |
| --- | --- | ---: |
| GeForce RTX 5090 | New standalone desktop, 32 GB | $4,000 |
| RTX PRO Blackwell | 5000 with 48 or 72 GB, 5500 with 84 GB, 6000 Workstation or Max-Q with 96 GB | $10,000 |
| Mac Studio M5 Ultra | 256 GB with 64 or 80 GPU cores, or 512 GB with 80 GPU cores, all with 8 TB storage | $25,000 |
| Mac Studio M7 Ultra | Watch for retail configurations with 8 TB storage | $25,000 |

Prices at the limit qualify. By default the report sorts by memory, then price. Above-limit and unverified prices appear separately. The monitor checks for a new item, exact configuration, positive stock evidence and eligible fulfillment. It suppresses repeated alerts, remembers offers through failed checks and resets availability after a confirmed sellout.

Change price limits in `settings.json`. To check explicit postal-code matches, add an ignored `settings.local.json` file with a five-digit string in the `postal_code` field. Without it, only confirmed pickup locations qualify. General US shipping claims do not establish delivery.

## Optional workstation comparison

For two matching graphics cards, add a `workstation` object to the ignored `settings.local.json`. Preserve any existing postal code. Set `card` to the model name and `gb_each` to the memory per card in GB. Optional fields `slot_layout` and `peak_gb_s` describe the installed slots and peak memory bandwidth per card. The local report compares replacing one card, replacing both, and keeping both if a third fits. Multi-GPU totals require software that can distribute the work.

The comparison ranks only verified offers. It uses pre-tax prices and a memory budget heuristic. It does not predict tokens per second or guarantee hardware compatibility.

| Tier | Rule | New or reduced offer |
| --- | --- | --- |
| Hot | RTX 5090 at or below [NVIDIA’s US launch price](https://investor.nvidia.com/news/press-release-details/2025/NVIDIA-Blackwell-GeForce-RTX-50-Series-Opens-New-World-of-AI-Computer-Graphics/) of $1,999 | First alert priority |
| 96 GB target | RTX PRO 6000 within the PRO limit | Alert |
| Consider | Smaller PRO cards within the same price per GB, sorted by cost per GB | Alert |
| Above MSRP | RTX 5090 over $1,999 through the configured maximum | Ordinary alert |
| Pass | PRO cards over the proportional target or with no memory gain over one existing card | Report only |

The default $10,000 PRO limit gives targets of $5,000 for 48 GB, $7,500 for 72 GB and $8,750 for 84 GB. Mac Studio configurations retain their own limits. The JSON history records the comparison under `value`.

Reference bandwidth comes from the manufacturers' specifications for [GeForce](https://www.nvidia.com/en-us/geforce/graphics-cards/50-series/), [RTX PRO 5000](https://www.nvidia.com/en-us/products/workstations/professional-desktop-gpus/rtx-pro-5000/), [5500](https://www.nvidia.com/en-us/products/workstations/professional-desktop-gpus/rtx-pro-5500/), [6000](https://www.nvidia.com/en-us/products/workstations/professional-desktop-gpus/rtx-pro-6000/), [Max-Q](https://www.nvidia.com/en-us/products/workstations/professional-desktop-gpus/rtx-pro-6000-max-q/) and [Mac Studio](https://www.apple.com/mac-studio/specs/). The report labels differing retailer figures separately.

## Retailer coverage

- Central Computers checks San Mateo, San Francisco, Sunnyvale, Santa Clara and East Bay. Micro Center requires positive Santa Clara stock.
- Apple and Expercom provide configuration prices. B&H and Expercom checks cover M5 Ultra SKUs Z1U500071, Z1U50009R and Z1U5000TM. A configuration price alone cannot trigger an alert.
- The monitor also checks Best Buy search and specific product pages, NVIDIA Marketplace, PNY, B&H, ASUS US, Tech-America and Amazon US. Amazon search prices are observations only. Chromium runs in a temporary profile for public pages. No personal browser cookies are used.
- Searches are limited to the pages and product variants supported by each adapter. Access restrictions, page changes and short restocks can result in missed offers. Confirm the full price and fulfillment before buying.

## Operating the monitor

| Command | Effect |
| --- | --- |
| `.venv/bin/python watch.py --no-notify` | Refresh the report without a banner |
| `.venv/bin/python -m unittest -v` | Run the parser, browser, policy and notification tests |
| `.venv/bin/python schedule.py four-hour` | Restore the default schedule every four hours from local midnight and run once |
| `.venv/bin/python schedule.py daily` | Switch the same job to 8 a.m. local time |
| `.venv/bin/python schedule.py fast` | Switch the same job to 15-minute checks |
| `.venv/bin/python schedule.py stop` | Unload the job and keep the history |
| `launchctl print gui/$(id -u)/local.blackwell.gpuwatch` | Inspect the current schedule and last exit code |
| `launchctl print gui/$(id -u)/local.blackwell.gpuwatch.web` | Check the dashboard service |
| `.venv/bin/python web_service.py stop` | Remove the dashboard service and keep the scanner running |

Local files include `latest.html`, `latest.public.html`, `latest.json`, `history.jsonl`, `observed.json`, `alerted.json`, `watch.log` and `errors.log`. They are excluded from Git. History grows by one line per scan. Stop both jobs before moving the checkout and reinstall them from the new path.
