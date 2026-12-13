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
    m[:,54:-54]=255
    m[-18:,54:-54]=255
    # Remove the old wallpaper's green fringe at antialiased edges.
    arr[m<255,:3]=255
    arr[-20:,:49,:3]=255
    arr[-20:,-49:,:3]=255
    layer=Image.fromarray(arr)
    layer.putalpha(Image.fromarray(m.astype('uint8')))
    return layer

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

        print('Bubble locations',self.a,self.b,flush=True)
        self.card=bubble(self.ed,self.a)
        self.nextcard=bubble(self.orig,self.b)
        self.ready=get("00-ready")
        self.drafts=[self.ready]+[get(p.stem) for p in sorted(src.glob("draft-*.png"))]
        self.steps=[.17,.251,.339,.451,.599,.678,.755,.834,.92,1.005,1.123]
        self.prepare_draft()
        self.stage_chat()
        self.profile=get("04-profile")
        self.actions=get("05-actions").crop((477,1006,1158,2151)).convert("RGBA")
        self.actions.putalpha(mask(self.actions.size,89))
        self.confirm=get("06-confirm")
        self.after=get("07-after")
        self.letters=self.split_letters()

    def stage_chat(self):
        # The blocked chat gives us a keyboard-free native background. Fill
        # only the area behind the moving message and the new input field.
        self.chat=self.final.copy()
        region=(0,2185,1206,2550)
        sample=self.final.crop((0,1600,1206,1965))
        detail=np.asarray(sample,dtype=float)-np.asarray(sample.filter(ImageFilter.GaussianBlur(10)))
        top=self.final.crop((0,2184,1206,2185)).resize(sample.size)
        low=self.final.crop((0,2550,1206,2551)).resize(sample.size)
        ramp=Image.linear_gradient("L").resize(sample.size)
        body=Image.composite(low,top,ramp).filter(ImageFilter.GaussianBlur(17))
        clean=Image.fromarray(np.uint8(np.clip(np.asarray(body)+detail,0,255)))
        matte=Image.new('L',sample.size)
        ImageDraw.Draw(matte).rectangle((-40,9,800,354),fill=255)
        self.chat.paste(clean,region,matte.filter(ImageFilter.GaussianBlur(5)))
        def compose_bar(frame):
            out=self.chat.copy()
            for rect in ((22,1493,146,1616),(160,1493,1184,1616)):
                obj=frame.crop(rect)
                out.paste(obj,(rect[0],rect[1]+924),mask(obj.size,61))
            return out
        self.ready=compose_bar(self.ready)
        self.ed=compose_bar(self.ed)
        self.box=(180,2424,910,2532)
        self.ed.paste(self.fields[-1],self.box)
        self.ed.paste((0,136,255),(176+self.pens[-1],2424,185+self.pens[-1],2532),self.cursor_alpha)
        self.soft=self.ed.resize((201,437),L).filter(ImageFilter.GaussianBlur(6)).resize(SIZE,B)
        self.soft=blend(self.soft,Image.new("RGB",SIZE,"#204e30"),.12)
        self.panel=self.menu.crop((36,1251,756,2081)).convert("RGBA")
        self.panel.putalpha(mask(self.panel.size,85))
        self.panel_shadow=Image.new('L',(960,1070))
        self.panel_shadow.paste(self.panel.getchannel('A'),(120,120))
        self.panel_shadow=self.panel_shadow.filter(ImageFilter.GaussianBlur(43))
        self.base=self.ed.copy()
        self.draw_card(self.base,self.card)
        self.orig=self.ed.copy()
        self.draw_card(self.orig,self.nextcard)

    @staticmethod
    def draw_card(out,card,y=2207,s=1):
        place(out,card,15,y,s)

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
        print('Reconstructed insertion positions',self.pens)
        if min(np.diff(self.pens))<0:
            raise ValueError("Inconsistent typing sequence")
        self.drafts.clear()

    def typing(self,t):
        i=sum(t>=s for s in self.steps)
        out=self.ed.copy() if i else self.ready.copy()
        q=progress(t,self.steps[i-1],self.steps[i-1]+.050) if i else 1
        field=blend(self.fields[max(0,i-1)],self.fields[i],q)
        out.paste(field,self.box)
        if i and t<.316:
            v=progress(t,.17,.316)
            box=(921,2410,1206,2552)
            out.paste(blend(self.ready.crop(box),self.ed.crop(box),v),box)
        x=mix(self.pens[max(0,i-1)],self.pens[i],q)
        out.paste((0,136,255),(176+round(x),2424,185+round(x),2532),self.cursor_alpha)
        self.draw_card(out,self.card)
        return out

    def lift(self,t):
        opening=t<3.93
        q=progress(t,2.035,2.545) if opening else 1-progress(t,3.93,4.405)
        enter=progress(t,2.095,2.58) if opening else 1-progress(t,3.93,4.28)
        out=blend(self.ed,self.soft,progress(q,0,.91)).copy()
        scale=1-.033*progress(t,1.78,2.04)*(1-progress(t,2.04,2.31))
        y=mix(2207,1428,q)
        if enter>0:
            s=.84+.16*enter+.012*math.sin(math.pi*enter)
            px,py=36,y+192+(1-enter)*12
            out.paste((25,45,33),(px-120,round(py)-99,px+840,round(py)+971),
                      attenuate(self.panel_shadow,enter*.24))
            panel=self.panel
            if 3.78<t<4.2:
                p=progress(t,3.78,3.9)*(1-progress(t,3.93,4.2))
                panel=panel.copy()
                panel.paste((50,25,61,255),(0,173,720,301),Image.new('L',(720,128),round(p*25)))
            place(out,panel,px,py,s,progress(enter,.01,.89),(.14,0))
        self.draw_card(out,self.card,y,scale)
        return out

    @staticmethod
    def glyphs(card, line):
        # Preserve the independently rendered grey timestamp.
        a=np.asarray(card)
        y0,y1=((13,85),(85,153))[line]
        cols=np.where((a[y0:y1,:,0]<85).any(axis=0))[0]
        end=int(cols[-1])+4
        return ImageOps.invert(card.crop((36,y0,end,y1)).convert("L")), end

    def split_letters(self):
        # The fixture has no touching glyphs. Cut between adjacent runs,
        # retaining the full antialiased edge from the simulator.
        letters=[]
        offset=0
        for line,string in enumerate(("This looks like a template.","Did you even try?")):
            ink,_=self.glyphs(self.nextcard,line)
            xs=np.flatnonzero((np.asarray(ink)>156).any(axis=0))
            runs=np.split(xs,np.where(np.diff(xs)>1)[0]+1)
            ids=[offset+i for i,c in enumerate(string) if c!=" "]
            if len(ids)!=len(runs):
                raise ValueError("Check capture text and glyph placement")
            splits=[0]+[(int(a[-1])+int(b[0])+1)//2 for a,b in zip(runs,runs[1:])]+[ink.width]
            for i,left,right in zip(ids,splits,splits[1:]):
                letters.append((i,36+left,(13,85)[line],ink.crop((left,0,right,ink.height))))
            offset+=len(string)+1
        return letters

    def inside(self,t):
        """One fixed layout. Resolve the incoming glyphs in reading order."""
        if t<=0: return self.card
        if t>=1.46: return self.nextcard
        w=round(mix(self.card.width,self.nextcard.width,progress(t,0,.66)))
        h=self.card.height
        assert h==self.nextcard.height==168
        card=Image.new('RGBA',(w,h),'white')
        card.paste(self.card.crop((0,0,49,h)),(0,0))
        card.paste(self.card.crop((self.card.width-49,0,self.card.width,h)),(w-49,0))
        card.paste((255,255,255,255),(43,16,w-24,h-16))
        plate=Image.new("RGB",(w,h),"white")
        for line,top in enumerate((13,85)):
            old,_=self.glyphs(self.card,line)
            plate.paste('black',(36,top,36+old.width,top+old.height),attenuate(old,1-progress(t,0,.19)))
        # Retain the time in place. Only the "edited" qualifier goes away.
        end=self.nextcard.width-171  # 7:44 AM, measured from the right cap
        stamp=self.nextcard.crop((end,90,self.nextcard.width-20,h-15)).convert("RGB")
        plate.paste(stamp,(w-stamp.width-20,90))
        _,start=self.glyphs(self.card,1)
        stop=self.card.width-20-stamp.width
        qualifier=self.card.crop((start,90,stop,h-15)).convert("RGB")
        plate.paste(qualifier,(w-20-stamp.width-qualifier.width,90),
                    Image.new("L",qualifier.size,round(255*(1-progress(t,0,.22)))))
        glyphs=Image.new("L",(w,h))
        for i,x,y,g in self.letters:
            age=t-.16-.024*i
            if age<=0: break
            if age>=.22:
                glyphs.paste(g,(x,y))
                continue
            # Same timing as InteractiveTextComponent. The sharp text and
            # each partial glyph are derived from a single native layout.
            motion=progress(age,0,.20)
            scale=.58+.42*(1-(1-clamp(age/.20))**2)
            blur=6*(1-progress(age,0,.22))
            tw,th=g.size
            sub=g.transform((tw+36,th+36),Image.Transform.AFFINE,
                  (1/scale,0,tw/2-(tw/2+18)/scale,
                   0,1/scale,th/2-(th/2+18*motion)/scale),B)
            sub=attenuate(sub.filter(ImageFilter.GaussianBlur(blur)),min(1.0,age/.15))
            box=(x-18,y-18,x+tw+18,y+th+18)
            glyphs.paste(ImageChops.lighter(glyphs.crop(box),sub),box)
        plate.paste('black',(0,0,w,h),glyphs)
        interior=(32,9,w-16,h-9)
        ink=plate.crop(interior)
        card.paste(ink,interior,mask(ink.size,21))
        return card

    def reveal(self,t):
        if t<=0: return self.base
        if t>=1.46: return self.orig
        out=self.ed.copy()
        self.draw_card(out,self.inside(t))
        return out

    def frame(self,t):
        if t<1.20: return self.typing(t)
        if t<1.78: return self.base
        if t<4.405: return self.lift(t)
        if t<7.11: return self.reveal(t-4.45)
        if t<8.05: return self.orig
        return self.ending(t)

    def ending(self,t):
        if t<8.48:
            # Slide in the native contact sheet and its navigation controls.
            q=progress(t,8.05,8.48)
            return self.navigate(self.orig,self.profile,q)
        if t<8.83: return self.profile
        if t<9.96:
            q=progress(t,8.83,9.20)*(1-progress(t,9.75,9.96))
            out=self.profile.copy()
            place(out,self.actions,477,1006,.75+.25*q,progress(q,0,.64),(.83,0))
            return out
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
READ_HOLD=31
CUT=454+READ_HOLD
END=781+READ_HOLD
for key in list(CUES):
    if CUES[key]>6.05:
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
        model=next(d for d in json.loads(catalog.read_text())['phones'] if d['id']=='iphone-18-pro-black')
        config['device'].update(model)
        config['device'].update(source=str(catalog.parent/model['source']),top=144,left=849,width=1350)
        config['canvas'].update(width=3048,height=3048)
        config['background'].update(id='meadow',palette=['#e9efcf','#cce6d2','#e1eac2','#c5e3cd'],
                                    palette_note='Soft green and cream')
        tap=config['tap']
        tap.update(maximum_diameter_fraction=.175,backdrop_sigma=16,tint_rgb=[173,202,229])
        # Native-density Showtime layers. Apply lens and downsample only once.
        if not (work/'geometry.json').exists() or not (work/'profile.json').exists() or json.loads((work/'profile.json').read_text())!=config:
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
            offsets=dict(message=924,original=369)
            ev['y']+=offsets.get(name,0)/3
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

    def composite(self,n):
        t=n/FPS
        if t>=6.05: t=max(6.05,t-READ_HOLD/FPS)
        screen=self.scene.frame(t)
        if screen is not self.source:
            self.cache=self.base.copy()
            self.cache.paste(screen,(self.x,self.y),self.mask)
            self.source=screen
        im=self.cache
        # Dolly into the bottom of the chat and let it settle before the
        # reveal. Keep every glyph on a stable baseline during playback.
        enter=progress(t,.02,1.66)
        focus=progress(t,2.38,4.36)
        leave=progress(t,6.12,7.53)
        level=(.59*enter+.42*focus)*(1-leave)
        side=3048/(1+level)
        bottom=3048-(159*enter+28*focus)*(1-leave)
        cx=1524-54*focus*(1-leave)
        rect=(cx-side/2,bottom-side,cx+side/2,bottom)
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
