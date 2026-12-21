"""Publish the subset with explicit, consistent Canadian warehouse pricing."""
import argparse
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from feed import coupon_cards, money, official_index, skus, validate
from source import COUPONS, Client, check
from sync import MANIFEST, ROOT, digest, document, stage

PROVINCES = {
    'WEST': {'ab', 'bc', 'mb', 'sk'},
    'ON': {'on'},
    'QC': {'qc'},
    'ATL': {'nb', 'nl', 'ns', 'pe'},
}


def price_table(card):
    lines = card['priceTable']['price_line_items']
    check(isinstance(lines, list), 'Invalid price table')
    if not lines:
        return None
    table = {}
    for line in lines:
        label = line['line_item_label']
        check(label in ('in_warehouse', 'instant_savings', 'eco_fee') and label not in table,
              'Unexpected price line for ' + card['itemNumber'])
        amounts = table[label] = {}
        for mapping in line['location_amount_mapping']:
            value = money(mapping['amount'])
            for code in mapping['location']:
                check(code not in amounts, 'Duplicate province for ' + card['itemNumber'])
                amounts[code] = value
    check('in_warehouse' in table and 'instant_savings' in table, 'Partial price table')
    return table


def priced_offer(row, table, provinces):
    if not table or row.get('variableWeight'):
        return None
    regular = table['in_warehouse']
    savings = table['instant_savings']
    if not provinces <= regular.keys() or not provinces <= savings.keys():
        return None
    amounts = {(regular[p], savings[p]) for p in provinces}
    if len(amounts) != 1:
        return None
    price, discount = amounts.pop()
    check(0 < discount <= price and discount == row.get('discountCents'),
          'Conflicting savings for ' + row['itemNumbers'][0])
    # Never estimate a final price when the card lists an environmental fee.
    if 'eco_fee' in table:
        return dict(row)
    return dict(row, regularPriceCents=price, salePriceCents=price-discount)


def regional_rows(html, day):
    cards = coupon_cards(html)
    index = official_index(cards)
    rows = {r: [] for r in PROVINCES}
    candidates = 0
    for card in cards:
        if card['applicability'] == 'online_only' or card['pricesOffCSObject'][0]['append_text'] == 'DELIVERED':
            continue
        row = index[skus(card['itemNumber'])[0]]
        if not row['validFrom'] <= day <= row['validTo']:
            print('Outside active dates', card['itemNumber'])
            continue
        candidates += 1
        table = price_table(card)
        omitted = []
        for region, provinces in PROVINCES.items():
            offer = priced_offer(row, table, provinces)
            if offer is None:
                omitted.append(region)
            else:
                rows[region].append(offer)
        if omitted:
            print('REVIEW', card['itemNumber'], 'no uniform warehouse price or variable weight', *omitted)
    for region, offers in rows.items():
        check(offers, 'No active verified offers for ' + region)
        offers.sort(key=lambda o: (o['validFrom'], o['itemNumbers'][0]))
        print(region, len(offers), 'of', candidates, 'verified,',
              sum('salePriceCents' not in o for o in offers), 'discount only')
    return rows


def prepare(html, folder, now, root=ROOT):
    day = now.astimezone(ZoneInfo('America/Toronto')).date().isoformat()
    rows = regional_rows(html, day)
    timestamp = now.astimezone(dt.timezone.utc).isoformat(timespec='seconds')
    docs, regions = {}, {}
    for region, offers in rows.items():
        current = json.loads((root / f'flyer-{region}-current.json').read_text())
        validate(current, region)
        previous = current['offers']
        latest = max(o['validFrom'] for o in offers)
        check(max(o['validTo'] for o in offers) >= max(o['validFrom'] for o in previous),
              'Stale Costco snapshot')
        check(len(offers)*2 >= len(previous), 'Unexpected loss of more than half the offers')
        docs[region] = document(region, offers, timestamp)
        regions[region] = dict(validFrom=latest, validTo=max(o['validTo'] for o in offers),
                               hash=digest(offers), offers=len(offers))
    manifest = root / MANIFEST
    if manifest.exists():
        prior = json.loads(manifest.read_text())
        current_docs = {r: json.loads((root / f'flyer-{r}-current.json').read_text()) for r in rows}
        if prior.get('regions') == regions and prior.get('feeds') == digest(current_docs):
            print('Verified feeds unchanged')
            return
    stage(folder, docs, dict(costco={'url': COUPONS, 'hash': digest(rows)}, regions=regions,
                             fetched_at=timestamp, feeds=digest(docs)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    prepare(Client().read(COUPONS).decode(), args.output, dt.datetime.now(dt.timezone.utc))
