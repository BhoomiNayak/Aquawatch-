"""Train YOLO26n on the authors' video-grouped Banjarmasin split and evaluate once on test."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil

import cv2
import numpy as np
import torch
import yaml
from ultralytics import YOLO

BASE = Path(__file__).resolve().parents[1]
SOURCE = BASE/'datasets/river_debris_v2/Floating Waste and River Vegetation Dataset'
DEST = BASE/'datasets/river_debris_v2/prepared'
SIZE = 416


def prepare():
    config = yaml.safe_load((SOURCE/'data.yaml').read_text(encoding='utf-8-sig'))
    names = config['names']
    if isinstance(names, dict):
        names = [names[k] for k in sorted(names)]
    print('Source class order:', names, flush=True)
    synonyms = {'floating waste':'floating_waste','river vegetation':'river_vegetation',
                'sampah mengapung':'floating_waste','tanaman sungai':'river_vegetation'}
    names = [synonyms[n.lower().strip().replace('_',' ').replace('-',' ')] for n in names]
    assert set(names)=={'floating_waste','river_vegetation'}
    fingerprints, videos = {}, {}
    for split in ['train','val','test']:
        source_dir = next(s for s in [SOURCE/split,SOURCE/'valid'] if s.is_dir() and (s.name==split or split=='val'))
        images = DEST/split/'images'
        labels = DEST/split/'labels'
        images.mkdir(parents=True,exist_ok=True)
        labels.mkdir(exist_ok=True)
        counts = Counter()
        for path in sorted((source_dir/'images').iterdir()):
            if path.suffix.lower() not in {'.jpg','.jpeg','.png'}:
                continue
            video = path.stem.split('_frame_')[0] if '_frame_' in path.stem else None
            if video and videos.setdefault(video,split)!=split:
                raise ValueError(f'Video crosses splits: {video}')
            label = source_dir/'labels'/(path.stem+'.txt')
            data = np.fromfile(path,np.uint8)
            fingerprint = hashlib.sha256(data).hexdigest()
            if fingerprints.setdefault(fingerprint,split)!=split:
                raise ValueError(f'Exact duplicate crosses splits: {path.name}')
            img=cv2.imdecode(data,cv2.IMREAD_COLOR)
            h,w=img.shape[:2]
            scale=SIZE/max(w,h)
            resized=cv2.resize(img,(max(1,round(w*scale)),max(1,round(h*scale))),interpolation=cv2.INTER_AREA)
            assert cv2.imwrite(str(images/(path.stem+'.jpg')),resized,[cv2.IMWRITE_JPEG_QUALITY,94])
            shutil.copyfile(label,labels/label.name)
            for line in label.read_text().splitlines():
                cat,*box=line.split()
                assert int(cat) in [0,1] and len(box)==4
                counts[names[int(cat)]]+=1
        print(split, len(list(images.glob('*.jpg'))), counts,flush=True)
    dest=DEST/'data.yaml'
    dest.write_text(yaml.safe_dump(dict(path=DEST.as_posix(),train='train/images',val='val/images',
                                       test='test/images',names=names)),encoding='utf-8')
    return dest,names


def main(epochs):
    data,names=prepare()
    model=YOLO(str(BASE/'yolo26n.pt'))
    run_root=BASE/'models/river_debris'
    model.train(data=str(data),epochs=epochs,imgsz=SIZE,batch=12,workers=0,device=0 if torch.cuda.is_available() else 'cpu',
                project=str(run_root),name='train',seed=24,amp=False,plots=False,cache='ram',verbose=False)
    checkpoint=model.trainer.best
    model=YOLO(str(checkpoint))
    metrics=model.val(data=str(data),split='test',imgsz=SIZE,batch=12,workers=0,rect=False,plots=False,project=str(run_root),name='test')
    scores={}
    for i,cat in enumerate(names):
        idx=list(metrics.box.ap_class_index).index(i)
        scores[cat]={'mAP50':float(metrics.box.ap50[idx]),'mAP50_95':float(metrics.box.ap[idx]),
                     'precision':float(metrics.box.p[idx]),'recall':float(metrics.box.r[idx])}
    print(json.dumps(scores),flush=True)
    dest=run_root/'detector.torchscript'
    exported=Path(model.export(format='torchscript',imgsz=SIZE,batch=1,device='cpu',optimize=False))
    loaded=torch.jit.load(str(exported)).eval()
    with torch.inference_mode():
        prediction=loaded(torch.zeros(1,3,SIZE,SIZE))
    assert prediction.ndim==3 and prediction.shape[-1]==6,prediction.shape
    temp=dest.with_suffix('.part')
    shutil.copyfile(exported,temp)
    temp.replace(dest)
    (run_root/'metrics.json').write_text(json.dumps(dict(names=names,image_size=SIZE,scores=scores,
                                           checkpoint=str(checkpoint),epochs=epochs),indent=2))
    print('Saved',dest,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--epochs',type=int,default=12)
    main(parser.parse_args().epochs)
