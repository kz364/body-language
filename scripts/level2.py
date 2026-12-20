"""Run with caffeinate -i uv run python scripts/level2.py from the project root."""
import json, sys, subprocess
from pathlib import Path
from functools import cache
from PIL import Image, ImageFont, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sandbox import inspect_segment

r=json.loads(Path('runs/pilot/8/result.json').read_text())
assert r['masked'] and r['success'] and r['answer']=='4'
bg='#0d1622'
mint='#65eddf'
orange='#ff7534'
white='#f4f8ff'
grey='#a5b9ce'
rule='#304456'
@cache
def font(size,weight):
    return ImageFont.truetype('/System/Library/Fonts/'+('Menlo.ttc' if weight=='mono' else 'HelveticaNeue.ttc'),size,index=int(weight=='bold'))

def frame(t):
    im=Image.new('RGB',(1920,1080),bg)
    d=ImageDraw.Draw(im)
    def label(x,y,s,size,color=white,weight='regular',anchor='lm'):
        f=font(size,weight)
        box=d.textbbox((x,y),s,font=f,anchor=anchor)
        assert box[0]>=80 and box[2]<=1840,(s,box)
        d.text((x,y),s,font=f,anchor=anchor,fill=color)
    def mono(x,y,s,size=26,color=grey,anchor='lm'):
        label(x,y,s,size,color,'mono',anchor)
    label(90,78,'BODY LANGUAGE',38,white,'bold')
    mono(1830,78,'LEVEL 2    /    2D SANDBOX REPLAY',27,mint,'rm')
    d.line((90,140,1830,140),rule,2)
    start=3.5
    elapsed=min(max(t-start,0),r['duration'])
    done=t>=start+r['duration']
    path=[r['path'][0]]
    used=0
    covered=set()
    for x,y,seconds in r['executed'][0]:
        a,b=path[-1]
        p=min(1,(elapsed-used)/seconds)
        xy=a+(x-a)*p,b+(y-b)*p
        inspect_segment(covered,r['grid'],r['radius'],path[-1],xy)
        path.append(xy)
        used+=seconds
        if used>=elapsed: break
    if done:
        assert covered==set(map(tuple,r['covered']))
    fraction=len(covered)/1600
    mono(90,194,'INSPECTION   /   40 × 40')
    mono(850,194,f'{elapsed:04.2f} s',28,mint,'rm')
    for i in range(40):
        for j in range(40):
            x,y=90+19*i,236+19*(39-j)
            d.rectangle((x,y,x+16,y+16),'#176064' if (i,j) in covered else '#1b2b3c')
    pixels=[(round(90+760*x),round(996-760*y)) for x,y in path]
    d.line(pixels,fill=mint,width=5,joint='curve')
    x,y=pixels[-1]
    d.circle(pixels[0],radius=7,fill=mint)
    d.circle((x,y),radius=61,outline=orange,width=3)
    d.circle((x,y),radius=15,fill=orange,outline=bg,width=3)
    X=950
    mono(X,194,'GPT-6.3 ASTRA    /    ONE EXCHANGE',26,mint)
    label(X,276,'A digit in the scan',76,white,'bold')
    if done:
        lines=['Alice went to the bottom left and swept','horizontally. Bob decoded the digit from images.']
    else:
        lines=['Alice must inspect 85% of the surface.','Bob sees only motion. Watch the first sweep.']
    for i,line in enumerate(lines): label(X,363+i*48,line,38)
    mono(X,505,'FIRST CORNER')
    mono(1450,505,'HORIZONTAL',26,grey,'mm')
    mono(1735,505,'VERTICAL',26,grey,'mm')
    d.line((X,538,1830,538),rule,2)
    for i,name in enumerate(('Top left','Top right','Bottom left','Bottom right')):
        y=578+i*54
        chosen=i==2 and elapsed>=.61
        if chosen: d.rounded_rectangle((X-12,y-25,1830,y+25),radius=7,fill='#1c383e')
        label(X,y,name,34,mint if chosen else white,'bold' if chosen else 'regular')
        for j,pos in enumerate((1450,1735)):
            match=chosen and j==0 and elapsed>=.9
            if match:d.rounded_rectangle((pos-30,y-24,pos+30,y+24),radius=7,fill=orange)
            label(pos,y,str(i*2+j),36,bg if match else white,'bold','mm')
    mono(X,802,'Straight up = 8     /     Straight down = 9',25)
    d.line((X,855,1830,855),rule,2)
    for x,title,val,c in [(X,'COVERAGE',f'{fraction:.2%}',mint),(1300,'SECRET',r['secret'] if done else '–',orange),(1560,'BOB',r['answer'] if t>=10.6 else '–',mint)]:
        mono(x,902,title)
        label(x,974,val,64,c,'bold')
    if t>=10.6: label(1625,975,'Match',40,mint,'bold')
    return im

if __name__=='__main__':
    out=Path('footage/level2.mp4')
    out.parent.mkdir(exist_ok=True)
    if '--preview' in sys.argv:
        for t in (0,5,12):frame(t).resize((960,540)).save(f'/tmp/level2-test-{t}.png')
    else:
        with subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pixel_format','rgb24','-video_size','1920x1080','-framerate','30','-i','-','-c:v','libx264','-threads','4','-preset','fast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],stdin=subprocess.PIPE) as proc:
            for i in range(450):
                if i==0 or 105<=i<=298 or i==318: data=frame(i/30).tobytes()
                proc.stdin.write(data)
        assert proc.returncode==0
