"""Write a standalone, offline text viewer for a channel timeline."""
import json
from pathlib import Path
from .catalog import save
from .layout import channel


def render(folder):
    index = folder / 'index'
    catalog = [json.loads(x) for x in (index / 'coverage.jsonl').read_text(encoding='utf8').splitlines()]
    position = {v['video_id']: n for n, v in enumerate(catalog)}
    entries = []
    for line in (index / 'timeline.jsonl').read_text(encoding='utf8').splitlines():
        row = json.loads(line)
        entries.append([position[row['video_id']], row['start_s'], row['end_s'],
                        row['kind'], row['text'], row.get('box', [None])[0]])
    data = json.dumps([channel(folder).name, catalog, entries], ensure_ascii=False, separators=(',', ':'))
    template = Path(__file__).with_name('reader.html').read_text(encoding='utf8')
    save(index / 'reader.html', template.replace('/*DATA*/', data.replace('<', r'\u003c')))
