from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cards import period, amount, card
from feed import dates, skus, validate, official, REGIONS
from source import discover, pages, SMART
from sync import document, stage, verify, digest, ROOT
from publish import batch

STAMP='2026-12-07T00:00:00-05:00'


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.docs={r:json.loads((ROOT/f'flyer-{r}-current.json').read_text()) for r in REGIONS}
        self.doc=self.docs['ON']
        self.row=json.loads((ROOT/'flyer/2026-12-07/flyer-ON-2026-12-07.json').read_text())['offers'][0]
        self.manifest={'regions':{r:{'validFrom':'2026-12-07'} for r in REGIONS},'feeds':digest(self.docs)}

    def test_existing(self):
        for r,d in self.docs.items():
            validate(d,r)

    def test_invalid(self):
        for field,value in [('discountCents',True),('regularPriceCents',0.5),('discountCents',-1),
                            ('salePriceCents',1),('itemNumbers',['00']),('itemNumbers',['000','000']),
                            ('variableWeight',1),('validTo','2026-02-29'),('validFrom','2099-01-01')]:
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                document('ON',[dict(self.row,**{field:value})],STAMP)

    def test_channel(self):
        with self.assertRaises(ValueError):
            validate(dict(self.doc,channel='business-centre'),'ON')

    def test_french(self):
        self.assertEqual(period('Valide du 23 novembre au 20 décembre 2026'),dates('Valid November 23 to December 20, 2026'))
        self.assertEqual(amount('5,99 $'),599)

    def test_year(self):
        self.assertEqual(dates('Valid December 21, 2026 to January 17, 2027'),('2026-12-21','2027-01-17'))

    def test_ranges(self):
        self.assertEqual(skus('1999-2001, 001'),['1999','2000','2001','001'])
        with self.assertRaises(ValueError):
            skus('1999-1')

    def test_discovery(self):
        c=Mock()
        c.read.return_value=''.join(f'href="{SMART}/canada/costco-{k}-warehouse-offers-today"' for k in ['qc','business-centre','online']).encode()
        self.assertEqual(list(discover(c)),['qc'])

    def test_pagination(self):
        c=Mock()
        c.read.return_value=b'<span class="icon-time"></i> today</span>'
        with self.assertRaisesRegex(ValueError,'pagination'):
            pages(c,'costco-qc',Path('/tmp'))

    def test_structured(self):
        price=dict(add_currency=True,prepend_text='SAVE',value=['5.00'],append_text='')
        c=dict(cardDescription='Fixture',offerTerms='',itemNumber='001',applicability='warehouse_online',
               validDatesOverride='Valid December 7 to 20, 2026',pricesOffCSObject=[price])
        data=json.dumps([1,json.dumps(dict(couponCards=[c]),separators=(',',':'))])
        html=f'-item-description">self.__next_f.push({data})</script>'
        self.assertEqual(official(html)['001']['discountCents'],500)
        with self.assertRaises(ValueError):
            official(html+'-item-description">')

    def test_conflict(self):
        index={n:self.row for n in self.row['itemNumbers']}
        self.assertTrue(verify([self.row],index))
        with self.assertRaises(ValueError):
            verify([dict(self.row,discountCents=1)],index)

    def test_card(self):
        texts=['Warehouse Only','Fixture','Item 001','Valid December 7 to 20, 2026','SAVE','$5']
        col=[dict(x=0.01,y=i/100,height=0.009,confidence=1,text=t) for i,t in enumerate(texts)]
        self.assertEqual(card(col,2)['discountCents'],500)
        col[2]['confidence']=0.1
        with self.assertRaises(ValueError):
            card(col,2)

    def test_atomic(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'verified'
            with self.assertRaises(ValueError):
                stage(out,{'ON':self.doc},self.manifest)
            self.assertFalse(out.exists())
            stage(out,self.docs,self.manifest)
            self.assertEqual(len(batch(out)),9)
            (out/'flyer-ON-current.json').write_text('{}')
            with self.assertRaises(ValueError):
                batch(out)

    def test_unchanged(self):
        from sync import unchanged
        data=dict(self.manifest,costco={'hash':'a'})
        self.assertTrue(unchanged(data,data,self.docs))
        self.assertFalse(unchanged(data,dict(data,costco={'hash':'b'}),self.docs))
        self.assertFalse(unchanged(data,data,{}))

    def test_superscript(self):
        texts=['Warehouse Only','Fixture','Item 001','Valid December 7 to 20, 2026','HOT BUY','$3999']
        col=[dict(x=0.01,y=i/100,height=0.009,confidence=1,text=t) for i,t in enumerate(texts)]
        with self.assertRaises(ValueError):
            card(col,2)
        self.assertEqual(card(col,2,{'001':{'salePriceCents':3999}})['salePriceCents'],3999)

    def test_decimal(self):
        self.assertEqual(amount('$1,049.99'),104999)
        self.assertEqual(amount('1 049,99 $'),104999)
        with self.assertRaises(ValueError):
            amount('$1,04.99')

    def test_unit(self):
        texts=['Warehouse Only','Fixture','Item 001','Valid December 7 to 20, 2026','SAVE','$5','PER UNIT']
        col=[dict(x=0.01,y=i/100,height=0.009,confidence=1,text=t) for i,t in enumerate(texts)]
        self.assertTrue(card(col,2)['variableWeight'])

    def test_pipeline(self):
        import datetime as dt
        import contextlib
        from unittest.mock import patch
        import sync
        # Exercise the orchestrator on a fully corroborated edition and a
        # same-slug update with an unreadable card. No external HTTP or git.
        date=dt.datetime.now(sync.ZoneInfo('America/Vancouver')).date()
        label=date.strftime('%a, %b %d, %Y')
        row=dict(self.row,validFrom=date.isoformat(),validTo=date.isoformat())
        index={k:row for k in row['itemNumbers']}
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            root=Path(tmp)
            for r,doc in self.docs.items():
                (root/f'flyer-{r}-current.json').write_text(json.dumps(doc))
            stack.enter_context(patch.object(sync,'ROOT',root))
            stack.enter_context(patch.object(sync,'Client'))
            stack.enter_context(patch.object(sync,'official',return_value=index))
            stack.enter_context(patch.object(sync,'discover',return_value={'qc':'test-qc','west-on-atlantic-canada':'test-en'}))
            download=stack.enter_context(patch.object(sync,'pages',return_value=([root/'1.jpg'],label+' - '+label,'abc')))
            stack.enter_context(patch.object(sync.subprocess,'run'))
            extraction=stack.enter_context(patch.object(sync,'scan',return_value=([row],[])))
            out=root/'out'
            sync.run(out,root)
            self.assertEqual(len(batch(out)),9)
            import shutil
            shutil.copytree(out,root,dirs_exist_ok=True)
            extraction.reset_mock()
            sync.run(root/'unchanged',root)
            extraction.assert_not_called()
            self.assertFalse((root/'unchanged').exists())
            download.return_value=([root/'1.jpg'],label+' - '+label,'def')
            extraction.return_value=([],['ambiguous price'])
            with self.assertRaisesRegex(ValueError,'unresolved extraction'):
                sync.run(root/'bad',root)
            self.assertFalse((root/'bad').exists())
            self.assertEqual(len(batch(root)),9)

    def test_wrapped_french_name(self):
        texts=['Entrepôt et en ligne','Écouteurs sans fil','de démonstration',"N° d’article 001",
               'Valide du 7 au 20 décembre 2026','ÉCONOMISEZ','5 $']
        col=[dict(x=0.01,y=i/100,height=0.009,confidence=1,text=t) for i,t in enumerate(texts)]
        self.assertEqual(card(col,3)['name'],'Écouteurs sans fil de démonstration')


    def test_date_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'staged'
            stage(out, self.docs, self.manifest)
            files = batch(out)
            for region in REGIONS:
                filename = f'flyer-{region}-2026-12-07.json'
                self.assertIn(f'flyer/2026-12-07/{filename}', files)
                self.assertFalse((out / filename).exists())
                self.assertEqual((out / 'flyer' / '2026-12-07' / filename).read_bytes(),
                                 (out / f'flyer-{region}-current.json').read_bytes())
            self.manifest['regions']['QC']['validFrom'] = '../invalid'
            with self.assertRaises(ValueError):
                stage(Path(tmp) / 'bad', self.docs, self.manifest)
