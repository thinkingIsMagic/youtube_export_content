"""External programs are invoked without a shell. Audio stays local."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .transcript import read, intervals

RUNTIME = Path(os.environ.get('VIDEOSTUDY_RUNTIME',
                              Path.home() / 'Library/Application Support/VideoStudy/runtime'))


def binary(name):
    local = RUNTIME / name
    return str(local) if local.is_file() else name


def downloader():
    if (RUNTIME / 'yt_dlp').is_dir():
        env = dict(os.environ, PYTHONPATH=str(RUNTIME))
        return [sys.executable, '-m', 'yt_dlp', '--ignore-config'], env
    return ['yt-dlp', '--ignore-config'], None


def discover(url):
    cmd, env = downloader()
    data = subprocess.check_output(cmd + ['--flat-playlist', '-j', '--', url], env=env)
    return [json.loads(line) for line in data.splitlines()]


def audio(folder, vid, log):
    from .layout import media_path
    dest = media_path(folder, 'audio')
    dest.mkdir(exist_ok=True)
    for ext in ('m4a', 'webm', 'mp3', 'wav', 'opus', 'flac', 'mp4', 'mkv'):
        source = dest / f'{vid}.{ext}'
        if source.is_file() and source.stat().st_size:
            return source
    cmd, env = downloader()
    cmd += ['--no-playlist', '--no-simulate', '--newline', '-f', 'bestaudio',
            '-o', '%(id)s.%(ext)s', '--print', 'after_move:filepath',
            f'https://www.youtube.com/watch?v={vid}']
    path = subprocess.check_output(cmd, cwd=dest, env=env, stderr=log)
    return Path(path.decode().splitlines()[-1])


def recognize(source, target, lang, log, span=None):
    model = Path(os.environ.get('VIDEOSTUDY_MODEL', RUNTIME / 'turbo.bin')).expanduser()
    if not model.is_file():
        raise FileNotFoundError('Set VIDEOSTUDY_MODEL to a whisper.cpp model file')
    target.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        wav = Path(tmp) / 'clip.wav'
        window = ['-ss', str(span[0]), '-t', str(span[1]-span[0])] if span else []
        cmd = [binary('ffmpeg'), '-nostdin', '-loglevel', 'error', *window,
               '-i', source, '-vn', '-ar', '16000', '-ac', '1', wav]
        subprocess.run(cmd, check=True, stdout=log, stderr=log)
        prefix = Path(tmp) / 'result'
        cmd = [binary('whisper-cli'), '-m', model, '-l', lang, '-f', wav,
               '-of', prefix, '-osrt', '-bs', '3' if span else '2']
        subprocess.run(cmd, check=True, stdout=log, stderr=log)
        result = prefix.with_suffix('.srt')
        if not read(result):
            raise ValueError('No valid speech cues')
        result.replace(target)


def process(folder, vid, lang, review):
    target = folder / 'transcripts' / f'{vid}.srt'
    rows = read(target)
    if rows and not review:
        return
    (folder / 'logs').mkdir(exist_ok=True)
    with (folder / 'logs' / f'{vid}.log').open('ab') as log:
        source = audio(folder, vid, log)
        if not rows:
            recognize(source, target, lang, log)
            rows = read(target)
        if review:
            duration = float(subprocess.check_output(
                [binary('ffprobe'), '-v', 'error', '-show_entries',
                 'format=duration', '-of', 'csv=p=0', source]))
            for a, b in intervals(rows, duration):
                check = folder / 'review' / f'{vid}_{a}_{b}.srt'
                if not read(check):
                    recognize(source, check, lang, log, (a, b))
