# Bay Area GPU Watch

Requires macOS, Git and Python 3.10+. From the extracted project in Terminal run
`bash setup.sh`. This clones the included Git bundle to ~/Projects/gpu-watch,
installs Playwright and Chromium in your account, runs tests and loads a user LaunchAgent.
No GitHub account is needed. Allow notifications for Script Editor if prompted.
The agent runs immediately and at 8 AM local time while logged in. Wake the Mac
for time-sensitive checks. Even faster polling can miss short drops.

In ~/Projects/gpu-watch, use these commands after installation.

- Check results after a few minutes with `open -a TextEdit latest.json`. Inspect issues
  and URLs on first use. Logs are watch.log and errors.log. History is appended
  to history.jsonl. These local files may be deleted when the job is stopped.
- Change max_usd (5090) or pro_max_usd (PRO cards) in settings.json to adjust the inclusive pre-tax threshold.
- Run every 15 minutes with `.venv/bin/python schedule.py fast`.
- Restore daily checks with `.venv/bin/python schedule.py daily`.
- Unload and remove the agent with `.venv/bin/python schedule.py stop`.
- To publish your fresh local repo privately with authenticated GitHub CLI, run
  `gh repo create gpu-watch --private --source=. --remote=origin --push`.

## Coverage and limitations

Checks public first-page search results at Best Buy, B&H, Central Computers
and Micro Center, plus NVIDIA's 5090 FE page. Targets RTX 5090 (any brand)
and Blackwell RTX PRO 5000 (48/72 GB), 5500 (84 GB), 6000 (96 GB).
PRO titles need an explicit compatible capacity and Blackwell or GDDR7.
Results are sorted by descending memory then ascending price. Only newly seen
available offers up to $4,000 for 5090 or $10,000 for RTX PRO or price drops under that limit trigger price alerts.
Alerts are local to the Mac. No automatic purchases or account credentials.

Central Computers searches across San Mateo, Sunnyvale, Santa Clara, San Francisco
and East Bay (Newark). Named branches require visible or embedded positive counts.
An empty stores list means location unconfirmed. Micro Center attempts to select
Santa Clara via a standard store selector and requires Santa Clara stock text.
Check the store directly if selection fails. An unresolved page is not proof of no stock.
The monitor reports issues when a query has no usable results. Retailer changes, regional
filters, bot checks and search ranking can hide stock. Prices use Our Price when present, otherwise the lowest matching
four- or five-digit dollar value on a result card. Verify condition, seller, full
price and pickup availability before purchasing. Third-party offers may appear.

## Mac Studio
The independent studio_max_usd setting is $25,000 before tax. Checks B&H product pages and
Expercom price-list rows for M5 Ultra 8 TB machines Z1U500071 (256 GB, 64 GPU cores),
Z1U50009R (256 GB, 80 cores), and Z1U5000TM (512 GB, 80 cores).
Explicit stock required. Preorders and coming-soon offers do not alert.
The Studio parser expects five-digit USD prices. Inspect latest.json for unresolved pages.
If you already installed an older version, stop it, then copy watch.py, studio.py and
settings.json into the project (preserve any custom thresholds) and run bash install.sh there.
