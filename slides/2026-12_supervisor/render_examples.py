"""Render gold + model predictions for chosen items (final260 lenient runs). Read-only on data."""
import json, sys
from PIL import Image, ImageDraw, ImageFont
B='/'.join(__file__.split('/')[:-3])+'/benchmark/exports/eval_v2_20261119/'
Image.MAX_IMAGE_PIXELS=None
gold={}
for l in open(B+'gold/gold_polygon.jsonl'):
    d=json.loads(l); gold[d['event_id']]=d
tasks={json.loads(l)['event_id']:json.loads(l) for l in open(B+'final260_20261126/tasks.jsonl')}
RUN={'Gemini':'gemini-4-neon-low','Sol':'gpt-6.2-sol','Claude':'claude-opus-5-5','Qwen':'qwen3.8-27b-4bit','Gemma':'gemma-4-26b-q4'}
COL={'gold':(30,140,60),'Gemini':(0,40,165),'Sol':(140,40,160),'Claude':(200,90,20),'Qwen':(220,0,60),'Gemma':(90,90,90)}
preds={}
for m,f in RUN.items():
    for p in json.load(open(B+f'final260_main_20261129/runs/{f}.pred.json'))['predictions']:
        preds[(p['event_id'],m)]=p.get('geometry')
def pts(g): 
    c=g['coordinates']
    return [tuple(map(float,x)) for x in c]
def draw(eid, models, out, pad=0.6, crop=True, maxw=1600):
    t=tasks[eid]; im=Image.open(B+'final260_20261126/'+t['image']).convert('RGB')
    W,H=im.size
    geoms=[('gold',gold[eid]['geometry'])]+[(m,preds.get((eid,m))) for m in models]
    xs=[];ys=[]
    for n,g in geoms:
        if g and g.get('coordinates'):
            for x,y in pts(g): xs.append(x); ys.append(y)
    ov=Image.new('RGBA',im.size,(0,0,0,0)); d=ImageDraw.Draw(ov)
    lw=max(3,int(max(W,H)/350))
    for n,g in geoms:
        if not g or not g.get('coordinates'): continue
        c=COL[n]; P=pts(g)
        if g['type']=='line':
            d.line(P,fill=c+(255,),width=lw*(2 if n=='gold' else 1),joint='curve')
        else:
            if n=='gold': d.polygon(P,fill=c+(70,))
            d.line(P+[P[0]],fill=c+(255,),width=lw)
    im=Image.alpha_composite(im.convert('RGBA'),ov).convert('RGB')
    if crop:
        x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys); w=x1-x0; h=y1-y0; s=max(w,h,min(W,H)*0.15)
        cx,cy=(x0+x1)/2,(y0+y1)/2; half=s*(0.5+pad)
        box=(max(0,int(cx-half*1.3)),max(0,int(cy-half)),min(W,int(cx+half*1.3)),min(H,int(cy+half)))
        im=im.crop(box)
    if im.width>maxw: im=im.resize((maxw,int(im.height*maxw/im.width)),Image.LANCZOS)
    im.save(out,quality=88)
    print(out, im.size)
if __name__=='__main__':
    eid=sys.argv[1]; models=sys.argv[2].split(',') if len(sys.argv)>2 and sys.argv[2] else []
    crop=(sys.argv[3]!='full') if len(sys.argv)>3 else True
    pad=float(sys.argv[4]) if len(sys.argv)>4 else 0.6
    draw(eid, models, f'fig/{eid}_{"-".join(models) or "gold"}_{"crop" if crop else "full"}.jpg', crop=crop, pad=pad)
