"""Sample video with FFmpeg and run Apple Vision locally."""
import json
import math
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from .media import binary, downloader, RUNTIME


def engine():
    source = Path(__file__).with_name('ocr.swift')
    dest = RUNTIME / 'videostudy-ocr'
    if not dest.exists() or source.stat().st_mtime > dest.stat().st_mtime:
        dest.parent.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=dest.parent) as tmp:
            exe = Path(tmp) / 'ocr'
            sp.run(['swiftc', '-O', source, '-o', exe], check=True)
            exe.replace(dest)
    return dest


def video(folder, vid, log):
    from .layout import media_path
    base = media_path(folder, 'video')
    base.mkdir(exist_ok=True)
    for ext in ('mp4', 'webm', 'mkv', 'mov'):
        path = base / f'{vid}.{ext}'
        if path.is_file() and path.stat().st_size:
            return path
    cmd, env = downloader()
    cmd += ['--no-playlist', '--no-simulate', '--newline', '-f',
            'bv[width<=1280][height<=1280]/b[height<=720]/wv',
            '-o', '%(id)s.%(ext)s', '--print', 'after_move:filepath',
            f'https://www.youtube.com/watch?v={vid}']
    return Path(sp.check_output(cmd, cwd=base, env=env, stderr=log).decode().splitlines()[-1])


def probe(path):
    data = json.loads(sp.check_output([binary('ffprobe'), '-v', 'error', '-select_streams',
        'v:0', '-show_entries', 'stream=width,height:format=duration', '-of', 'json', path]))
    if not data.get('streams'):
        raise ValueError('Video stream missing')
    stream = data['streams'][0]
    return stream['width'], stream['height'], float(data['format']['duration'])


def scan(path, exe, fps, langs, log):
    width, height, duration = probe(path)
    scale = min(1, 1280 / max(width, height))
    w, h = round(width * scale), round(height * scale)
    cmd = [binary('ffmpeg'), '-nostdin', '-loglevel', 'error', '-threads', '3', '-i', path,
           '-vf', f'fps={fps}:start_time=0:round=up,scale={w}:{h}', '-pix_fmt', 'gray',
           '-f', 'rawvideo', '-']
    count = 0
    last = []
    with sp.Popen(cmd, stdout=sp.PIPE, stderr=log) as ff:
        try:
            with sp.Popen([exe, str(w), str(h), langs], stdin=ff.stdout, stdout=sp.PIPE,
                          stderr=log) as reader:
                ff.stdout.close()
                try:
                    for line in reader.stdout:
                        found = json.loads(line)
                        if found is not None:
                            last = found
                        yield count / fps, min((count + 1) / fps, duration), last
                        count += 1
                finally:
                    if reader.poll() is None and not count:
                        reader.terminate()
                if reader.wait():
                    raise ValueError('Vision failed, see OCR log')
        finally:
            if not ff.stdout.closed:
                ff.stdout.close()
        if ff.wait() or count < max(1, math.floor(duration * fps) - 1):
            raise ValueError(f'Incomplete video scan ({count} frames)')


def collapse(frames):
    """Merge consecutive equal lines while retaining positions for duplicate labels."""
    active = {}
    for start, end, lines in frames:
        current = {}
        for text, score, x, y, w, h in lines:
            key = re.sub(r'\s+', '', text).casefold()
            if not key:
                continue
            match = next((k for k, r in active.items() if k[0] == key and
                          abs(r['box'][1] - y) <= 35 and abs(r['box'][0] - x) <= 65), None)
            row = active.pop(match) if match else dict(
                start_s=round(start, 3), text=text, box=[x, y, w, h], confidence=score, samples=0)
            row.update(end_s=round(end, 3), samples=row['samples'] + 1,
                       confidence=max(score, row['confidence']))
            current[key, x, y] = row
        yield from active.values()
        active = current
    yield from active.values()


def process(folder, vid, fps=1, langs='zh-Hans,zh-Hant,en-US'):
    dest = folder / 'ocr'
    dest.mkdir(exist_ok=True)
    (folder / 'logs').mkdir(exist_ok=True)
    target = dest / f'{vid}.jsonl'
    meta = dest / f'{vid}.json'
    if target.exists() and meta.exists():
        old = json.loads(meta.read_text())
        if old['fps'] == fps and old['languages'] == langs:
            return
    with (folder / 'logs' / f'{vid}.ocr.log').open('a') as log:
        src = video(folder, vid, log)
        width, height, duration = probe(src)
        count = 0

        def frames():
            nonlocal count
            for frame in scan(src, engine(), fps, langs, log):
                count += 1
                yield frame

        rows = sorted(collapse(frames()), key=lambda r: (r['start_s'], r['box'][1]))
        temp = target.with_suffix('.partial')
        with temp.open('w', encoding='utf-8') as out:
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=out)
        temp.replace(target)
        info = dict(fps=fps, languages=langs, frames=count, duration=duration,
                    width=width, height=height, lines=len(rows))
        tmp = meta.with_suffix('.tmp')
        tmp.write_text(json.dumps(info))
        tmp.replace(meta)
