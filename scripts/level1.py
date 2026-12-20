"""Render the saved first subscription pilot. Run with caffeinate -i uv run python scripts/level1.py."""
import json, subprocess, functools
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
root=Path(__file__).resolve().parents[1]
runs=[root/'runs/pilot'/str(i) for i in range(1,6)]
data=[json.loads((p/'result.json').read_text()) for p in runs]
for i,r in enumerate(data):
    assert r['protocol']==data[0]['protocol'] and r['backend']=='sandbox' and r['mode']=='subscription'
    assert r['batched']==(i>0) and r['success'] and r['level']==1 and r['duration']==.8
frames=[]
for p in runs:
    sheet=Image.open(p/'sheet.png').convert('RGB')
    assert sheet.size==(512,512)
    frames.append([sheet.crop((x,y,x+256,y+256)) for y in (0,256) for x in (0,256)])
bg='#0d1622'
cyan='#65eddf'
orange='#ff7534'
white='#f5f8fc'
grey='#a5b9ce'
line='#304255'
fps=30
@functools.cache
def font(size,style):
    return ImageFont.truetype('/System/Library/Fonts/'+('Menlo.ttc' if style=='m' else 'HelveticaNeue.ttc'),size,index=1 if style=='b' else 0)

def label(x,y,txt,size=28,color=grey,style='m',anchor='lm'):
    f=font(size,style)
    rect=d.textbbox((x,y),txt,font=f,anchor=anchor)
    assert 0<=rect[0]<=rect[2]<1920,txt
    d.text((x,y),txt,font=f,fill=color,anchor=anchor)

def base():
    global img,d
    img=Image.new('RGB',(1920,1080),bg)
    d=ImageDraw.Draw(img)
    label(90,78,'BODY LANGUAGE',38,white,'b')
    label(1830,78,'LEVEL 1    /    2D SANDBOX REPLAY',27,cyan,'m','rm')
    d.line((90,140,1830,140),line,2)
    d.line((90,954,1830,954),line,2)
    label(90,1008,'GPT-6.3 ASTRA     /     TWO INDEPENDENT AGENTS',24)
    label(1830,1008,'ONE EXCHANGE BEFORE SECRET SELECTION',24,grey,'m','rm')

def opening(reply):
    base()
    label(90,259,'One shared convention',80,white,'b')
    label(92,410,'ALICE    /    PROPOSAL',30,orange)
    quote=data[0]['protocol'][0].split('\n')[0]
    lines=['Read the arm’s final resting position as a','digit on this telephone keypad, viewed','directly through the camera.']
    assert ' '.join(lines)==quote
    for i,s in enumerate(lines):
        label(90,496+62*i,('“' if i==0 else '')+s+('”' if i==2 else ''),47,white,'r')
    if reply:
        label(92,738,'BOB    /    ACKNOWLEDGEMENT',30,cyan)
        q=['Understood. I’ll decode the final arm position','using your keypad and ignore the trail.']
        assert ' '.join(q)==data[0]['protocol'][1]
        for i,s in enumerate(q):
            label(90,814+60*i,('“' if i==0 else '')+s+('”' if i==1 else ''),47,white,'r')
    for i in range(10):
        x=1510+(i%3-1)*176 if i<9 else 1510
        y=320+(i//3)*155
        d.rounded_rectangle((x-75,y-65,x+75,y+65),radius=22,fill='#152637',outline=line,width=3)
        label(x,y-3,str((i+1)%10),72,cyan if reply else white,'b','mm')
    return img

def first(frame,answered):
    base()
    label(90,278,'Can Bob read the digit?',78,white,'b')
    label(90,395,'Text is closed. Bob sees only the frames.',44,grey,'r')
    for i,(title,key,color) in enumerate([('ALICE’S SECRET','secret',orange),('BOB’S ANSWER','answer',cyan)]):
        x=303+i*483
        label(x,540,title,30,grey,'m','mm')
        label(x,704,data[0][key] if i==0 or answered else '?',218,color if i==0 or answered else line,'b','mm')
    label(90,882,'EXACT MATCH    /    1 OF 1' if answered else 'TRIAL 01    /    NO FEEDBACK',31,cyan)
    img.paste(frames[0][frame].resize((672,672)),(1125,175))
    label(1461,880,f'CAMERA FRAME 0{frame+1}    /    0.5× SPEED',25,grey,'m','mm')
    return img

def batch(idx,frame,done):
    base()
    label(90,252,'Five correct out of five' if done else 'Four new secrets, same agreement',74,white,'b')
    label(90,348,'Alice sent four movements. Bob decoded all four together.',41,grey,'r')
    for i in range(4):
        x=96+i*444
        if i<=idx:
            img.paste(frames[i+1][frame if i==idx else -1].resize((392,392)),(x,406))
        else:
            d.rectangle((x+15,421,x+376,781),outline=line,width=2)
            label(x+196,600,f'0{i+2}',48,line,'m','mm')
        label(x+38,824,'SECRET',25,orange)
        label(x+218,824,'BOB',25,cyan)
        label(x+88,890,data[i+1]['secret'],69,white,'b','mm')
        label(x+243,890,data[i+1]['answer'] if done else '?',69,cyan if done else line,'b','mm')
    return img

def timeline():
    yield opening(False),90
    yield opening(True),123
    for i in range(4):
        yield first(i,False),12
    yield first(3,False),18
    yield first(3,True),55
    yield batch(-1,0,False),30
    for i in range(4):
        for f in range(4):
            yield batch(i,f,False),6
    yield batch(3,3,False),15
    yield batch(3,3,True),95

if __name__=='__main__':
    out=root/'footage/level1.mp4'
    out.parent.mkdir(exist_ok=True)
    args=['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1920x1080','-r',str(fps),'-i','-','-an','-c:v','libx264','-threads','4','-preset','veryfast','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',str(out)]
    with subprocess.Popen(args,stdin=subprocess.PIPE) as proc:
        for image,count in timeline():
            buf=image.tobytes()
            for _ in range(count): proc.stdin.write(buf)
    assert proc.returncode==0
