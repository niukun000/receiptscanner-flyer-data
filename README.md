# ReceiptScanner flyer data

Public, read-only Costco Ontario warehouse offer data consumed by the
ReceiptScanner app over HTTPS. Contains only publicly-advertised sale
prices and item numbers — no personal data.

Served via GitHub Pages at:
https://niukun000.github.io/receiptscanner-flyer-data/flyer-ON-2026-12-07.json

`schemaVersion` in each file must match what the app expects; bump it on
any breaking format change.

## Update convention

The app always fetches the **stable** filename below, never a dated one:

```
https://niukun000.github.io/receiptscanner-flyer-data/flyer-ON-current.json
```

To publish a new flyer period: overwrite `flyer-ON-current.json` with the
new offers (keep a dated copy alongside for your own history if you like),
commit, push. GitHub Pages serves the new content within a minute or two.
