#!/usr/bin/env python3
"""Read complete rendered audio and validate declared ending evidence and sample statistics."""
import argparse
from typing import Any
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import configured_args

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def nonnegative(value,label):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f'{label} must be finite and nonnegative')
    return value

def scan_wav(path, read_frames=65536):
    if type(read_frames) is not int or not 1 <= read_frames <= 1048576:
        raise ValueError('read_frames must be in 1..1048576')
    with wave.open(str(path),'rb') as audio:
        channels, width, rate, frames = audio.getnchannels(),audio.getsampwidth(),audio.getframerate(),audio.getnframes()
        if channels < 1 or rate < 1 or width not in (1,2,3,4) or audio.getcomptype() != 'NONE':
            raise ValueError('unsupported PCM representation')
        expected = frames * channels * width
        read_bytes = count = full_scale = nonzero = 0
        peak, square = 0, 0
        low, high = -(1 << (width*8-1)), (1 << (width*8-1))-1
        while True:
            raw = audio.readframes(read_frames)
            if not raw:
                break
            read_bytes += len(raw)
            if len(raw) % (channels*width):
                raise ValueError('truncated PCM frame')
            for pos in range(0,len(raw),width):
                sample = raw[pos]-128 if width == 1 else int.from_bytes(raw[pos:pos+width],'little',signed=True)
                count += 1; nonzero += sample != 0; full_scale += sample in (low,high)
                peak = max(peak,abs(sample)); square += sample*sample
        if read_bytes != expected or not count:
            raise ValueError('truncated or empty PCM data')
        return {'channels':channels,'sample_width':width,'sample_rate':rate,'frames':frames,'duration_seconds':frames/rate,'nonzero_samples':nonzero,'full_scale_samples':full_scale,'peak':peak,'rms':math.sqrt(square/count),'fully_read':True}

def audit_track(track, root, ffmpeg=None, read_frames=65536, decode_codec="pcm_s16le"):
    path = (root/track['path']).resolve()
    report: dict[str, Any] = {'path':str(path),'status':'failed','problems':[]}
    try:
        if sha(path) != track['sha256'].lower():
            raise ValueError('audio source hash mismatch')
        ending = track.get('ending')
        if ending not in ('natural','loop') or track.get('budget_exhausted',False):
            raise ValueError('timeout/budget exhaustion or unknown ending is not success')
        evidence = track['ending_evidence']
        evidence_path = (root/evidence['path']).resolve()
        if sha(evidence_path) != evidence['sha256'].lower():
            raise ValueError('ending evidence hash mismatch')
        if ending == 'loop':
            active, loops = track['active_channels'],track['loops_per_channel']
            if not active or len(set(active)) != len(active) or set(active) != set(loops) or any(type(v) is not int or v < 1 for v in loops.values()):
                raise ValueError('loop termination must cover every active channel')
        duration = nonnegative(track['expected_duration_seconds'],'expected duration')
        tail = nonnegative(track.get('tail_seconds',0),'tail')
        fade = nonnegative(track.get('fade_seconds',0),'fade')
        if duration <= 0 or max(tail,fade) > duration:
            raise ValueError('invalid ending/tail duration')
        timeout = nonnegative(track.get('decode_timeout_seconds',120),'decode timeout')
        if timeout <= 0:
            raise ValueError('decode timeout must be positive')
        decoder: str | Path | None
        try:
            stats = scan_wav(path, read_frames)
            decoder = 'stdlib PCM WAV'
        except (wave.Error,EOFError):
            decoder = ffmpeg or shutil.which('ffmpeg')
            if not decoder:
                report.update(status='unverified',problems=['complete decoder unavailable'])
                return report
            with tempfile.TemporaryDirectory(prefix='pc98-audio-') as temp:
                decoded = Path(temp)/'decoded.wav'
                result = subprocess.run([str(decoder),'-nostdin','-v','error','-xerror','-err_detect','explode','-i',str(path),'-map','0:a','-c:a',decode_codec,'-f','wav',str(decoded)],capture_output=True,timeout=timeout,text=True,encoding='utf-8',errors='replace')
                if result.returncode:
                    raise ValueError('full decode failed: '+result.stderr.strip())
                stats = scan_wav(decoded, read_frames)
        tolerance = nonnegative(track.get('duration_tolerance_seconds',1/stats['sample_rate']),'duration tolerance')
        if abs(stats['duration_seconds']-duration) > tolerance + 1e-12:
            report['problems'].append('duration mismatch')
        if not stats['nonzero_samples']:
            report['problems'].append('silent output')
        maximum = track.get('max_full_scale_samples',0)
        if type(maximum) is not int or maximum < 0:
            raise ValueError('max_full_scale_samples must be a nonnegative integer')
        if stats['full_scale_samples'] > maximum:
            report['problems'].append('full-scale samples require clipping review')
        report.update(statistics=stats,decoder=str(decoder),ending=ending,status='failed' if report['problems'] else 'verified',sha256=track['sha256'])
    except (OSError,ValueError,subprocess.TimeoutExpired,wave.Error,EOFError) as e:
        report['problems'].append(f'{type(e).__name__}: {e}')
    return report

def audit(plan_path,ffmpeg=None,defaults=None,read_frames=65536,decode_codec="pcm_s16le"):
    plan_path = Path(plan_path)
    data = json.loads(plan_path.read_text(encoding='utf-8-sig'))
    if data.get('format') != 'pc98-audio-validation-v1' or not isinstance(data.get('tracks'),list) or not data['tracks']:
        raise ValueError('expected nonempty pc98-audio-validation-v1 tracks')
    names = [t['path'] for t in data['tracks']]
    if len(names) != len(set(names)):
        raise ValueError('duplicate tracks')
    if type(read_frames) is not int or not 1 <= read_frames <= 1048576:
        raise ValueError('read_frames must be in 1..1048576')
    if decode_codec not in ('pcm_u8','pcm_s16le'):
        raise ValueError('unsupported PCM decoder precision')
    reports = [audit_track({**(defaults or {}),**t},plan_path.parent,ffmpeg,read_frames,decode_codec) for t in data['tracks']]
    return {'format':'pc98-audio-report-v1','plan_sha256':sha(plan_path),'tracks':reports,'ok':all(r['status']=='verified' for r in reports),'scope_note':'Full file readback and declared ending-evidence identity; this does not prove driver semantics, analog waveform identity or cycle accuracy.'}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--report',type=Path,required=True);p.add_argument('--ffmpeg',type=Path)
    p.add_argument('--read-frames', type=int, default=65536)
    p.add_argument('--decode-codec', choices=['pcm_u8','pcm_s16le'], default='pcm_s16le')
    p.add_argument('--decode-timeout-seconds', type=float, default=120)
    p.add_argument('--duration-tolerance-seconds', type=float)
    p.add_argument('--tail-seconds', type=float, default=0)
    p.add_argument('--fade-seconds', type=float, default=0)
    p.add_argument('--max-full-scale-samples', type=int, default=0)
    a=configured_args(p, "rebuild-pc98-music", "audit_audio.py")
    try:
        data=json.loads(a.plan.read_text(encoding='utf-8-sig'))
        inputs=[a.plan]+[(a.plan.parent/t['path']).resolve() for t in data['tracks']]+[(a.plan.parent/t['ending_evidence']['path']).resolve() for t in data['tracks']]
        if a.report.resolve() in {x.resolve() for x in inputs}:
            raise ValueError('report must differ from all inputs')
        defaults={key:getattr(a,key) for key in ('decode_timeout_seconds','duration_tolerance_seconds','tail_seconds','fade_seconds','max_full_scale_samples') if getattr(a,key) is not None}
        report=audit(a.plan,a.ffmpeg,defaults,a.read_frames,a.decode_codec)
        report['run_options']={'defaults':defaults,'read_frames':a.read_frames,'decode_codec':a.decode_codec}
        a.report.parent.mkdir(parents=True,exist_ok=True)
        a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False))
        return 0 if report['ok'] else 1
    except Exception as e:
        p.error(str(e))
if __name__=='__main__':
    raise SystemExit(main())
