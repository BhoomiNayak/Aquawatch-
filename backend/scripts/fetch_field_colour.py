"""Fetch a reproducible sample of public EyeOnWater citizen colour observations."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv
import json
import random

from bs4 import BeautifulSoup
from PIL import Image
from io import BytesIO
import requests
from shapely.geometry import shape, Point
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1] / 'datasets/eyeonwater_field'
BASE = 'https://eyeonwater.org'
LAKES = 'https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_lakes.geojson'


def cached(name, url):
    path = ROOT / name
    if not path.exists():
        r = requests.get(url, timeout=90)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path.read_bytes()


def observation(item):
    lake, code = item
    try:
        html = cached(f'{code}.html', f'{BASE}/observations/detail/{code}?type=color&popup=true')
        doc = BeautifulSoup(html, 'html.parser')
        observer = doc.find('td', string=lambda t: t and t.strip() == 'Forel-Ule value (User)')
        device = doc.select_one('td.value-device_model')
        if not observer or not device:
            return
        label = int(observer.find_next_sibling('td').get_text(strip=True))
        if not 1 <= label <= 21:
            return
        model = device.get_text(strip=True).casefold()
        if model in {'unknown','n/a','-',''} or len(model)>80:
            return
        src = doc.select_one('img[src*="/observations/image/"]')['src']
        from urllib.parse import urljoin
        data = cached(f'{code}.jpg', urljoin(BASE, src))
        with Image.open(BytesIO(data)) as img:
            img.verify()
        return dict(id=code, lake=lake, device=model, observed=label, image=f'{code}.jpg')
    except (requests.RequestException, OSError, TypeError, ValueError) as exc:
        print('skipped', code, str(exc)[:100], flush=True)


def main():
    ROOT.mkdir(exist_ok=True, parents=True)
    cohort = Path(__file__).with_name('eyeonwater_cohort.csv')
    if cohort.is_file():
        with cohort.open(newline='', encoding='utf-8') as stream:
            selected = [(r['lake'], int(r['id'])) for r in csv.DictReader(stream)]
    else:
        features = json.loads(cached('map.json', BASE+'/geojson/observations/color.json?period=all'))['features']
        lakes = json.loads(cached('lakes.json', LAKES))['features']
        tree = STRtree([shape(f['geometry']) for f in lakes])
        groups = defaultdict(list)
        for f in features:
            for i in tree.query(Point(f['geometry']['coordinates']), predicate='within'):
                lake = lakes[i]['properties']['name']
                if lake:
                    groups[lake].append(f['properties']['n_code'])
        rng = random.Random(24)
        selected = [(lake, code) for lake in sorted(groups)
                    for code in rng.sample(sorted(set(groups[lake])), min(12,len(set(groups[lake]))))]
    print('Sampling', len(selected), 'observations from',len({lake for lake, _ in selected}),'named lakes',flush=True)
    with ThreadPoolExecutor(6) as pool:
        rows = [row for row in pool.map(observation, selected) if row]
    with (ROOT/'pairs.csv').open('w', newline='',encoding='utf-8') as out:
        writer=csv.DictWriter(out,fieldnames=['id','lake','device','observed','image'])
        writer.writeheader()
        writer.writerows(rows)
    print('Paired',len(rows),flush=True)


if __name__ == '__main__':
    main()
