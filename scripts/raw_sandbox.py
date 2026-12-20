"""Export and verify all stored sandbox replay frames, without overlays or retiming."""
from pathlib import Path
from PIL import Image, ImageSequence
import json, subprocess
root=Path(__file__).resolve().parents[1]
out=root/'footage/raw/sandbox'
out.mkdir(parents=True,exist_ok=True)
(out/'quicktime').mkdir(exist_ok=True)
notes=['# Original 2D sandbox replays','','Each silent MP4 contains every frame of the corresponding saved replay, in order, at 256 × 256 and 5 fps. Lossless H.264 RGB preserves the original pixels, including the built-in fading trail. No overlays or transitions were added. These are GPT-6.3 Astra subscription pilots. For QuickTime and standard video editors use the matching H.264 YUV 4:2:0 copies in [quicktime](quicktime/). These have the same resolution, frame order and timing with slight color conversion.','','| File | Level | Secret | Bob | Frames | Clip length | Description |','|---|---|---|---:|---:|---:|---|']
for i in range(1,10):
    source=root/'runs/pilot'/str(i)
    r=json.loads((source/'result.json').read_text())
    assert r['backend']=='sandbox' and r.get('fps',5)==5
    with Image.open(source/'replay.gif') as im:
        assert im.size==(256,256) and im.info['duration']==200
        frames=[f.convert('RGB').tobytes() for f in ImageSequence.Iterator(im)]
    raw=b''.join(frames)
    target=out/f'pilot-{i:02}.mp4'
    subprocess.run(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','256x256','-r','5','-i','-','-an','-c:v','libx264rgb','-crf','0','-movflags','+faststart',target],input=raw,check=True)
    check=subprocess.check_output(['ffmpeg','-loglevel','error','-i',target,'-pix_fmt','rgb24','-f','rawvideo','-'])
    assert check==raw
    stream=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',target]))['streams'][0]
    assert stream['avg_frame_rate']=='5/1' and int(stream['nb_frames'])==len(frames)
    compatible=out/'quicktime'/target.name
    subprocess.run(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','256x256','-r','5','-i','-','-an','-c:v','libx264','-profile:v','high','-pix_fmt','yuv420p','-crf','10','-movflags','+faststart',compatible],input=raw,check=True)
    qt=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',compatible]))['streams'][0]
    assert qt['pix_fmt']=='yuv420p' and qt['avg_frame_rate']=='5/1' and int(qt['nb_frames'])==len(frames)
    assert len(subprocess.check_output(['ffmpeg','-loglevel','error','-i',compatible,'-pix_fmt','rgb24','-f','rawvideo','-']))==len(raw)
    desc=('First digit under the shared telephone keypad agreement.' if i==1 else
          'Same keypad agreement. Bob decoded pilots 02–05 together.' if i<=5 else
          'Inspection covered 100% of the grid, followed by a separate final-position signal.' if i==6 else
          'Fresh pair and independently negotiated keypad.' if i==7 else
          'Masked inspection. The first corner and sweep direction carry the digit. Coverage reached 85.06%.' if i==8 else
          'Masked inspection with one feedback bit. Bob read the initial approach, signaled ON, and decoded 0. Coverage reached 85.125%.')
    notes.append(f"| [{target.name}]({target.name}) | {r['level']} | {r['secret']} | {r['answer']} | {len(frames)} | {len(frames)/5:.1f} s | {desc} |")
    print(target.name,len(frames),'frames verified lossless')
notes+=['','The final sample is included for the full 0.2-second frame interval. Pilot 06 ran for 4.7 simulated seconds, pilot 08 for 6.373 and pilot 09 for 6.656. Their clips run slightly longer at constant frame rate. Source GIFs, protocol transcripts and measurements are in `runs/pilot/1` through `runs/pilot/9`.']
(out/'README.md').write_text('\n'.join(notes)+'\n')
