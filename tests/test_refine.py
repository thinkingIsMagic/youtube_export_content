import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from videostudy import catalog, layout
from videostudy.refine import repair, speakers_for


def row(a, b, text):
    return dict(start_s=a, end_s=b, text=text, flag=False)


class ReadingTest(unittest.TestCase):
    def test_speech_unchanged_without_evidence(self):
        raw = [row(0, 3, '今天听的歌')]
        out = repair(raw, [], [], {'Tinder':['听的']})
        self.assertEqual(out[0]['text'], '今天听的歌')
        self.assertNotIn('method', raw[0])

    def test_nearby_subtitle(self):
        raw = [row(0, 3, '纵约了一个人')]
        sub = dict(row(0, 2, '三约了一个人'), confidence=98, box=[300, 820, 200, 60])
        self.assertEqual(repair(raw, [], [sub], {'三约':['纵约']})[0]['text'], sub['text'])
        sub['box'][1] = 50
        self.assertEqual(repair(raw, [], [sub], {'三约':['纵约']})[0]['text'], raw[0]['text'])

    def test_gap_and_loop(self):
        raw = [row(0,1,'intro')] + [row(a,a+1,'again') for a in range(12,16)]
        self.assertEqual(repair(raw, [], [], {})[-1]['count'], 4)
        out = repair(raw, [row(3,6,'missing'),row(12,16,'recovered')], [], {})
        self.assertEqual([r['text'] for r in out], ['intro','missing','recovered'])
        self.assertEqual(len(raw),5)

    def test_credit_is_not_a_correction(self):
        raw = [row(a,a+1,'again') for a in range(4)]
        out = repair(raw, [row(0,4,'中文字幕:CM')], [], {})
        self.assertEqual(out[0]['method'], 'repeat')

    def test_multiple_voices(self):
        rows = [row(1,3,'hi'),row(4,5,'bye')]
        speakers_for(rows, [dict(start_s=1,end_s=2,block=1,speaker='A'),
                            dict(start_s=2,end_s=3,block=1,speaker='B')])
        self.assertEqual([r['speaker'] for r in rows], ['1-A/1-B','?'])

    def test_legacy_and_resume(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = dict(channel='Demo',channel_id='UC01',id='abcdefghijk')
            d, _ = next(catalog.update(root,[entry]))
            catalog.save(d/'audio'/'sample.wav','unchanged')
            state = layout.prepare(d)
            again, _ = next(catalog.update(root,[entry]))
            self.assertEqual(state,layout.prepare(again))
            self.assertEqual((layout.media_path(state,'audio')/'sample.wav').read_text(),'unchanged')
            self.assertEqual(sorted(p.name for p in d.glob('*') if not p.name.startswith('.')),
                             [layout.MEDIA,layout.OUTPUT])
