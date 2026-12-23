# GPU Watch

GPU Watch checks public GPU and Mac Studio listings on macOS and saves a local report with prices, store links and pickup locations. It never places orders. Its daily check runs at **8 a.m. local time** while the user is logged in.

## Install on a Mac

Use Git and Python 3.10 or later. The installer creates a virtual environment, installs Playwright and Chromium, runs the tests and starts a per-user LaunchAgent. The first scan runs immediately. Run these commands from a clone of this repository.

```sh
bash install.sh
tail -f watch.log
```

After the first scan, open `latest.html`. Click a product name to check current retailer inventory. Expand **Coverage notes** for blocked sites and ambiguous stock. An unavailable page leaves availability unknown.

For optional desktop banners, install Homebrew's `terminal-notifier` and grant it access to Notifications. If permission is off, scans and reports continue. A separate ChatGPT task, if configured, runs independently. The program does not use a ChatGPT or email account.

## What qualifies

| Product | Configuration | Pre-tax limit |
| --- | --- | ---: |
| GeForce RTX 5090 | New standalone desktop, 32 GB | $4,000 |
| RTX PRO Blackwell | 5000 with 48 or 72 GB, 5500 with 84 GB, 6000 Workstation or Max-Q with 96 GB | $10,000 |
| Mac Studio M5 Ultra | 256 GB with 64 or 80 GPU cores, or 512 GB with 80 GPU cores, all with 8 TB storage | $25,000 |
| Mac Studio M7 Ultra | Watch for retail configurations with 8 TB storage | $25,000 |

Prices at the limit qualify. The report ranks qualifying listings by memory, then by price. Above-limit and unverified prices appear separately. The monitor checks for a new item, exact configuration, positive stock evidence and eligible fulfillment. It suppresses repeated alerts, remembers offers through failed checks and resets availability after a confirmed sellout.

Change price limits in `settings.json`. To check explicit postal-code matches, add an ignored `settings.local.json` file with a five-digit string in the `postal_code` field. Without it, only confirmed pickup locations qualify. General US shipping claims do not establish delivery.

## Retailer coverage

- Central Computers checks San Mateo, San Francisco, Sunnyvale, Santa Clara and East Bay. Micro Center requires positive Santa Clara stock.
- Apple and Expercom provide configuration prices. B&H and Expercom checks cover M5 Ultra SKUs Z1U500071, Z1U50009R and Z1U5000TM. A configuration price alone cannot trigger an alert.
- The monitor also checks Best Buy, NVIDIA, B&H, ASUS US, Tech-America and Amazon US. Amazon search prices are observations only. Chromium runs in a temporary profile for public pages. No personal browser cookies are used.
- Searches are limited to the pages and product variants supported by each adapter. Access restrictions, page changes and short restocks can result in missed offers. Confirm the full price and fulfillment before buying.

## Operating the monitor

| Command | Effect |
| --- | --- |
| `.venv/bin/python watch.py --no-notify` | Refresh the report without a banner |
| `.venv/bin/python -m unittest -v` | Run the parser, browser, policy and notification tests |
| `.venv/bin/python schedule.py daily` | Install or restore the 8 a.m. job and run once |
| `.venv/bin/python schedule.py fast` | Switch the same job to 15-minute checks |
| `.venv/bin/python schedule.py stop` | Unload the job and keep the history |
| `launchctl print gui/$(id -u)/local.blackwell.gpuwatch` | Inspect the current schedule and last exit code |

Local files include `latest.html`, `latest.json`, `history.jsonl`, `observed.json`, `alerted.json`, `watch.log` and `errors.log`. They are excluded from Git. History grows by one line per scan. Stop the job before moving the checkout and reinstall it from the new path.
