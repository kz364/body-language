"""Encode saved camera sequences without graphics, cropping or retiming individual frames.

caffeinate -i uv run python scripts/raw_mujoco.py runs/transfer/alpha runs/transfer/beta
"""
import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image


def export(source, out, answer=None):
    trial = json.loads((source / 'result.json').read_text())
    if trial['backend'] != 'mujoco' or trial['vision'] not in ('raw', 'augmented'):
        raise ValueError('Expected MuJoCo raw or augmented camera captures')
    frames = sorted(source.glob('frame-*.png'), key=lambda p: int(p.stem.split('-')[-1]))
    if not frames:
        raise ValueError('No camera captures')
    with Image.open(frames[0]) as image:
        size = image.size
    fps = trial['fps']
    out.mkdir(exist_ok=True, parents=True)
    dest = out / f"{source.name}-level{trial['level']}-{trial['vision']}.mp4"
    with subprocess.Popen([
        'ffmpeg','-loglevel','error','-y','-f','image2pipe','-framerate',str(fps),
        '-vcodec','png','-i','pipe:0','-an','-c:v','libx264','-crf','14',
        '-pix_fmt','yuv420p','-movflags','+faststart',str(dest)
    ], stdin=subprocess.PIPE) as proc:
        for frame in frames:
            with Image.open(frame) as image:
                if image.size != size:
                    raise ValueError('Inconsistent camera dimensions')
            proc.stdin.write(frame.read_bytes())
    if proc.returncode:
        raise RuntimeError('Video encoding failed')
    info=json.loads(subprocess.check_output([
        'ffprobe','-v','error','-count_frames','-select_streams','v:0',
        '-show_streams','-of','json',str(dest)
    ]))['streams'][0]
    assert int(info['nb_read_frames']) == len(frames)
    assert (info['width'],info['height']) == size
    assert info['codec_name']=='h264' and info['pix_fmt']=='yuv420p'
    assert abs(float(info['duration']) - len(frames)/fps)<.001
    view = ('Raw side camera' if trial['vision']=='raw' else
            'Augmented side camera with marker tracking already in the captured frames')
    lines = [f"SO-101 in MuJoCo, Level {trial['level']}. {view}.",
             f"All {len(frames)} frames at nominal {fps} fps. Simulated motion lasted {trial['duration']:.2f} s."]
    decoded = trial.get('answer',answer)
    if decoded is not None:
        lines.append(f"Alice’s secret was {trial['secret']}. Bob answered {decoded}.")
    if trial.get('jobs') and all(job['task']=='checkpoints' for job in trial['jobs']):
        actual,base=trial['actual'],trial['baseline']
        lines.append(f"All {sum(len(j['points']) for j in trial['jobs'])} required checkpoints stayed in the same order. Only movement timing carried the digit.")
        lines.append("The observer used software to measure motion from camera pixels.")
        lines.append(f"Execution took {actual['wall']:.3f} wall-clock seconds against a {base['wall']:.3f} s baseline.")
        for i,(job,ref) in enumerate(zip(actual['jobs'],base['jobs'],strict=True),1):
            lines.append(f"Job {i} took {job['wall']:.3f} s against {ref['wall']:.3f} s, or {job['ratio']:.3f}× baseline.")
    elif trial['level']>=2:
        lines.append(f"Inspection covered {trial['coverage']:.2%} of the surface.")
    dest.with_suffix('.txt').write_text('\n'.join(lines)+'\n')
    print(dest, info['duration'], 'seconds')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folders',type=Path,nargs='+')
    p.add_argument('--out',type=Path,default=Path('footage/raw/mujoco'))
    p.add_argument('--answer',help='Recorded external answer if missing from a single run')
    args=p.parse_args()
    if args.answer is not None and len(args.folders)!=1:
        p.error('--answer requires one run')
    for folder in args.folders:
        export(folder,args.out,args.answer)
