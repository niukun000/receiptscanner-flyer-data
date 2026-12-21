"""Stage regional snapshots. Publication is a separate, explicit workflow step."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from zoneinfo import ZoneInfo

from cards import scan
from feed import REGIONS, official, validate
from source import check, Client, COUPONS, SMART, REGIONS as MAP, discover, pages

ROOT=Path(__file__).resolve().parents[1]
MANIFEST='flyer-sync-manifest.json'


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def document(region, rows, timestamp):
    offers=[dict(o,offerId=f"{region.lower()}-{o['validFrom']}-{o['itemNumbers'][0]}") for o in rows]
    doc=dict(schemaVersion=1,retailer='costco-ca',channel='warehouse',currency='CAD',
             publishedAt=timestamp,region=region,offers=offers)
    validate(doc,region)
    return doc


def verify(rows,index):
    seen=set()
    for row in rows:
        sku=row['itemNumbers'][0]
        other=index.get(sku)
        check(other and other['itemNumbers']==row['itemNumbers'],'Unconfirmed regional SKU '+sku)
        for key in ('validFrom','validTo','discountCents','limitQuantity','variableWeight'):
            check(other.get(key)==row.get(key),f'{sku} conflict in {key}')
        if 'salePriceCents' in other:
            check(other['salePriceCents']==row.get('salePriceCents'),'Sale conflict '+sku)
        check('discountCents' in row or 'salePriceCents' in row,'No matchable price')
        seen.update(row['itemNumbers'])
    check(seen,'Empty regional set')
    return seen


def archive_name(region, start):
    check(region in REGIONS and dt.date.fromisoformat(start).isoformat() == start, 'Bad archive path')
    return f'flyer/{start}/flyer-{region}-{start}.json'


def stage(folder,docs,manifest):
    check(set(docs)==set(REGIONS),'Incomplete regions')
    files={}
    for region,doc in docs.items():
        validate(doc,region)
        start=manifest['regions'][region]['validFrom']
        files[f'flyer-{region}-current.json']=doc
        files[archive_name(region,start)]=doc
    files[MANIFEST]=manifest
    check(not folder.exists(),'Output must be a new staging directory')
    folder.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        target=Path(tmp)/'complete'
        target.mkdir()
        for name,value in files.items():
            path=target/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(value,ensure_ascii=False,indent=1)+'\n')
            decoded=json.loads(path.read_text())
            if name!=MANIFEST:
                validate(decoded,path.name.split('-')[1])
        os.replace(target,folder)


def unchanged(old,data,current):
    return (old.get('regions')==data['regions'] and old.get('costco')==data['costco']
            and old.get('feeds')==digest(current))


def run(folder,work):
    client=Client()
    index=official(client.read(COUPONS).decode())
    print('Costco warehouse candidates:',len({v['itemNumbers'][0] for v in index.values()}))
    today=dt.datetime.now(ZoneInfo('America/Vancouver')).date().isoformat()
    timestamp=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    data={'costco':{'url':COUPONS,'hash':digest(index)},'regions':{}}
    sets={}
    for key,slug in discover(client).items():
        # A combined and a split edition can both appear in listing history.
        paths,label,h=pages(client,slug,work)
        start,end=[dt.datetime.strptime(s,'%a, %b %d, %Y').date().isoformat() for s in label.split(' - ')]
        print(slug,start,end,len(paths),'pages')
        if not start<=today<=end:
            continue
        for region in MAP[key]:
            check(region not in data['regions'],'Overlapping editions '+region)
            data['regions'][region]=dict(slug=slug,url=SMART+'/canada/'+slug,validFrom=start,validTo=end,
                                         hash=h,pages=len(paths))
        sets[slug]=paths
    check(set(data['regions'])==set(REGIONS),'No complete active regional edition. Retaining all live feeds.')
    previous=ROOT/MANIFEST
    old=json.loads(previous.read_text()) if previous.exists() else {}
    current={}
    for r,edition in data['regions'].items():
        current[r]=json.loads((ROOT/f'flyer-{r}-current.json').read_text())
        validate(current[r],r)
        prior=old.get('regions',{}).get(r)
        if prior:
            check(edition['validFrom']>=prior['validFrom'],'Older edition')
            if prior['slug']==edition['slug']:
                check(edition['pages']>=prior['pages'],'Page count shrank')
    if unchanged(old,data,current):
        print('Already synchronized')
        return
    exe=work/'vision'
    subprocess.run(['swiftc',str(ROOT/'scripts/vision.swift'),'-o',str(exe)],check=True)
    reread=work/"reread"
    subprocess.run(["swiftc",str(ROOT/"scripts/reread.swift"),"-o",str(reread)],check=True)
    docs={}
    covered=set()
    failures=[]
    for slug,paths in sets.items():
        subprocess.run([str(exe),*paths],check=True)
        subprocess.run([str(reread),*paths],check=True)
        rows,errors=scan(paths,index)
        for error in errors:
            print('REVIEW',error)
        if errors:
            failures.extend(errors)
            continue
        covered.update(verify(rows,index))
        for region,edition in data['regions'].items():
            if edition['slug']==slug:
                docs[region]=document(region,rows,timestamp)
    check(not failures,f'{len(failures)} unresolved extraction issues')
    check(covered==set(index),'Costco coverage mismatch '+str(sorted(set(index)-covered)))
    data.update(fetched_at=timestamp,feeds=digest(docs))
    stage(folder,docs,data)
    for region,doc in docs.items():
        print(region,len(doc['offers']),'validated warehouse offers')


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--output',required=True,type=Path)
    args=cli.parse_args()
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        run(args.output,Path(tmp))
