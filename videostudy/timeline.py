"""Combine speech and sampled text without pretending OCR is a transcript."""
from bisect import bisect_left, bisect_right
from collections import Counter
from difflib import SequenceMatcher
import json
import re

from .catalog import save
from .transcript import read


def normalized(text):
    return re.sub(r'[\W_]', '', text.casefold())


def classify(rows, speech, seconds):
    """Heuristics are only for navigation. Raw records are always preserved."""
    starts = [a for a, _, _ in speech]
    ends = [b for _, b, _ in speech]
    seen = Counter()
    for row in rows:
        key = normalized(row['text'])
        x, y = row['box'][:2]
        seen[key, x // 50, y // 50] += row['end_s'] - row['start_s']
    for row in rows:
        start, end = row['start_s'], row['end_s']
        key = normalized(row['text'])
        x, y = row['box'][:2]
        left = bisect_left(ends, start - 4)
        right = bisect_right(starts, min(start + 12, end) + 4)
        nearby = [normalized(text) for _, _, text in speech[left:right]]
        if seen[key, x // 50, y // 50] > max(25, seconds * .35):
            kind = 'persistent'
        elif not key or len(key) < 2 or row['confidence'] < 30:
            kind = 'uncertain'
        elif key in ''.join(nearby) or any(
            SequenceMatcher(None, key, s).ratio() >= .78 for s in nearby
        ):
            kind = 'speech_overlap'
        else:
            kind = 'screen_candidate'
        yield dict(row, kind=kind)


def timeline(folder, catalog, link):
    out = folder / 'index'
    out.mkdir(exist_ok=True)
    names = ('screen', 'timeline', 'coverage')
    temps = [out / (name + '.tmp') for name in names]
    with temps[0].open('w', encoding='utf8') as screen, temps[1].open('w', encoding='utf8') as merged, \
            temps[2].open('w', encoding='utf8') as coverage:
        for vid, item in catalog.items():
            raw = folder / 'ocr' / (vid + '.jsonl')
            meta = raw.with_suffix('.json')
            stats = json.loads(meta.read_text()) if meta.exists() and raw.exists() else {}
            speech = read(folder / 'transcripts' / (vid + '.srt'))
            events = [dict(start_s=a, end_s=b, text=t, kind='speech') for a, b, t in speech]
            if stats:
                rows = [json.loads(line) for line in raw.read_text(encoding='utf8').splitlines()]
                events.extend(classify(rows, speech, stats['duration']))
            print(json.dumps(dict(video_id=vid, title=item['title'], speech_cues=len(speech),
                                  ocr=stats or None), ensure_ascii=False), file=coverage)
            for event in sorted(events, key=lambda r: r['start_s']):
                record = dict(video_id=vid, url=link(vid, event['start_s']), **event)
                line = json.dumps(record, ensure_ascii=False)
                print(line, file=merged)
                if event['kind'] != 'speech':
                    print(line, file=screen)
    for path in temps:
        path.replace(path.with_suffix('.jsonl'))
