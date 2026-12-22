"""Channel identity, safe paths and incremental catalog updates."""
import json
import re
from pathlib import Path

VIDEO_ID = re.compile(r'[a-zA-Z0-9_-]{11}')


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(text, encoding='utf-8')
    tmp.replace(path)


def load(folder):
    records = (folder / 'catalog.jsonl').read_text(encoding='utf-8').splitlines()
    result = {}
    for line in records:
        row = json.loads(line)
        if not VIDEO_ID.fullmatch(row['id']):
            raise ValueError('Invalid video ID')
        result[row['id']] = row
    return result


def channel_folder(root, name, key):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', key):
        raise ValueError('Missing or invalid channel ID')
    root.mkdir(parents=True, exist_ok=True)
    for folder in root.iterdir():
        if folder.is_symlink():
            continue
        if (folder / '.videostudy').is_dir():
            folder = folder / '.videostudy'
        meta = folder / 'channel.json'
        if not folder.is_symlink() and meta.is_file():
            if json.loads(meta.read_text(encoding='utf-8'))['id'] == key:
                return folder
    label = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', name).strip(' .')[:70] or key
    folder = root / label
    if folder.exists() or folder.is_symlink():
        folder = root / f'{label} ({key})'
    folder.mkdir()
    save(folder / 'channel.json', json.dumps({'id': key, 'name': name}, ensure_ascii=False))
    return folder


def update(root, entries):
    grouped = {}
    for d in entries:
        if not VIDEO_ID.fullmatch(d.get('id') or ''):
            continue
        key = d.get('channel_id') or d.get('playlist_channel_id')
        if not key:
            raise ValueError('No channel ID. Use a YouTube channel URL.')
        name = d.get('channel') or d.get('playlist_channel') or key
        rows = grouped.setdefault(key, (name, {}))[1]
        rows[d['id']] = {k: d.get(k) for k in ('id', 'title', 'duration')}
    if not grouped:
        raise ValueError('No videos returned. Existing catalogs unchanged.')
    for key, (name, fresh) in grouped.items():
        folder = channel_folder(root, name, key)
        rows = load(folder) if (folder / 'catalog.jsonl').exists() else {}
        rows.update(fresh)
        save(folder / 'catalog.jsonl', ''.join(
            json.dumps(r, ensure_ascii=False) + '\n' for r in rows.values()))
        yield folder, list(fresh)
