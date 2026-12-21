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
- Atlantic Canada (`ATL` — NB, NS, NL): `https://niukun000.github.io/receiptscanner-flyer-data/flyer-ATL-current.json`

## Update convention

To publish a new flyer period: overwrite the `flyer-<REGION>-current.json`
files with the new offers (keep dated copies alongside for your own history
if you like), commit, and push. GitHub Pages serves the updated JSON within
a minute or two.

## Recurring warehouse sync

This replaces the manual update procedure once deployed. The workflow checks both sources at 03, 09, 15 and 21 UTC. GitHub Actions can delay runs. A manual run defaults to dry run. An unchanged source and matching feeds generate no commit. For failures, enable GitHub Actions failure notifications for this repository and inspect the REVIEW lines.

The agent reads Costco Canada's public coupon cards and the SmartCanucks regional warehouse pages. It does not infer Quebec coverage from a national list. Dates and discounts must agree, every official candidate needs regional evidence, and unresolved pages, layouts, unsupported terms, expired or overlapping editions, rate limits and WAF responses block the batch. It cannot publish from just one source. Run on a Mac with Xcode and Python 3.11+.

```sh
python3 -m unittest discover -s scripts/tests -v
bash scripts/local-sync.sh
```

The script checks robots policies, waits at least 1.1 seconds between requests, and deletes its temporary images on exit. No source images belong in Git. Check source reuse rights before publication. The manifest records hashes and edition metadata separately from the four v1 documents. Exact item numbers are strings. A discount by itself is a discount fact in Savings. A sale price enables an estimated saving. Variable-weight items cannot match. No personal or receipt data goes into the public repository.

### GitHub Actions

The read-only job fetches both sources and stages complete snapshots. Only scheduled runs or manual runs with dry_run=false may publish. The separate Ubuntu job revalidates the JSON, pushes one fast-forward commit and requests a Pages rebuild if needed. It checks all four served JSON files against the checkout. GitHub Pages must publish from main at the root. No personal access token or custom secret is required. The built-in token has Contents and Pages write permissions only during publication. A concurrent change to main rejects the push.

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
