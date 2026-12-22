"""Evidence-linked reading copy. Never mutate the first or second ASR pass."""
from collections import defaultdict, Counter
from difflib import SequenceMatcher
from itertools import groupby
from bisect import bisect_left, bisect_right
import json
import re

from .catalog import load, save
from .layout import channel, OUTPUT
from .timeline import normalized
from .export import link, json_lines

LOOP = re.compile(r'(.{2,20}?)\1{3,}|(.)\2{7,}')


def grouped(path):
    data = defaultdict(list)
    if path.exists():
        with path.open(encoding='utf8') as stream:
            for line in stream:
                row = json.loads(line)
                data[row['video_id']].append(row)
    return data


def speakers_for(rows, turns):
    pos = 0
    for row in rows:
        a, b = row['start_s'], row['end_s']
        while pos < len(turns) and turns[pos]['end_s'] <= a:
            pos += 1
        labels = Counter()
        for j in range(pos, len(turns)):
            t = turns[j]
            if t['start_s'] >= b:
                break
            overlap = min(b, t['end_s']) - max(a, t['start_s'])
            if overlap > 0:
                labels[f"{t['block']}-{t['speaker']}"] += overlap
        if turns:
            row['speaker'] = '/'.join(k for k, v in labels.most_common()
                                      if v >= .2 * (b-a)) or '?'


def repair(rows, second, screen, terms):
    subtitles = [r for r in screen if r['box'][1] >= 650 and r['confidence'] >= 75]
    starts = [r['start_s'] for r in subtitles]
    out = []
    checks = sorted(second, key=lambda x: x['start_s'])

    def candidates(a, b):
        result = []
        for r in checks:
            x, y = r['start_s'], r['end_s']
            if (not r['flag'] and not re.search(r'(?:中[文英]|翻译)?字幕[:：]|字幕组|amara\.org', r['text'], re.I)
                    and a <= (x+y)/2 < b and x >= a-.45 and y <= b+.45
                    and normalized(r['text']) and (not result or x >= result[-1]['end_s']-.15)):
                result.append(r)
        return result

    def add_pass(a, b, cause):
        batch = candidates(a, b)
        if not batch or len({normalized(r['text']) for r in batch}) < min(len(batch), 2):
            return False
        if cause != 'gap' and sum(r['end_s']-r['start_s'] for r in batch) < (b-a)*.6:
            return False
        out.extend(dict(r, method='recheck_'+cause, source_span=[a, b]) for r in batch)
        return True

    cursor = 0
    for key, group in groupby(rows, lambda r: normalized(r['text'])):
        batch = list(group)
        a, b = batch[0]['start_s'], batch[-1]['end_s']
        if a-cursor > 8:
            add_pass(cursor, a, 'gap')
        cursor = max(cursor, b)
        if key and len(batch) >= 4 and all(
                y['start_s']-x['end_s'] < 1.5 for x, y in zip(batch, batch[1:])):
            if not add_pass(a, b, 'loop'):
                out.append(dict(batch[0], end_s=b, method='repeat', count=len(batch)))
            continue
        for original in batch:
            row = dict(original, method='first')
            start, end, text = row['start_s'], row['end_s'], row['text']
            if LOOP.search(text) or '�' in text:
                if add_pass(start, end, 'noise'):
                    continue
                row.update(text=LOOP.sub(lambda m: (m[1] or m[2])+'〔重复待核〕', text),
                           method='noise')
            elif row['flag']:
                row['method'] = 'uncertain'
            nearby = subtitles[bisect_left(starts, start-3):bisect_right(starts, end+.5)]
            for term, aliases in terms.items():
                for alias in aliases:
                    if not alias or alias not in row['text'] or term == alias:
                        continue
                    revised = row['text'].replace(alias, term, 1)
                    match = next((s for s in nearby if s['end_s'] >= start-.5
                                  and term.lower() in s['text'].lower()
                                  and SequenceMatcher(None, normalized(revised), normalized(s['text']))
                                  .find_longest_match().size >= max(4, len(term)+1)), None)
                    if match and row['text'].count(alias) == 1:
                        row.update(text=revised, method='subtitle', subtitle=match['text'],
                                   subtitle_s=match['start_s'])
                    else:
                        row.setdefault('search_aliases', []).append(term)
            out.append(row)
    if checks and checks[-1]['end_s']-cursor > 8:
        add_pass(cursor, checks[-1]['end_s'], 'gap')
    return out


def clock(t):
    s = int(t)
    return f'{s//3600:02d}:{s//60%60:02d}:{s%60:02d}'


def publish(folder, terms):
    index = folder / 'index'
    dest = channel(folder) / OUTPUT
    raw, second, screen = [grouped(index / (k+'.jsonl')) for k in ('segments', 'recheck', 'screen')]
    summary = ['# '+channel(folder).name, '',
               '逐条稿按时间排列。语音采用校订版，画面保留全部 OCR 识别行，包含重复字幕、评论和广告。识别可能错漏，抽帧无法保留所有画面。','',
               '「复识」表示采用二次识别，「字幕」表示词表与附近底部字幕同时支持。重复片段折叠并标记次数。待核项请听原声。','',
               'Speaker 1-A 指第一个十分钟内的匿名声音簇。每十分钟重新编号，斜线表示多声，问号表示不确定。编号不能用于认人。没有声纹标注的条目未做分离。','',
               '数据集保留首轮、二次识别和校订稿。检索候选 search_aliases 不代表原话。时间单位为秒。','',
               '| 视频 | 首轮口述 | 复识候选 | 画面行数 |','|---|---:|---:|---:|']
    revised, changes, tracks = [], [], []
    voice = ['# '+channel(folder).name+' · 纯口述', '',
             '仅收录校订语音。完整画面文字见逐条稿，首轮与复识原始记录见数据集。说话人每十分钟重新编号，标记待核的片段建议回听。','']
    summary.insert(2, '[只读口述](口述全文.md) · 下表链接打开带画面文字的逐条稿。\n')
    for num, (vid, info) in enumerate(load(folder).items(), 1):
        title = (info.get('title') or vid).replace('|','｜').replace('[','【').replace(']','】')
        file = f'{num:02d}-{vid}.md'
        speech = repair(raw[vid], second[vid], screen[vid], terms)
        path = folder / 'speakers' / (vid+'.json')
        turns = json.loads(path.read_text()) if path.exists() else []
        tracks.extend(dict(t, video_id=vid) for t in turns)
        speakers_for(speech, turns)
        revised.extend(speech)
        changes.extend(r for r in speech if r['method'] != 'first')
        summary.append(f'| [{num:02d} {title}](逐条稿/{file}) | {len(raw[vid])} | {len(second[vid])} | {len(screen[vid])} |')
        lines = ['# '+title, '', f'[视频]({link(vid,0)}) · [目录](../目录.md)', '']
        if not speech:
            lines.append('未取得语音稿。')
        if not screen[vid]:
            lines.append('无画面识别文字。')
        voice.extend(['',f'## {num:02d} {title}', ''])
        if not speech:
            voice.append('未取得语音稿。')
        minute = -1
        for r in sorted(speech+screen[vid], key=lambda x:x['start_s']):
            t = r['start_s']
            if int(t//60) != minute:
                minute = int(t//60)
                lines.extend(['',f'## [{clock(minute*60)}]({link(vid,minute*60)})',''])
            method = r.get('method','')
            label = '画面' if not method else '口述'
            if 'speaker' in r:
                label += ' Speaker '+r['speaker']
            if method.startswith('recheck'):
                label += '·复识'
            elif method == 'subtitle':
                label += '·字幕'
            elif method == 'repeat':
                label += f"·重复{r['count']}次待核"
            elif method in ('noise','uncertain'):
                label += '·待核'
            text = r['text'].replace('<','&lt;').replace('>','&gt;')
            if method:
                voice.append(f'[{clock(t)}]({link(vid,t)}) {label}　{text}  ')
            lines.append(f'{clock(t)}　{label}　{text}  ')
        save(dest/'逐条稿'/file, '\n'.join(lines)+'\n')
    save(dest/'口述全文.md','\n'.join(voice)+'\n')
    save(dest/'目录.md','\n'.join(summary)+'\n')
    data = dest/'数据集'
    for name, records in [('校订语音',revised),('校订与待核',changes),('说话区间',tracks)]:
        save(data/(name+'.jsonl'),json_lines(records))
    for k in ('segments','recheck','screen','audit','coverage','matches'):
        src = index/(k+'.jsonl')
        if src.exists():
            save(data/src.name,src.read_text(encoding='utf8'))
    save(data/'catalog.jsonl',(folder/'catalog.jsonl').read_text(encoding='utf8'))
