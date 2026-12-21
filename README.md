# ReceiptScanner flyer data

Public, read-only Costco Canada regional warehouse offer data consumed by
the ReceiptScanner / PockeyBack app over HTTPS. Contains only
publicly-advertised sale prices and item numbers — no personal data.

`schemaVersion` in each file must match what the app expects; bump it on
any breaking format change.

## Regional feeds (stable URLs)

The app always fetches the **stable** regional filenames below, never dated ones:

- Ontario (`ON`): `https://niukun000.github.io/receiptscanner-flyer-data/flyer-ON-current.json`
- Western Canada (`WEST` — BC, AB, SK, MB): `https://niukun000.github.io/receiptscanner-flyer-data/flyer-WEST-current.json`
- Quebec (`QC`): `https://niukun000.github.io/receiptscanner-flyer-data/flyer-QC-current.json`
- Atlantic Canada (`ATL` — NB, NS, NL, PE): `https://niukun000.github.io/receiptscanner-flyer-data/flyer-ATL-current.json`

## [Flyer archive](flyer/)

Each date folder holds the regional snapshots for that promotion period. For example, [December 21, 2026](flyer/2026-12-21/) contains four JSON files. The workflow creates each new folder automatically and keeps the current feeds at the stable URLs above.

## Recurring warehouse sync

At 12:17 AM, 6:17 AM, 12:17 PM and 6:17 PM Central time (America/Winnipeg), GitHub Actions checks [Costco Canada](https://www.costco.ca/o/-/coupons). Publishing uses only active warehouse cards with explicit province mappings. Every province in a feed must have the same regular price and savings. Savings must match the advertised discount. Cards without regional evidence and variable-weight items are logged and omitted. Online-only and delivery prices are excluded. Eco-fee cards carry discount facts only. All other sale prices are regular price minus savings, in integer cents.

Offer dates are individual. The dated copy uses the latest active promotion start date. A failed fetch, malformed table, contradictory amount, missing region, or drop of more than half the previous offer count stops publication. Unchanged results do not create a commit.

The optional CHECK_SMARTCANUCKS repository variable enables a diagnostic edition check only. SmartCanucks cannot block publication or supply unverified prices. The original two-source OCR scripts remain available for historical comparisons.

```sh
python3 -m unittest discover -s scripts/tests -v
python3 scripts/costco.py --output /tmp/new-costco-snapshot
```

### GitHub Actions

The read-only job fetches Costco Canada and stages complete snapshots. Only scheduled runs or manual runs with dry_run=false may publish. The separate Ubuntu job revalidates the JSON, pushes one fast-forward commit and requests a Pages rebuild if needed. It checks all four served JSON files against the checkout. GitHub Pages must publish from main at the root. No personal access token or custom secret is required. The built-in token has Contents and Pages write permissions only during publication. A concurrent change to main rejects the push.

```sh
gh workflow run update-costco-flyers.yml --ref main -f dry_run=true
gh run list --workflow update-costco-flyers.yml --limit 3
```

To pause, disable the workflow in Actions. For rollback revert the data commit as a unit after pausing.

### Local fallback for a hosted-runner 403

Run `bash scripts/local-sync.sh` from this checkout on your Mac. Do not bypass a denied robots policy. For a recurring local staging job run the following from the repository root. This job stages verified files only and logs the directory. Do not enable it alongside an active hosted schedule.

```sh
mkdir -p "$HOME/Library/LaunchAgents"
plist="$HOME/Library/LaunchAgents/ca.pockeyback.flyers.plist"
cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>Label</key><string>ca.pockeyback.flyers</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$PWD/scripts/local-sync.sh</string></array>
<key>StartInterval</key><integer>21600</integer>
<key>RunAtLoad</key><true/>
<key>StandardOutPath</key><string>$HOME/Library/Logs/pockey-flyers.log</string>
<key>StandardErrorPath</key><string>$HOME/Library/Logs/pockey-flyers-errors.log</string>
</dict></plist>
EOF
plutil -lint "$plist" && launchctl bootstrap "gui/$(id -u)" "$plist"
# Disable with launchctl bootout "gui/$(id -u)" "$plist"
```

### Local PockeyBack integration check

After building the private ReceiptParsing package on your Mac, set B to its debug products directory. Compile the diagnostic against the app's own module. Keep the private library local.

```sh
swiftc -I "$B" -L "$B" -lReceiptParsing scripts/checkSavings.swift -o /tmp/checkSavings
/tmp/checkSavings /path/to/verified/flyer-*-current.json
```

For historical diagnostics, `python3 scripts/replay.py CAPTURE_DIR NEW_OUTPUT_DIR 2026-12-07` reads temporary Vision results and writes incomplete samples and flags outside the checkout. These samples are never publication inputs.
