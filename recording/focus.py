"""Re-time the iPhone demo from its native layer checkpoints, in display pixels.

No font substitution or generated UI. Telegram supplies both text layouts, the
keyboard states, menu, and profile. Sample their motion at the output frame rate.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import threading
import copy
import math
import argparse
import json
import sys
import subprocess

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

SIZE=(1206,2622)
FPS=60
L=Image.Resampling.LANCZOS
B=Image.Resampling.BICUBIC
def clamp(v):
    return min(1.,max(0.,v))

def progress(t, a, b):
    x=clamp((t-a)/(b-a))
    return x*x*x*(10+x*(6*x-15))

def mix(x,y,a):
    return x+(y-x)*a

def blend(a,b,f):
    if f<=0: return a
    if f>=1: return b
    return Image.blend(a,b,f)

def mask(size,r):
    m=Image.new("L",size)
    ImageDraw.Draw(m).rounded_rectangle((0,0,size[0]-1,size[1]-1),radius=r,fill=255)
    return m.filter(ImageFilter.GaussianBlur(.72))

def attenuate(m,amount):
    if amount>=1: return m
    return m.point([round(i*clamp(amount)) for i in range(256)])

def place(base,layer,x,y,scale,opacity=1,anchor=(.5,.5)):
    if opacity<.001 or scale<.001: return
    w,h=layer.size
    dw,dh=round(w*scale),round(h*scale)
    if not dw or not dh: return
    xy=(round(x+anchor[0]*(w-dw)),round(y+anchor[1]*(h-dh)))
    im=layer if (w,h)==(dw,dh) else layer.resize((dw,dh),L)
    base.paste(im,xy,attenuate(im.getchannel('A'),opacity))

def bounds(img):
    a=np.asarray(img)
    runs=np.where((a[920:1490].min(axis=2)>248).sum(axis=1)>275)[0]+920
    top,bottom=int(runs[0]),int(runs[-1])+1
    right=int(np.where(a[top+38:bottom-38].min(axis=2).max(0)>248)[0][-1])+1
    return 15,top,right,bottom

def bubble(img,box):
    layer=img.crop(box).convert('RGBA')
    # Preserve the tail and the antialiasing of the native bubbles.
    arr=np.array(layer)
    m=np.clip((arr[:,:,:3].min(2).astype(float)-169)*3,0,255)
    m[15:-15,29:-14]=255
    m[33:-34,19:-4]=255
    m[:,49:-34]=255
    m[-18:,30:-29]=255
    layer.putalpha(Image.fromarray(m.astype('uint8')))
    return layer

def clean_wallpaper(im,wall,box):
    x,y,r,b=box
    area=(0,y-9,r+12,b+10)
    p=wall.crop(area)
    matte=Image.new('L',p.size)
    ImageDraw.Draw(matte).rectangle((0,4,p.width-6,p.height-5),fill=255)
    out=im.copy()
    out.paste(p,area,matte.filter(ImageFilter.GaussianBlur(2)))
    return out

class Scene:
    def __init__(self,src):
        self.src=src
        def get(name):
            im=Image.open(src/(name+'.png')).convert('RGB')
            assert im.size==SIZE
            return im
        self.ed=get("01-edited")
        self.orig=get("03-original")
        self.menu=get("02-menu")
        self.final=get("08-chat")
        self.a=bounds(self.ed)
        self.b=bounds(self.orig)
        self.c=bounds(self.menu)
        print('Bubble locations',self.a,self.b,self.c,flush=True)
        self.card=bubble(self.ed,self.a)
        self.nextcard=bubble(self.orig,self.b)
        self.clean=clean_wallpaper(self.ed,self.final,self.a)
        self.clean2=clean_wallpaper(self.orig,self.final,self.b)
        self.ready=get("00-ready")
        self.drafts=[self.ready]+[get(p.stem) for p in sorted(src.glob("draft-*.png"))]
        self.steps=[.32,.42,.505,.635,.83,.904,.982,1.052,1.14,1.212,1.32]
        self.prepare_draft()
        # From native context preview to the bottom of the rounded sheet.
        y=self.c[3]+24
        self.panel_xy=(36,y)
        self.panel=self.menu.crop((36,y,756,2532)).convert('RGBA')
        self.panel.putalpha(mask(self.panel.size,85))
        self.sheet_bg=self.menu.copy()
        # Separate the lifted bubble from the blurred wallpaper.
        patch=self.menu.crop((0,self.c[1]-6,SIZE[0],self.c[1]-3)).resize((SIZE[0],self.c[3]-self.c[1]+6))
        self.sheet_bg.paste(patch,(0,self.c[1]-3))
        # Fill the area behind the opaque sheet only while the sheet moves.
        cols=self.menu.crop((0,y-9,1206,y-7)).resize((1206,2535-y))
        edge=self.menu.crop((772,y,777,2535)).resize(cols.size)
        mat=Image.linear_gradient("L").resize(cols.size)
        tmp=Image.composite(edge,cols,mat)
        # Blend toward the clean right edge with a broad falloff. The sheet
        # slides over this region and must not expose a rectangular seam.
        self.sheet_bg.paste(tmp.crop((0,0,783,tmp.height)),(0,y))
        lo=self.c[1]-120
        self.sheet_bg.paste(self.sheet_bg.crop((0,lo,1206,2622)).filter(
            ImageFilter.GaussianBlur(52)),(0,lo))
        # Soft glass backdrop during pickup and release.
        self.soft=self.clean.resize((201,437),L).filter(ImageFilter.GaussianBlur(4)).resize(SIZE,B)
        self.profile=get("04-profile")
        self.actions=get("05-actions")
        self.confirm=get("06-confirm")
        self.after=get("07-after")

    def prepare_draft(self):
        # Obtain each glyph run from the actual composer. A screenshot may be
        # taken during either phase of the blinking caret. Isolate that layer.
        if len(self.drafts)!=len(self.steps)+1:
            raise ValueError('Expected every draft checkpoint, including the empty state')
        self.box=(180,1500,910,1608)
        self.fields=[]
        self.pens=[]
        self.cursor=None
        for i,im in enumerate(self.drafts):
            field=np.array(im.crop(self.box))
            blue=field[:,:,2].astype(float)-field[:,:,0]
            m=(blue>34)&(field[:,:,2]>170)
            cols=np.where(m.sum(0)>24)[0]
            if len(cols)>0:
                x=int(round(float(np.mean(cols))))
                if self.cursor is None and blue[:,x].max()>235:
                    self.cursor=Image.fromarray(field[:,x-4:x+5].copy())
                for k in cols:
                    rows=m[:,k]
                    field[rows,k]=field[rows,x+6]
            else:
                ink=np.where((field[:,:,0]<110).sum(0)>1)[0]
                x=int(ink[-1])+5 if len(ink) and i else 21
                if i==4: x=self.pens[-1]+14
            self.fields.append(Image.fromarray(field))
            self.pens.append(x)
        if self.cursor is None: raise ValueError("No cursor in any captured state")
        col=np.asarray(self.cursor).astype(float)
        self.cursor_alpha=Image.fromarray(np.uint8(255*np.clip((col[:,:,2]-col[:,:,0]-19)/236,0,1)))
        # Retain the neutral prediction bar for the edit. The sequence of
        # first-launch corrections has no bearing on the message history.
        bar=(0,1642,1206,1787)
        for im in [self.ed,self.orig,self.clean,self.clean2]:
            im.paste(self.ready.crop(bar),bar)
        print('Reconstructed insertion positions',self.pens)
        if min(np.diff(self.pens))<0:
            raise ValueError("Inconsistent typing sequence")
        self.ready=self.typing(0)
        self.ed=self.typing(1.65)
        self.orig.paste(self.ed.crop(self.box),self.box)
        self.clean.paste(self.ed.crop(self.box),self.box)
        self.clean2.paste(self.ed.crop(self.box),self.box)
        self.drafts.clear()

    def typing(self,t):
        i=sum(t>=s for s in self.steps)
        out=self.ed.copy() if i else self.ready.copy()
        q=progress(t,self.steps[i-1],self.steps[i-1]+.050) if i else 1
        field=blend(self.fields[max(0,i-1)],self.fields[i],q)
        out.paste(field,self.box)
        if i and t<.466:
            v=progress(t,.32,.466)
            box=(921,1485,1206,1630)
            out.paste(blend(self.ready.crop(box),self.ed.crop(box),v),box)
        x=mix(self.pens[max(0,i-1)],self.pens[i],q)
        out.paste((0,136,255),(176+round(x),1500,185+round(x),1608),self.cursor_alpha)
        return out

    def lift(self,t):
        opening=t<3.93
        q=progress(t,2.035,2.575) if opening else 1-progress(t,3.93,4.405)
        enter=progress(t,2.085,2.54) if opening else 1-progress(t,3.93,4.28)
        if q>=1: return self.menu
        if q<=0 and t<1.78: return self.ed
        if q<=0 and not opening: return self.ed
        out=blend(self.clean,self.soft,progress(q,0,.68))
        out=blend(out,self.sheet_bg,progress(q,.04,.90))
        if out is self.clean or out is self.sheet_bg: out=out.copy()
        # The native pressed bubble shrinks slightly, then travels as a unit.
        scale=1-.023*progress(t,1.78,2.04)*(1-progress(t,2.04,2.31))
        y=mix(self.a[1],self.c[1],q)
        if enter>0:
            s=.79+.21*enter+.009*math.sin(math.pi*enter)
            px,py=self.panel_xy
            place(out,self.panel,px,py+(y-self.c[1])+(1-enter)*14,s,progress(enter,.01,.89),(.14,0))
        place(out,self.card,self.a[0],y,scale)
        return blend(out,self.menu,progress(q,.995,1))

    @staticmethod
    def glyphs(card, line):
        # Preserve the independently rendered grey timestamp.
        a=np.asarray(card)
        y0,y1=((13,85),(85,153))[line]
        cols=np.where((a[y0:y1,:,0]<85).any(axis=0))[0]
        end=int(cols[-1])+4
        return ImageOps.invert(card.crop((36,y0,end,y1)).convert("L")), end

    def inside(self,t,paint=True):
        """Reveal on a stationary baseline, local to the moving white interior."""
        q=progress(t,0,.54)
        w=round(mix(self.card.width,self.nextcard.width,q))
        h=self.card.height
        assert h==self.nextcard.height==168
        # Keep both rounded end caps and the tail at their native radius.
        base=self.card
        card=Image.new("RGBA",(w,h),"white")
        card.paste(base.crop((0,0,49,h)),(0,0))
        card.paste(base.crop((base.width-49,0,base.width,h)),(w-49,0))
        card.paste((255,255,255,255),(43,16,w-24,h-16))
        plate=Image.new("RGB",(w,h),"white")
        for line,(top,bottom) in enumerate(((13,85),(85,153))):
            dt=t-.43*line
            old,_=self.glyphs(self.card,line)
            ink,_=self.glyphs(self.nextcard,line)
            band=Image.new('RGB',(ink.width+11,bottom-top),'white')
            # The travelling front replaces the previous text in place.
            y=np.arange(bottom-top,dtype=float)[:,None]
            f=clamp(dt/.395)
            edge=-16+f*113
            alpha=np.clip((y-edge+15)/30,0.,1.)
            keep=Image.fromarray(np.uint8(255*alpha)).resize(old.size)
            band.paste((0,0,0),(7,0,7+old.width,old.height),ImageChops.multiply(old,keep))
            u=clamp((dt-.125)/1.01)
            if u>0:
                def flight(v):
                    v=clamp(v)
                    return -33.*(1-progress(v,0,.79))
                def moved(v):
                    return ink.transform(band.size,Image.Transform.AFFINE,
                                         (1,0,-7,0,1,-flight(v)),B)
                # Several delayed, increasingly diffuse impressions of the
                # same alpha form the tail. There is no glow on the bubble.
                main=moved(u)
                energy=progress(u,.05,.31)*(1-progress(u,.57,.97))
                colors=[(43,242,255),(0,218,255),(31,142,255),(90,72,255)]
                if paint and energy>0:
                    for delay,blur,weight,color in zip((.255,.18,.11,.055),(5.2,3.8,2.1,1.3),(.38,.51,.61,.48),colors):
                        ghost=moved(u-delay).filter(ImageFilter.GaussianBlur(blur))
                        band.paste(color,(0,0,*band.size),attenuate(ghost,weight*energy))
                    halo=main.filter(ImageFilter.GaussianBlur(4.5))
                    band.paste((12,197,255),(0,0,*band.size),attenuate(halo,.42*energy))
                rgb=[(0,220,255),(0,184,255),(37,70,255),(30,14,142),(0,0,0)]
                color=tuple(round(np.interp(u,[0,.34,.58,.72,.92],c)) for c in zip(*rgb))
                band.paste(color if paint else (0,0,0),(0,0,*band.size),attenuate(main,progress(u,.055,.32)))
            # Clip after blurring. The masks have zero coverage beyond the
            # text row and feather only inside its first and last few pixels.
            fade=np.clip(np.minimum(y,bottom-top-1-y)/8,0,1)
            matte=Image.fromarray(np.uint8(255*fade)).resize(band.size)
            plate.paste(band,(29,top),matte)

        for src,alpha in ((self.card,1-progress(t,.22,.52)),(self.nextcard,progress(t,.70,1.15))):
            _,end=self.glyphs(src,1)
            stamp=src.crop((end,90,src.width-20,h-15)).convert("RGB")
            plate.paste(stamp,(w-stamp.width-20,90),Image.new("L",stamp.size,round(alpha*255)))

        # Neither the glyph layer nor its blur can touch the outline, tail or
        # outer wallpaper. The timestamp is independent and remains grey.
        interior=(32,11,w-16,h-10)
        ink=plate.crop(interior)
        # Keep the native rounded outline intact even at the two end caps.
        card.paste(ink,interior,mask(ink.size,21))
        return card

    def reveal(self,t):
        if t<=0: return self.ed
        if t>=1.54: return self.orig
        card=self.inside(t)
        x,y=self.a[:2]
        bg=self.ed.copy()
        bg.paste(card,(x,y),card.getchannel('A'))
        return blend(blend(self.ed,bg,progress(t,0,.08)),self.orig,progress(t,1.42,1.54))

    def frame(self,t):
        if t<1.65: return self.typing(t)
        if t<4.405: return self.lift(t)
        if t<6.0: return self.reveal(t-4.45)
        if t<8.05: return self.orig
        return self.ending(t)

    def ending(self,t):
        if t<8.48:
            # Slide in the native contact sheet and its navigation controls.
            q=progress(t,8.05,8.48)
            return self.navigate(self.orig,self.profile,q)
        if t<8.83: return self.profile
        if t<9.2:
            q=progress(t,8.83,9.20)
            out=self.profile.copy()
            area=(468,979,1200,2175)
            sheet=self.actions.crop(area).convert('RGBA')
            sheet.putalpha(mask(sheet.size,102))
            place(out,sheet,468,979,.60+.40*q,progress(q,0,.53),(.83,0))
            return blend(out,self.actions,progress(q,.985,1))
        if t<9.75: return self.actions
        if t<9.96: return blend(self.actions,self.profile,progress(t,9.75,9.96))
        if t<10.35 or t>=10.99 and t<11.29:
            entering=t<10.35
            q=progress(t,9.96,10.35) if entering else 1-progress(t,10.99,11.29)
            under=self.profile if entering else self.after
            out=blend(under,Image.new("RGB",SIZE,"#17171b"),.205*q)
            sheet=self.confirm.crop((151,1095,1055,1686)).convert('RGBA')
            sheet.putalpha(mask(sheet.size,113))
            place(out,sheet,151,1095,.85+.15*q,progress(q,0,.8))
            return blend(out,self.confirm,progress(q,.975,1))
        if t<10.99: return self.confirm
        if t<11.6: return self.after
        if t<12.01: return self.navigate(self.final,self.after,1-progress(t,11.6,12.01))
        return self.final

    @staticmethod
    def navigate(base,page,q):
        x=round((1-q)*1206)
        underneath=ImageChops.offset(base,-round(q*237),0)
        out=Image.blend(underneath,Image.new("RGB",SIZE,"black"),.16*q)
        out.paste(page,(x,0))
        out.paste(blend(base.crop((0,0,1206,137)),page.crop((0,0,1206,137)),q),(0,0))
        return out

# Times are editorial contact times. Positions are measured by the UI test.
CUES=dict(message=1.78, original=3.88, profile=8.0, more=8.79, block=9.7, confirm=10.94, back=11.55)
READ_HOLD=49
CUT=454+READ_HOLD
END=781+READ_HOLD
for key in list(CUES):
    if CUES[key]>6.35:
        CUES[key]+=READ_HOLD/FPS

class Stage:
    def __init__(self,src,showtime,work):
        sys.path.insert(0,str(showtime/'scripts'))
        from compose_pilot import prepare, load_config
        from gesture_timing import gesture_frame_map
        self.work=work
        self.work.mkdir(parents=True,exist_ok=True)
        config=load_config(showtime/'profiles/telegram-product.json','full')
        catalog=showtime/'assets/showtime/phones.json'
        model=next(d for d in json.loads(catalog.read_text())['phones'] if d['id']=='iphone-18-pro-silver')
        config['device'].update(model)
        config['device'].update(source=str(catalog.parent/model['source']),top=144,left=849,width=1350)
        config['canvas'].update(width=3048,height=3048)
        tap=config['tap']
        tap.update(maximum_diameter_fraction=.246,backdrop_sigma=16)
        # Native-density Showtime layers. Apply lens and downsample only once.
        if not (work/'geometry.json').exists():
            geom=prepare(config,work)
        else:
            geom=json.loads((work/'geometry.json').read_text())
        self.x,self.y,w,h=geom['screen']
        assert (w,h)==SIZE
        self.shell=Image.open(work/'device-layer.png').convert("RGBA")
        self.bg=Image.open(work/'background.png').convert('RGB')
        self.mask=Image.open(work/'screen-mask.png').convert('L')
        self.rings={}
        self.tint=tuple(tap['tint_rgb'])
        self.alpha=tap['native_opacity_peak']
        diam=round(w*tap['maximum_diameter_fraction']*1080/750)
        self.rasters=[]
        for i in range(tap['frames']):
            m=Image.open(tap['sequence']%i).getchannel('A')
            self.rasters.append(m.resize((diam,diam),L))
        data=json.loads((src/'actions.json').read_text())
        gestures=[]
        for ev in data['events']:
            name=ev['id']
            if name not in CUES: continue
            ev['time']=CUES[name]
            if name=='message':
                ev.update(hold_seconds=.47,hold_timing='hid_dispatch_estimate')
            gestures.append(ev)
            frames,_=gesture_frame_map(ev,tap['frames'],tap['anchor_frame'])
            for offset,i in enumerate(frames):
                f=round(ev['time']*FPS)-tap['anchor_frame']+offset
                self.rings[f]=(self.x+3*ev['x'],self.y+3*ev['y'],i)
        assert set(e['id'] for e in gestures)==set(CUES)
        (work/'events.json').write_text(json.dumps(dict(events=gestures,coordinate_space=data['coordinate_space']),indent=2))
        (work/'profile.json').write_text(json.dumps(config,indent=2))
        self.scene=Scene(src)
        self.cache=None
        self.source=None
        self.shell_alpha=self.shell.getchannel("A")
        # A punched-out foreground allows the real glass and island to occlude the display.
        self.base=self.bg.copy()
        self.base.paste(self.shell,(0,0),self.shell_alpha)
        screen_region=(self.x,self.y,self.x+w,self.y+h)
        self.mask=ImageChops.multiply(self.mask,ImageOps.invert(self.shell_alpha.crop(screen_region)))

    def camera(self,t):
        # Keep the draft in view, then guide attention to the first menu item.
        approach=progress(t,.06,2.65)
        close=progress(t,3.14,5.18)
        back=progress(t,6.20,7.50)
        scale=1+(.78*approach+1.05*close)*(1-back)
        cx=1524-(120*approach+158*close)*(1-back)
        cy=1524+(20*approach+66*close-83*math.sin(math.pi*progress(t,1.56,4.30)))*(1-back)
        return cx,cy,scale

    def composite(self,n):
        t=n/FPS
        real_t=t
        if t>=6.35: t=max(6.35,t-READ_HOLD/FPS)
        screen=self.scene.frame(t)
        if screen is not self.source:
            self.cache=self.base.copy()
            self.cache.paste(screen,(self.x,self.y),self.mask)
            self.source=screen
        im=self.cache
        cx,cy,z=self.camera(t)
        z+=.051*progress(real_t,5.04,7.27)*(1-progress(t,6.20,7.50))
        half=1524/z
        rect=(cx-half,cy-half,cx+half,cy+half)
        # Render the supplied After Effects touch alpha at the measured contact point.
        if n in self.rings:
            x,y,i=self.rings[n]
            ring=self.rasters[i]
            im=im.copy()
            r=ring.width//2
            left,top=round(x)-r,round(y)-r
            patch=im.crop((left,top,left+ring.width,top+ring.height))
            soft=patch.filter(ImageFilter.GaussianBlur(16))
            patch.paste(soft,(0,0),ring.point(lambda p:min(255,round(p/self.alpha))))
            patch.paste(self.tint,(0,0,ring.width,ring.height),ring)
            im.paste(patch,(left,top))
        return im.resize((1920,1920),L,box=rect)

def render(stage,out):
    out.mkdir(exist_ok=True,parents=True)
    file=out/'Show-Original-Story.mp4'
    args=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-s','1920x1920','-pix_fmt','rgb24','-r','60','-i','-',
        '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
        '-c:v','libx264','-preset','veryfast','-crf','14','-threads','6','-bf','0','-force_key_frames',str(CUT/FPS),'-an','-movflags','+faststart',str(file)]
    with subprocess.Popen(args,stdin=subprocess.PIPE) as encoder:
        local=threading.local()
        def compose(frame):
            if not hasattr(local,'stage'):
                local.stage=copy.copy(stage)
            return local.stage.composite(frame).tobytes()
        # Isolate frame caches per worker. Bound the raw-frame queue.
        with ThreadPoolExecutor(max_workers=4) as pool:
            from collections import deque
            pending=deque()
            for i in range(END):
                if i%60==0: print('Second',i//60,flush=True)
                pending.append(pool.submit(compose,i))
                if len(pending)>=7:
                    encoder.stdin.write(pending.popleft().result())
            for f in pending:
                encoder.stdin.write(f.result())
        encoder.stdin.close()
        if encoder.wait(): raise RuntimeError("H.264 encode failed")
    subprocess.run(['ffmpeg','-v','error','-y','-i',str(file),'-frames:v',str(CUT),'-c','copy','-movflags','+faststart',str(out/'Show-Original.mp4')],check=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('take',type=Path)
    parser.add_argument('--showtime',type=Path,default=Path('showtime'))
    parser.add_argument('--out',type=Path,default=Path('exports'))
    parser.add_argument('--preview',nargs='+',type=float)
    args=parser.parse_args()
    stage=Stage(args.take,args.showtime.resolve(),args.out/'stage')
    if args.preview:
        for i,t in enumerate(args.preview):
            stage.composite(round(t*60)).resize((600,600),L).save(args.out/f'shot{i:02d}.png')
    else:
        render(stage,args.out)
