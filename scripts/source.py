"""Network reads are restricted to two public origins. No browser cookies."""
import hashlib
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

SMART = 'https://flyers.smartcanucks.ca'
COSTCO = 'https://www.costco.ca'
COUPONS = COSTCO + '/o/-/coupons'
AGENT = 'PockeyBackFlyerSync/1.0'
REGIONS = {'west-on-atlantic-canada': ('WEST','ON','ATL'), 'west-canada': ('WEST',),
           'west': ('WEST',), 'on-atlantic-canada': ('ON','ATL'),
           'ontario-atlantic-canada': ('ON','ATL'), 'qc': ('QC',), 'quebec': ('QC',)}


def check(ok, message):
    if not ok:
        raise ValueError(message)


class Client:
    def __init__(self):
        self.rules = {}
        self.last = 0

    def read(self, url):
        origin = 'https://' + urlsplit(url).netloc
        check(origin in (COSTCO, SMART) and url.startswith(origin+'/'), 'Unexpected origin')
        if origin not in self.rules:
            rules = RobotFileParser()
            body = self._get(origin+'/robots.txt').decode()
            check('user-agent:' in body.lower(), 'Missing robots policy')
            rules.parse(body.splitlines())
            self.rules[origin] = rules
        rules = self.rules[origin]
        check(rules.can_fetch(AGENT, url), 'Robots denied '+url)
        return self._get(url, max(1.1, rules.crawl_delay(AGENT) or 0))

    def _get(self, url, delay=1.1):
        time.sleep(max(0, self.last + delay - time.monotonic()))
        proc = subprocess.run(['curl','-sS','--max-time','45','--max-filesize','12000000',
                               '-A',AGENT,'-H','Accept: text/html,image/jpeg,text/plain',
                               '-w','%{http_code}',url], stdout=subprocess.PIPE, check=True)
        self.last = time.monotonic()
        data, status = proc.stdout[:-3], proc.stdout[-3:].decode()
        check(status == '200' and data, f'HTTP {status} {url}. Possible WAF block. Retry locally on Mac.')
        return data


def discover(client):
    listing = client.read(SMART+'/costco-canada').decode()
    found = {}
    for slug in re.findall(r'href="https://flyers.smartcanucks.ca/canada/(costco-[a-z0-9-]+)"', listing):
        if 'business' in slug or 'online' in slug:
            continue
        key, sep, _ = slug[7:].partition('-warehouse-offers-')
        if sep:
            check(key in REGIONS, 'Unrecognized region '+slug)
            found.setdefault(key,slug)
    check(found, 'Empty SmartCanucks listing')
    return found


def pages(client, slug, folder):
    check(re.fullmatch('costco-[a-z0-9-]+',slug), 'Invalid slug')
    url = SMART+'/canada/'+slug
    total = 1
    paths = []
    hashes = []
    dates = None
    while len(paths) < total:
        n = len(paths)+1
        html = client.read(url + (f'/single/{n-1}' if n>1 else '')).decode()
        label = re.search(r'icon-time"></i>\s*([^<]+)', html)
        check(label and (not dates or dates == label[1].strip()), 'Inconsistent dates')
        dates = label[1].strip()
        links = re.findall(re.escape(url)+r'/single/(\d+)"[^>]*>(\d+)</a>', html)
        check(links and all(int(a)+1 == int(b) for a,b in links), 'Bad pagination')
        total = max(total, max(int(b) for _,b in links))
        check(total <= 50, 'Unexpected page count')
        imgs = re.findall(re.escape(SMART)+r'/uploads/pages/\d+/'+re.escape(slug)+f'-{n}.jpg',html)
        check(len(imgs)==1, f'{slug} missing/ambiguous page {n}')
        data = client.read(imgs[0])
        digest = hashlib.sha256(data).hexdigest()
        check(data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9') and digest not in hashes,'Invalid or duplicate JPEG')
        hashes.append(digest)
        path = folder / f'{slug}-{n}.jpg'
        path.write_bytes(data)
        paths.append(path)
        if n == total:
            check('class="next"' not in html, 'Truncated page set')
    return paths, dates, hashlib.sha256(''.join(hashes).encode()).hexdigest()
