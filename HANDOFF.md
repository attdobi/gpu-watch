# GPU Watch handoff

Updated December 22, 2026. The project is installed on macOS. The release destination is [attdobi/gpu-watch](https://github.com/attdobi/gpu-watch), branch `main`. The latest request authorizes public visibility for this project. Keep personal settings, archives, runtime reports and logs outside version control.

## Code and history

The original ZIP contains a complete four-commit Git bundle ending at `56ddbba`. Its tracked files matched the extracted sources. The installed checkout preserves those commits. Revision `a11c026` integrates the Mac work, followed by this handoff update. Use `git log -1 --oneline` and `git ls-remote origin refs/heads/main` for the latest exact revision.

- `watch.py` and `studio.py` retain the browser checks and reject ambiguous prices. The `gpuwatch` package adds retailer-specific checks, hardware filters, separate observation and notification histories and an HTML report.
- `install.sh` and `schedule.py` manage a single per-user job. The earlier trial job was unloaded. The 15-minute mode is off.
- `settings.json` preserves the original inclusive price limits. `.gitignore` excludes the optional local delivery settings and scan output. The [README](README.md) covers installation, operation, coverage and the full watchlist.
- `tests/` complements the two original test files. All 35 tests passed on macOS, including the Chromium fixture, price limits, repeat suppression, missing stock, notification recovery and the daily schedule.

## Live verification

The installed job `local.blackwell.gpuwatch` runs `watch.py` with the project's virtual environment at 8 a.m. local time while the user is logged in. Two launchd runs completed. The second exited with code 0 and suppressed the unchanged qualifying offer. The first scheduled morning run is due December 23 at 8 a.m. Pacific. A separate cloud check remains enabled and independent.

The December 22 afternoon scan recorded 36 listings. Central Computers showed one qualifying RTX PRO 5000 48 GB listing with Bay Area pickup. This was a point-in-time observation. Apple returned configuration prices without verified stock. Expercom showed unavailable configurations. ASUS and Tech-America returned product data without a qualifying offer. Amazon US, B&H, Best Buy, Micro Center and NVIDIA returned errors or timed out on the last check. Treat these as unknown. The report contains per-source notes.

## Remaining checks

- macOS denied local notification authorization for terminal-notifier. Reports still run. Banner delivery requires permission under System Settings → Notifications. The separate cloud task has its own delivery settings.
- Confirm the next scheduled run in `watch.log` and `history.jsonl`. Review any errors in `errors.log` and expand coverage notes in `latest.html`. A blocked page cannot establish absence of stock.
- Keep M7 Ultra news separate from verified retail inventory. Add exact product identifiers as they become available. No purchases or automated checkout.
