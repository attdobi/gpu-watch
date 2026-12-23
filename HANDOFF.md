# GPU Watch | Sashimoto Mac mini

## Start here

Continue this project on the paired Mac mini. The user wants a private, independent GitHub repository named gpu-watch and working local monitoring. Keep RUSH and GPM untouched. No purchases or automatic checkout.

As of December 22, 2026, the package includes the source, tests, Git history and a macOS installer. The cloud session could not reach the Mac. Local installation, live checks, notification delivery and GitHub publication remain unconfirmed. A separate ChatGPT task named “M7 Ultra and GPU alerts” is active daily at 8 AM Pacific. Keep it active and do not create another cloud task.

## Install and verify

1. Run `hostname`, `sw_vers`, `pwd` and `git status` as applicable. Confirm this is the intended Mac before changing anything. If this file arrived alone, locate gpu-watch.zip in Downloads or iCloud Drive, or request the archive from the user. Extract it into a temporary folder. Inspect setup.sh and install.sh.
2. Use ~/Projects/gpu-watch on internal storage. For a fresh install, run `bash setup.sh` in the extracted directory with gpu-watch.bundle. It clones the bundled history, removes the temporary origin and runs install.sh. Requires Git and Python 3.10+. If the intended directory already exists, inspect it first. Preserve local changes. For an empty project folder clone the bundle into it, remove only the bundle origin and run `bash install.sh` there. For an existing checkout use its documented install path. Never overwrite an existing repo.
3. In the installed project run `.venv/bin/python -m unittest -v`. Seven tests passed in Linux and the macOS browser test remains pending. Check the installed job with `launchctl print gui/$(id -u)/local.blackwell.gpuwatch`. Confirm the test notification arrived with the user. The installer starts an immediate scan and schedules daily checks at 8 AM local time. Leave the optional 15-minute mode off unless requested.
4. Review latest.json, watch.log, errors.log and history.jsonl after the initial scan. Compare each retailer's results with live pages. Fix and retest price, stock, location and configuration parsing where needed. Report blocked or ambiguous checks as unknown. Do not count an empty result as confirmed absence. Confirm no duplicate local job. Local notifications may overlap with the independent cloud alerts.
5. Check `git remote -v` and `gh auth status`. Verify the intended personal account and check for an existing gpu-watch repository. If absent and authenticated, use `gh repo create gpu-watch --private --source=. --remote=origin --push` from the installed checkout. If one exists, inspect history and privacy before linking it. Never force push. Keep credentials, logs, reports and the virtual environment out of Git. Verify HANDOFF.md exists on the remote default branch and report the private URL and commit.
6. Report completed steps, tests, live coverage by retailer, outstanding errors and next scheduled run. Distinguish local results from cloud task status.

## Watchlist and priorities

Prefer waiting for M7 Ultra. The user runs local models for privacy and has dual 24 GB RTX 3090s. Rank higher memory first. Compare price and memory bandwidth when available. All limits are inclusive USD before tax. Record above-limit listings without deal alerts.

| Target | Required configuration | Limit |
|---|---|---:|
| GeForce RTX 5090 | Any brand, new standalone desktop, 32 GB | $4,000 |
| RTX PRO Blackwell | 5000 48/72 GB, 5500 84 GB, 6000 Workstation or Max-Q 96 GB | $10,000 |
| M5 Ultra Mac Studio | 8 TB SSD, 256 GB 64/80 GPU cores or 512 GB 80 GPU cores | $25,000 |
| M7 Ultra Mac Studio | Prefer 768 GB or more and 8 TB SSD. Watch 1.5 TB retail availability | $25,000 |

The local script checks GPU listings from Central Computers, Micro Center, Best Buy, B&H and NVIDIA direct (5090 FE). Central branches are San Mateo, Newark/East Bay, Sunnyvale, Santa Clara and San Francisco. Require explicit Santa Clara stock for Micro Center. The Mac parser checks B&H and Expercom for Z1U500071, Z1U50009R and Z1U5000TM. Distinguish preorder and savings labels from available offers and actual prices.

The separate cloud task covers M7 reporting, Apple and Amazon US as well. These are not implemented as local adapters. Treat M7 timing, bandwidth and memory claims as speculative until Apple confirms them. Add exact M7 configurations once announced. Avoid repeated alerts for unchanged offers.
