"""Evaluate deployed threshold and preprocessing on original, held-out river photos."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from app.services.river_detector import detect_objects

SOURCE=BASE/'datasets/river_debris_v2/Floating Waste and River Vegetation Dataset/test'
LABELS=['floating_waste','river_vegetation']


def overlap(box, other):
    lo=np.maximum(box[:2],other[:2])
    hi=np.minimum(box[2:],other[2:])
    intersection=float(np.prod(np.maximum(0,hi-lo)))
    union=np.prod(box[2:]-box[:2])+np.prod(other[2:]-other[:2])-intersection
    return intersection/union if union else 0.


def main():
    counts={name:Counter() for name in LABELS}
    photos=0
    example=None
    for path in sorted((SOURCE/'images').glob('*')):
        truth={name:[] for name in LABELS}
        for line in (SOURCE/'labels'/(path.stem+'.txt')).read_text().splitlines():
            cat,x,y,w,h=map(float,line.split())
            truth[LABELS[int(cat)]].append(np.array([x-w/2,y-h/2,x+w/2,y+h/2]))
        result=detect_objects(path.read_bytes())
        assert result['status']=='assessed',path
        if example is None and all(truth.values()):
            # Deterministic example, selected by the annotations before matching.
            from PIL import Image, ImageDraw
            with Image.open(path) as src:
                image=src.convert('RGB')
            image.thumbnail((1000,700))
            draw=ImageDraw.Draw(image)
            for obj in result['objects']:
                x1,y1,x2,y2=obj['box_xyxy']
                colour='#fcab39' if obj['label']=='floating_waste' else '#4de3af'
                coords=(x1*image.width,y1*image.height,x2*image.width,y2*image.height)
                draw.rectangle(coords,outline=colour,width=3)
            example=path.name
            output=BASE/'reports/river_detector_example.jpg'
            output.parent.mkdir(exist_ok=True)
            image.save(output,quality=92)
        for obj in sorted(result['objects'],key=lambda d:d['score'],reverse=True):
            name=obj['label']
            candidates=truth[name]
            scores=[overlap(np.array(obj['box_xyxy']),other) for other in candidates]
            if scores and max(scores)>=.5:
                counts[name]['tp']+=1
                candidates.pop(int(np.argmax(scores)))
            else:
                counts[name]['fp']+=1
        for name in LABELS:
            counts[name]['fn']+=len(truth[name])
        photos+=1
    stats=dict(photos=photos,classes=counts,example=example)
    print(json.dumps(stats,indent=2))
    (BASE/'models/river_debris/operating_point.json').write_text(json.dumps(stats,indent=2))


if __name__=='__main__':
    main()
