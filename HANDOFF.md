# GPU Watch handoff

Updated December 22, 2026. GPU Watch is installed on macOS. The public repository is [attdobi/gpu-watch](https://github.com/attdobi/gpu-watch), branch `main`. Keep personal settings, archives, runtime reports and logs outside version control.

## Code and history

The original ZIP contains a complete four-commit Git bundle ending at `56ddbba`. Its tracked files matched the extracted sources. The installed checkout preserves those commits. Revision `a11c026` integrates the Mac work and `d5c0e07` adds optional workstation comparisons. Use `git log -1 --oneline` and `git ls-remote origin refs/heads/main` to compare local and remote revisions before updating.

- `watch.py` and `studio.py` retain the browser checks and reject ambiguous prices. The `gpuwatch` package adds retailer-specific checks, hardware filters, separate observation and notification histories and an HTML report.
- `install.sh` and `schedule.py` manage a single per-user job. The earlier trial job was unloaded. The 15-minute mode is off.
- `settings.json` preserves the original inclusive price limits. `.gitignore` excludes the optional local delivery settings and scan output. The [README](README.md) covers installation, operation, coverage and the full watchlist.
- The first 35 tests passed on macOS, including Chromium. After adding more tests, 49 of 50 passed in a restricted shell. macOS blocked Chromium startup in that shell. The installed LaunchAgent ran Chromium successfully during the live checks.
- The retailer tests cover zero units in Santa Clara, misleading discounts and monthly payments, conflicting Mac specifications, duplicate Expercom variants and missing SKUs. Memory bandwidth from Central Computers is recorded separately from the reference specifications.

## Live verification

The installed job `local.blackwell.gpuwatch` runs `watch.py` with the project's virtual environment at 8 a.m. local time while the user is logged in. Repeated launchd checks exited with code 0 and suppressed the unchanged offer. The first scheduled morning run is due December 23 at 8 a.m. Pacific. A separate cloud check remains enabled and independent.

The December 22 afternoon scan recorded 34 distinct listings after merging duplicate Expercom URLs. One Central Computers RTX PRO 5000 48 GB offer passed the stock and price checks. The optional workstation comparison rated it Pass, so it remains visible without a new alert. Apple returned three configuration prices without verified stock. Expercom showed two unavailable configurations and no verified price-list row for Z1U5000TM. ASUS and Tech-America returned product data without a qualifying offer. Amazon US, B&H, Best Buy, Micro Center and NVIDIA returned errors or timed out on the local check. Treat those results as unknown.

Local notifications are enabled for terminal-notifier. A live alert was received and the repeat scan suppressed it. The independent cloud check has its own delivery settings.

## Remaining checks

- Confirm the next scheduled run in `watch.log` and `history.jsonl`. Review any errors in `errors.log` and expand coverage notes in `latest.html`. A blocked page cannot establish absence of stock.
- Keep M7 Ultra news separate from verified retail inventory. Add exact product identifiers as they become available. No purchases or automated checkout.
