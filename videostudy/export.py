"""Build neutral, searchable files. Never overwrite human-authored results."""
import json
from .catalog import load, save
from .layout import channel
from .transcript import read, suspect, intervals


def link(vid, start):
    return f'https://www.youtube.com/watch?v={vid}&t={int(start)}s'


def records(vid, rows, offset=0):
    for start, end, text in rows:
        yield dict(video_id=vid, start_s=round(start+offset, 3), end_s=round(end+offset, 3),
                   text=text, flag=suspect(start, end, text), url=link(vid, start+offset))


def json_lines(data):
    return ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in data)


def export(folder, config=None):
    topics = json.loads(config.read_text(encoding='utf-8')) if config else {}
    if not isinstance(topics, dict) or not all(
        isinstance(words, list) and words and all(isinstance(w, str) and w.strip() for w in words)
        for words in topics.values()
    ):
        raise ValueError('Expected a JSON object mapping topics to keyword lists')
    catalog = load(folder)
    out = folder / 'index'
    report, segments, checks, matches, audit = [], [], [], [], []
    done = 0
    for vid, item in catalog.items():
        path = folder / 'transcripts' / f'{vid}.srt'
        rows = read(path)
        title = item.get('title') or vid
        mark = 'x' if rows else ' '
        report.append(f'- [{mark}] [{vid}]({link(vid, 0)}) {title}')
        if not rows:
            continue
        done += 1
        for record in records(vid, rows):
            segments.append(record)
            tags = [tag for tag, words in topics.items()
                    if any(w.casefold() in record['text'].casefold() for w in words)]
            if tags:
                matches.append(dict(record, topics=tags))
        for clip in sorted((folder / 'review').glob(f'{vid}_*_*.srt')):
            offset = int(clip.stem.rsplit('_', 2)[1])
            checks.extend(records(vid, read(clip), offset))
        duration = item.get('duration') or rows[-1][1]
        for a, b in intervals(rows, duration):
            audit.append(dict(video_id=vid, start_s=a, end_s=b, url=link(vid, a)))
    summary = f'{done}/{len(catalog)} transcribed, {len(segments)} cues'
    save(out / 'index.md', '# ' + channel(folder).name + '\n\n' + summary + '\n\n' + '\n'.join(report))
    for name, data in [('segments', segments), ('recheck', checks), ('audit', audit)]:
        save(out / f'{name}.jsonl', json_lines(data))
    if config:
        save(out / 'matches.jsonl', json_lines(matches))
    if (folder / 'ocr').exists():
        from .timeline import timeline
        timeline(folder, catalog, link)
        from .reader import render
        render(folder)
    print(channel(folder), summary)


def bundle(folder, include_topics=False):
    """Package derived records only, excluding audio, logs and raw downloader metadata."""
    from zipfile import ZipFile, ZIP_DEFLATED

    names = ['catalog.jsonl', 'channel.json', 'index/index.md', 'index/segments.jsonl',
             'index/recheck.jsonl', 'index/audit.jsonl']
    if (folder / 'ocr').exists():
        names.append('index/reader.html')
        names.extend('index/' + name + '.jsonl' for name in ('screen', 'timeline', 'coverage'))
    if include_topics:
        names.append('index/matches.jsonl')
    target = folder / 'index' / 'dataset.zip'
    tmp = target.with_suffix('.zip.tmp')
    with ZipFile(tmp, 'w', compression=ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(folder / name, name)
        from .layout import OUTPUT
        for name in ('校订语音', '校订与待核', '说话区间'):
            path = channel(folder) / OUTPUT / '数据集' / (name+'.jsonl')
            if path.exists():
                archive.write(path, 'index/'+path.name)
    tmp.replace(target)
