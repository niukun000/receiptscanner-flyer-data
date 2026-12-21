import datetime as dt
import json
import re
from decimal import Decimal
from source import check

REGIONS = ('ON','ATL','WEST','QC')
PRICES = ('regularPriceCents','discountCents','salePriceCents')


def skus(text):
    values = []
    for token in text.split(','):
        m = re.fullmatch(r'([0-9]{3,8})(?:[-–]([0-9]{1,8}))?',token.strip())
        check(m, 'Invalid item number '+text)
        first,end = m.groups()
        if not end:
            values.append(first)
            continue
        last = int(first[:-len(end)] + end)
        check(len(end)<=len(first) and 0 < last-int(first) <= 30, 'Ambiguous range '+text)
        values.extend(str(i).zfill(len(first)) for i in range(int(first),last+1))
    check(len(set(values))==len(values), 'Duplicate SKU '+text)
    return values


def dates(label):
    m = re.fullmatch(r'Valid ([A-Za-z]+) (\d{1,2})(?:, (\d{4}))? to (?:([A-Za-z]+) )?(\d{1,2}), (\d{4})',label)
    check(m,'Unknown dates '+label)
    a,b,c,d,e,f=m.groups()
    day=lambda x,y,z: dt.datetime.strptime(f'{x} {y} {z}','%B %d %Y').date().isoformat()
    start,stop=day(a,b,c or f),day(d or a,e,f)
    check(start<=stop,'Reversed dates')
    return start,stop


def money(value):
    if re.fullmatch(r'[0-9]{1,3}(?:,[0-9]{3})+\.[0-9]{2}',value):
        value=value.replace(',','')
    if re.fullmatch(r'[0-9]{1,3}(?: [0-9]{3})+,[0-9]{2}',value):
        value=value.replace(' ','')
    check(re.fullmatch(r'[0-9]+(?:[.,][0-9]{2})?',value),'Invalid amount '+value)
    return int(Decimal(value.replace(',','.'))*100)


def validate(doc,region):
    check(region in REGIONS and type(doc['schemaVersion']) is int and doc['schemaVersion']==1,'Wrong schema')
    check((doc['retailer'],doc['currency'],doc['region'],doc['channel'])==('costco-ca','CAD',region,'warehouse'),'Wrong feed')
    check(dt.datetime.fromisoformat(doc['publishedAt'].replace('Z','+00:00')).tzinfo,'Timezone missing')
    check(type(doc['offers']) is list and doc['offers'],'Empty feed')
    ids,items=set(),set()
    for o in doc['offers']:
        for k in ('name','offerId'):
            check(type(o[k]) is str and o[k].strip(),'Empty '+k)
        check(o['offerId'] not in ids,'Duplicate ID')
        ids.add(o['offerId'])
        check(type(o['itemNumbers']) is list and o['itemNumbers'],'Missing SKU')
        for sku in o['itemNumbers']:
            check(re.fullmatch('[0-9]{3,8}',sku) and sku not in items,'Invalid/duplicate SKU '+sku)
            items.add(sku)
        for k in ('validFrom','validTo'):
            check(dt.date.fromisoformat(o[k]).isoformat()==o[k],'Invalid day')
        check(o['validFrom']<=o['validTo'],'Reversed dates')
        for k in (*PRICES,'limitQuantity'):
            if o.get(k) is not None:
                check(type(o[k]) is int and 0<=o[k]<2**63,'Invalid '+k)
        check(o.get('variableWeight') is None or type(o['variableWeight']) is bool,'Invalid unit')
        r,d,s=[o.get(k) for k in PRICES]
        check((r,d,s)!=(None,None,None),'No price')
        check(None in (r,d,s) or r-d==s,'Price mismatch '+o['offerId'])


def coupon_cards(html):
    # Decode Next.js Flight string fragments as data, never execute scripts.
    stream=''.join(json.loads(x)[1] for x in re.findall(r'self\.__next_f\.push\((\[1,.*?\])\)</script>',html))
    cards=[]
    for m in re.finditer('"couponCards":',stream):
        cards.extend(json.JSONDecoder().raw_decode(stream[m.end():])[0])
    check(cards and len(cards)==html.count('-item-description">'),'Missing Costco cards')
    return cards


def official_index(cards):
    out={}
    for c in cards:
        channel=c['applicability']
        if channel=='online_only':
            continue
        check(channel in ('warehouse_online','warehouse_only','same_day'),'Unknown channel')
        price,=c['pricesOffCSObject']
        if price['append_text']=='DELIVERED':
            print('Excluded delivery price',c['itemNumber'])
            continue
        check(price['add_currency'] and price['prepend_text'] in ('SAVE','PRICE','HOT BUY')
              and price['append_text'] in ('','PER  UNIT*') and not c['offerTerms'], 'Unsupported conditions '+c['itemNumber'])
        value,=price['value']
        start,end=dates(c['validDatesOverride'])
        row=dict(name=c['cardDescription'], itemNumbers=skus(c['itemNumber']),validFrom=start,validTo=end)
        row['discountCents' if price['prepend_text']=='SAVE' else 'salePriceCents']=money(value)
        if price['append_text']:
            row['variableWeight']=True
        for sku in row['itemNumbers']:
            check(sku not in out,'Duplicate official item '+sku)
            out[sku]=row
    check(out,'No warehouse offers')
    return out


def official(html):
    return official_index(coupon_cards(html))
