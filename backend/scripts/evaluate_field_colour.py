"""Cross-fit one hue correction while holding out each lake and all its phone models."""
from pathlib import Path
import csv
import sys

import numpy as np
import imagehash
from PIL import Image

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from app.services.cv_analysis import preprocess_image
import cv2
from app.api.reports import _run_efficientnet
from app.utils.forel_ule import FU_ANGLES, apparent_colour

ROOT = BASE/'datasets/eyeonwater_field'


def evaluate():
    rows = list(csv.DictReader((ROOT/'pairs.csv').open(encoding='utf-8')))
    for r in rows:
        path = ROOT/r['image']
        with Image.open(path) as image:
            r['phash'] = int(str(imagehash.phash(image)), 16)
        r['observed'] = int(r['observed'])
        payload = path.read_bytes()
        fu = apparent_colour(cv2.cvtColor(preprocess_image(payload), cv2.COLOR_BGR2RGB), hue_offset=0.)
        eff = _run_efficientnet(payload)
        if not eff['available']:
            raise RuntimeError('Presentation suitability checkpoint required')
        rejected = eff['prediction'] == 'bad' and eff['confidence'] >= .7
        r.update(hue=fu.get('hue_degrees'), baseline=fu['fu_index'],
                 app=None if rejected else fu['fu_index'], rejected=rejected)
    # One photograph per near-duplicate cluster, independent of the observed label.
    unique = []
    for r in sorted(rows, key=lambda r:int(r['id'])):
        if all((r['phash'] ^ q['phash']).bit_count() > 4 for q in unique):
            unique.append(r)
    for site in sorted({r['lake'] for r in unique}):
        test = [r for r in unique if r['lake']==site]
        phones = {r['device'] for r in test}
        train = [r for r in unique if r['lake']!=site and r['device'] not in phones and r['app'] is not None]
        # Each contributing lake carries equal weight in the fitted offset.
        offsets = [np.median([FU_ANGLES[r['observed']-1] - r['hue'] for r in train if r['lake']==lake])
                   for lake in sorted({r['lake'] for r in train})]
        offset = float(np.median(offsets)) if offsets else 0.
        for r in test:
            r['training_pairs'] = len(train)
            r['offset_deg'] = offset
            r['corrected'] = int(np.argmin(abs(FU_ANGLES-r['hue']-offset)))+1 if r['app'] is not None else None
    usable = [r for r in unique if r['app'] is not None]
    fitted_offset = np.median([np.median([FU_ANGLES[r['observed']-1]-r['hue']
                    for r in usable if r['lake']==lake]) for lake in sorted({r['lake'] for r in usable})])
    print('All-site deployment offset', round(float(fitted_offset), 5))
    for key in ['baseline','app','corrected']:
        errors = [abs(r[key]-r['observed']) for r in unique if r[key] is not None]
        print(key,'within one',sum(e<=1 for e in errors),'issued',len(errors),'total',len(unique),
              'MAE',round(float(np.mean(errors)),2) if errors else None)
    print('Raw',len(rows),'lakes',len(set(r['lake'] for r in unique)),'phone models',len(set(r['device'] for r in unique)))
    for site in sorted(set(r['lake'] for r in unique)):
        subset=[r for r in unique if r['lake']==site]
        print(site,len(subset),'issued',sum(r['app'] is not None for r in subset),'training pairs',subset[0]['training_pairs'])
    fields=['id','lake','device','observed','baseline','app','corrected','hue','offset_deg','training_pairs']
    out=BASE/'reports/colour_field_predictions.csv'
    out.parent.mkdir(exist_ok=True)
    with out.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,extrasaction='ignore')
        writer.writeheader()
        writer.writerows(unique)


if __name__ == '__main__':
    evaluate()
