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
