"""Diagnostic only. Compare a historical OCR capture against a dated snapshot."""
import argparse
import json
from pathlib import Path
from cards import scan
from sync import document, ROOT, archive_name
from feed import REGIONS, PRICES

def replay(source,output,date):
    output.mkdir()
    for region in REGIONS:
        key='qc' if region=='QC' else 'west-on-atlantic-canada'
        paths=sorted(source.glob(f'costco-{key}-*.jpg'))
        rows,issues=scan(paths)
        base=json.loads((ROOT/archive_name(region,date)).read_text())
        sample=document(region,rows,base['publishedAt'])
        (output/f'sample-{region}.json').write_text(json.dumps(sample,ensure_ascii=False,indent=1))
        (output/f'issues-{region}.txt').write_text('\n'.join(issues))
        by_items={tuple(o['itemNumbers']):o for o in rows}
        pairs=[(o,by_items[tuple(o['itemNumbers'])]) for o in base['offers'] if tuple(o['itemNumbers']) in by_items]
        print(region,len(rows),'sample rows,',len(issues),'review flags,',len(pairs),'of',len(base['offers']),'exact SKU groups')
        for key in (*PRICES,'validFrom','validTo'):
            compared=[(a,b) for a,b in pairs if key in a and key in b]
            print(key,sum(a[key]==b[key] for a,b in compared),'/',len(compared))
            for a,b in compared:
                if a[key]!=b[key]:
                    print(' ',a['itemNumbers'][0],a[key],'->',b[key])

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('source',type=Path)
    args.add_argument('output',type=Path)
    args.add_argument('date')
    replay(**vars(args.parse_args()))
