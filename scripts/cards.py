import datetime as dt
import json
import re
from feed import dates, money, skus
from source import check

MONTHS = 'janvier février mars avril mai juin juillet août septembre octobre novembre décembre'.split()
ITEM = re.compile(r"^(?:Item|N?[°º] d['’]article) (.+)$")
CHANNEL = {'Warehouse & Online','Warehouse Only','Entrepôt et en ligne','En entrepôt seulement'}
ONLINE = {'Online Only','En ligne seulement','En ligne uniquement'}


def period(label):
    if label.startswith('Valid '):
        return dates(label)
    m = re.fullmatch(r'V?alide du (\d+)(?: ([a-zéûô]+))?(?: (\d{4}))? au (\d+) ([a-zéûô]+) (\d{4})',label)
    check(m,'Unclear printed dates '+label)
    a,b,c,d,e,f=m.groups()
    return (dt.date(int(c or f),MONTHS.index(b or e)+1,int(a)).isoformat(),
            dt.date(int(f),MONTHS.index(e)+1,int(d)).isoformat())


def amount(text):
    raw=text.strip()
    check(raw.count('$')==1 and (raw.startswith('$') or raw.endswith('$')), 'Unclear amount '+text)
    return money(raw.strip('$').strip())


def card(col,i,index=None):
    anchor=col[i]
    unit=max(anchor['height'],0.0035)
    before=[x['text'] for x in col[:i] if anchor['y']-x['y']<unit*14]
    if any(t in ONLINE for t in before):
        check(not any(t in CHANNEL for t in before),'Conflicting channels')
        return None
    numbers=skus(ITEM.fullmatch(anchor['text'])[1])
    channels=[j for j,t in enumerate(before) if t in CHANNEL]
    check(len(channels)==1 and channels[0]+1<len(before),'Unclear warehouse label')
    name=' '.join(before[channels[0]+1:])
    after=[x for x in col[i+1:] if x['y']-anchor['y']<unit*21]
    check(len(after)>=3,'Short card')
    start,end=period(after[0]['text'])

    check(min(x['confidence'] for x in [anchor,*after[:3]])>=0.8,'Low confidence')
    row=dict(itemNumbers=numbers,name=name,validFrom=start,validTo=end)
    printed=after[2]['text']
    labels=' '.join(before+[x['text'] for x in after]).lower()
    if re.search(r'per +unit|par +unité|/kg|/lb',labels):
        row['variableWeight']=True
    check(not re.search(r'\b(?:limit|limite)\b',labels),'Purchase limit needs review')
    if after[1]['text'] in ('HOT BUY','OFFRE CHOC','PRICE','PRIX'):
        if '.' in printed or ',' in printed:
            row['salePriceCents']=amount(printed)
        else:
            expected=(index or {}).get(numbers[0],{}).get('salePriceCents')
            check(expected is not None and printed==f'${expected}','Ambiguous superscript sale price')
            row['salePriceCents']=expected
        return row
    check(after[1]['text'] in ('SAVE','ÉCONOMISEZ'),'Unsupported promotion')
    # A separate right-aligned table has explicit decimal cents. Vision sometimes
    # reads a trailing French currency symbol as S. Never change any digit.
    right=[x for x in after[2:] if x['x']%0.25>0.15 and re.search(r'[0-9]',x['text'])]
    if not right:
        check(not any(x['text'] in ('Price','Prix','Instant Savings','Économie') for x in after),
              'Missing price table')
        row['discountCents']=amount(printed)
        return row
    check(len(right)==3 and min(x['confidence'] for x in right)>=0.8,'Incomplete price table')
    reg,off,sale=[re.sub(r'(?<=\d) *S$','$',x['text']) for x in right]
    check(off.startswith('-') and re.search(r'[.,]\d{2}',off) and re.search(r'[.,]\d{2}',reg),
          'Missing decimal price')
    regular,discount=amount(reg),amount(off[1:])
    if after[2] is not right[0] and re.fullmatch(r'\$[0-9]+|[0-9]+ *\$|.*[.,][0-9]{2} *\$?',printed):
        check(printed==f'${discount}' or amount(printed)==discount,'Discount mismatch')
    price=regular-discount
    check(price>=0 and (sale==f'${price}' or amount(sale)==price),'Sale mismatch')
    row.update(regularPriceCents=regular,discountCents=discount,salePriceCents=price)
    return row


def scan(paths,index=None):
    offers,issues=[],[]
    for p in paths:
        data=json.loads(p.with_suffix('.jpg.json').read_text())
        seen=0
        for n in range(4):
            col=sorted((x for x in data if int(x['x']*4)==n),key=lambda x:x['y'])
            anchors=[i for i,x in enumerate(col) if ITEM.fullmatch(x['text'])]
            seen+=len(anchors)
            headers=sum(x['text'] in CHANNEL|ONLINE for x in col)
            savings=sum(x['text'] in ('SAVE','ÉCONOMISEZ') for x in col)
            # The standalone optical-service ad has no merchandise SKU.
            optical=sum(x['text'] in ('Search Optical','Rechercher Optical') for x in col)
            if optical:
                print('Excluded optical service',p.name)
            if len(anchors)<max(headers-optical,savings):
                issues.append(f'{p.name} col {n+1} missing item')
            for i in anchors:
                try:
                    row=card(col,i,index)
                    if row:
                        offers.append(row)
                except (ValueError,IndexError) as error:
                    issues.append(f"{p.name} {col[i]['text']} {error}")
        if not seen:
            issues.append(p.name+' unreadable page')
    return offers,issues
