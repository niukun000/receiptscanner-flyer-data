import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from costco import PROVINCES, price_table, priced_offer, regional_rows


class RegionalPricing(unittest.TestCase):
    def setUp(self):
        self.row = dict(itemNumbers=['001'], discountCents=250)
        self.table = {'in_warehouse': {'on': 949}, 'instant_savings': {'on': 250}}

    def test_sale_price(self):
        result = priced_offer(self.row, self.table, {'on'})
        self.assertEqual((result['regularPriceCents'], result['salePriceCents']), (949, 699))

    def test_no_regional_proof(self):
        self.assertIsNone(priced_offer(self.row, self.table, {'qc'}))
        self.assertIsNone(priced_offer(self.row, None, {'on'}))

    def test_mixed_provinces(self):
        for field in self.table:
            self.table[field] = {p: self.table[field]['on'] for p in PROVINCES['WEST']}
        self.table['in_warehouse']['bc'] += 1
        self.assertIsNone(priced_offer(self.row, self.table, PROVINCES['WEST']))

    def test_eco_fee(self):
        self.table['eco_fee'] = {'bc': 10}
        self.assertEqual(priced_offer(self.row, self.table, {'on'}), self.row)

    def test_mismatching_headline(self):
        with self.assertRaisesRegex(ValueError, 'Conflicting savings'):
            priced_offer(dict(self.row, discountCents=200), self.table, {'on'})

    def test_card(self):
        def line(label, amount):
            return dict(line_item_label=label, location_amount_mapping=[
                dict(location=sorted(set.union(*PROVINCES.values())), amount=amount)])
        lines = [line('in_warehouse', '9.49'), line('instant_savings', '2.50')]
        card = dict(itemNumber='001', cardDescription='Fixture', applicability='warehouse_only',
                    validDatesOverride='Valid December 21, 2026 to January 17, 2027',
                    pricesOffCSObject=[dict(append_text='', prepend_text='SAVE',
                                            add_currency=True, value=['2.50'])],
                    offerTerms='', priceTable=dict(price_line_items=lines))
        payload = json.dumps([1, json.dumps(dict(couponCards=[card]), separators=(',', ':'))])
        html = f'-item-description">self.__next_f.push({payload})</script>'
        result = regional_rows(html, '2026-12-21')
        for region in PROVINCES:
            self.assertEqual(result[region][0]['salePriceCents'], 699)
        with self.assertRaisesRegex(ValueError, 'No active'):
            regional_rows(html, '2027-01-18')
        lines.pop()
        with self.assertRaisesRegex(ValueError, 'Partial'):
            price_table(card)
