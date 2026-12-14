"""Select per-class score thresholds on validation photos and embed them for serving."""
from pathlib import Path
import json
import sys
import numpy as np
import torch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
from app.services.river_detector import detect_objects, MODEL
from evaluate_river_detector import overlap, LABELS


def main():
    source=BASE/'datasets/river_debris_v2/Floating Waste and River Vegetation Dataset/val'
    detections={name:[] for name in LABELS}
    totals={name:0 for name in LABELS}
    for path in sorted((source/'images').iterdir()):
        actual={name:[] for name in LABELS}
        for line in (source/'labels'/(path.stem+'.txt')).read_text().splitlines():
            c,x,y,w,h=map(float,line.split())
            name=LABELS[int(c)]
            actual[name].append(np.array([x-w/2,y-h/2,x+w/2,y+h/2]))
            totals[name]+=1
        output=detect_objects(path.read_bytes(),evaluation_floor=.1)
        assert output['status']=='assessed',path
        for obj in sorted(output['objects'],key=lambda o:o['score'],reverse=True):
            name=obj['label']
            overlaps=[overlap(np.array(obj['box_xyxy']),box) for box in actual[name]]
            matched=bool(overlaps and max(overlaps)>=.5)
            if matched:
                actual[name].pop(int(np.argmax(overlaps)))
            detections[name].append((obj['score'],matched))
    thresholds={}
    for name in LABELS:
        candidates=[]
        for percent in range(10,91,5):
            threshold=percent/100
            matches=[ok for score,ok in detections[name] if score>=threshold]
            f1=2*sum(matches)/(len(matches)+totals[name])
            candidates.append((f1,threshold))
        best,thresholds[name]=max(candidates)
        print(name,'validation F1',round(best,3),'threshold',thresholds[name],flush=True)
    extra={'config.txt':''}
    model=torch.jit.load(str(MODEL),map_location='cpu',_extra_files=extra)
    config=json.loads(extra['config.txt'])
    config['operating_thresholds']=thresholds
    temp=MODEL.with_suffix('.calibrated')
    torch.jit.save(model,str(temp),_extra_files={'config.txt':json.dumps(config)})
    temp.replace(MODEL)


if __name__=='__main__':
    main()
