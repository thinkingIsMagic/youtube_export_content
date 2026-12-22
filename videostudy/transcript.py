"""Parse SRT, retain timestamps, and locate audio worth checking."""
import re

STAMP = r'(\d+:\d\d:\d\d[,.]\d{3})'
CUE = re.compile(STAMP + r'\s*-->\s*' + STAMP)


def seconds(stamp):
    h, m, s = stamp.replace(',', '.').split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def read(path):
    if not path.is_file():
        return []
    rows = []
    for block in re.split(r'\n[ \t]*\n', path.read_text(encoding='utf-8-sig', errors='replace')):
        lines = block.splitlines()
        for idx, line in enumerate(lines):
            match = CUE.search(line)
            if match:
                start, end = map(seconds, match.groups())
                text = ' '.join(lines[idx+1:]).strip()
                if text and end >= start:
                    rows.append((start, end, text))
                break
    return rows


def suspect(start, end, text):
    return end <= start or end - start > 13 or bool(re.search(r'(.{2,20})\1{3,}|(.)\1{7,}|�', text))


def intervals(rows, duration):
    spans = []
    previous, count, first = None, 0, 0
    cursor = 0
    for start, end, text in rows:
        key = re.sub(r'[\W_]', '', text.casefold())
        if key and key == previous and start-cursor < 1.5:
            count += 1
        else:
            first, count = start, 1
        previous = key
        if count >= 4:
            spans.append((first, end))
        if start - cursor > 8:
            spans.append((cursor, start))
        if suspect(start, end, text):
            spans.append((start, end))
        cursor = max(cursor, end)
    if duration - cursor > 8:
        spans.append((cursor, duration))
    merged = []
    for start, end in sorted(spans):
        a, b = max(0, int(start) - 4), min(int(duration + .999), int(end) + 4)
        if a >= b:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(b, merged[-1][1])
        else:
            merged.append([a, b])
    return merged
