import json
from pathlib import Path
import tempfile
import unittest

from videostudy.catalog import save, update
from videostudy.export import export
from videostudy.timeline import classify
from videostudy.visual import collapse


class VisualTests(unittest.TestCase):
    def test_continuous_and_reappearing(self):
        line = ['画面提示', 100, 250, 120, 300, 50]
        frames = [(0, 1, [line]), (1, 2, [line]), (2, 3, []), (3, 4, [line])]
        rows = list(collapse(frames))
        self.assertEqual([r['samples'] for r in rows], [2, 1])
        self.assertEqual(rows[0]['end_s'], 2)
        self.assertEqual(rows[1]['start_s'], 3)

    def test_overlap(self):
        lines = [['没有，我为什么要生气', 90, 100, 110, 80, 30],
                 ['你生气了吗', 100, 220, 320, 80, 30]]
        rows = list(collapse([(95, 96, lines)]))
        result = list(classify(rows, [(95, 97, '没有我为什么生气')], 100))
        self.assertEqual([r['kind'] for r in result], ['speech_overlap', 'screen_candidate'])

    def test_ocr_only(self):
        with tempfile.TemporaryDirectory() as d:
            video = dict(id='abcdefghijk', title='Example', channel_id='UCtest', channel='Test')
            folder, _ = next(update(Path(d), [video]))
            raw = folder / 'ocr' / 'abcdefghijk.jsonl'
            line = ['Example', 100, 30, 40, 100, 50]
            save(raw, json.dumps(next(collapse([(0, 1, [line])]))))
            save(raw.with_suffix('.json'), '{"duration":1}')
            export(folder)
            self.assertEqual(json.loads((folder/'index/timeline.jsonl').read_text())['text'], 'Example')
