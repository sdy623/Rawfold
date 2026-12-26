"""Fuji diagnostic, NOT a codec or a compressed-size estimate.
All six locked compressed files. Evaluate one fixed sparse sampling grid,
disjoint training and holdout tiles, and an intentionally misregistered control.
No image is written. The model is never used for archiving.
"""
import sys,io,os,csv
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
from pathlib import Path
import numpy as np
import rawpy
from PIL import Image
from paired import root,need,checksum,load

# Same features for every photo. Preceding rows, or to the left in the
# current row. The 6x6 periodic mosaic gets one regression per phase.
PAST=[(0,-1),(0,-2),(0,-3),(0,-6),(-1,-2),(-1,-1),(-1,0),(-1,1),(-1,2),
      (-2,-1),(-2,0),(-2,1),(-3,0),(-6,-6),(-6,0),(-6,6)]
def sample(rgb,y,x,geom,shape):
    h,w=shape;ch,cw=rgb.shape[:2]
    scale,dx,dy=geom
    xx=np.clip((x+.5-w/2+dx)*scale+cw/2-.5,0,cw-1.001)
    yy=np.clip((y+.5-h/2+dy)*scale+ch/2-.5,0,ch-1.001)
    i=yy.astype(int);j=xx.astype(int)
    a=(yy-i)[:,None];b=(xx-j)[:,None]
    return (1-a)*((1-b)*rgb[i,j]+b*rgb[i,j+1])+a*((1-b)*rgb[i+1,j]+b*rgb[i+1,j+1])
def features(rgb,y,x,geom,shape):
    center=sample(rgb,y,x,geom,shape)
    return np.column_stack([center,center**2,*[
        center**2-sample(rgb,y+dy,x+dx,geom,shape)**2 for dy,dx in [(0,-2),(-2,0),(-1,-1),(-1,1),(-6,0),(0,-6)]]])
def test(path):
    with rawpy.imread(str(path)) as raw:
        need(raw.raw_pattern.shape==(6,6),path)
        with Image.open(io.BytesIO(raw.extract_thumb().data)) as im:
            rgb=np.asarray(im.convert('RGB'),dtype=np.float32)/255
        a=raw.raw_image_visible
        h,w=a.shape
        # Strides coprime to 6, 256px checkerboard with 12px excluded on either
        # side of tile boundaries to avoid train/holdout neighbourhood overlap.
        y,x=np.mgrid[12:h-12:11,12:w-12:13]
        interior=(x%256>=12)&(x%256<244)&(y%256>=12)&(y%256<244)
        y=y[interior];x=x[interior]
        train=(y//256+x//256)%2==0
        phase=6*(y%6)+x%6
        values=a[y,x].astype(float)
        base=np.column_stack([np.ones(len(y)),*[a[y+dy,x+dx] for dy,dx in PAST]])
        # Fit scale and shift to training data alone. Match green to green.
        use=np.flatnonzero(train&(raw.raw_colors_visible[y,x]==1))[::3]
        signal=values[use]
        signal=(signal-signal.mean())/max(signal.std(),1)
        def fit(g):
            t=sample(rgb,y[use],x[use],g,a.shape)[:,1]**2
            return np.mean((t-t.mean())*signal)/max(t.std(),1e-9)
        geom=max(((rgb.shape[1]/(w-trim),dx,dy) for trim in [0,6,16,32,48,64]
                  for dx in (-4,0,4) for dy in (-4,0,4)),key=fit)
        # Mirror retains colour distribution, feature count and approximate
        # smoothness, but removes the camera-to-RAW positional correspondence.
        errors=[]
        for extra in [None,rgb[:,::-1],rgb]:
            design=base if extra is None else np.column_stack([base,features(extra,y,x,geom,a.shape)])
            residual=[]
            for k in range(36):
                t=(phase==k)&train;v=(phase==k)&~train
                need(t.sum()>500 and v.sum()>500,k)
                weights=np.linalg.lstsq(design[t],values[t],rcond=1e-9)[0]
                residual.extend(np.abs(values[v]-np.rint(design[v]@weights)))
            errors.append(round(float(np.mean(residual)),4))
        return [path.name,len(y),int((~train).sum()),rgb.shape[1],rgb.shape[0],
                round(geom[0],7),*geom[1:],round(fit(geom),5),*errors]
if __name__=='__main__':
    dest=Path(sys.argv[1]).resolve()
    need(dest.is_relative_to(root/'runs'),'runs only')
    rows=[r for r in load('benchmarks/08/inputs.csv') if r['brand']=='Fujifilm' and r['coding']=='compressed']
    need(len(rows)==6,'full compressed RAF set')
    with dest.open('x',newline='',encoding='utf8') as stream:
        w=csv.writer(stream,lineterminator='\n')
        w.writerow('source samples held_out jpeg_w jpeg_h scale dx dy train_green_corr causal_MAE mirrored_MAE aligned_MAE'.split())
        for r in rows:
            path=root/'samples/brands08'/r['name']
            need(checksum(path)==r['sha256'],path)
            result=test(path);print(*result,flush=True);w.writerow(result)
