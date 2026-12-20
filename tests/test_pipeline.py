import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from videostudy import catalog, media, transcript
from videostudy.export import export, bundle


def entry(key='UC01', name='Example', vid='abcdefghijk'):
    return dict(channel_id=key, channel=name, id=vid, title='Demo', duration=30)


SAMPLE = """1
00:00:01,225 --> 00:00:02,300
How
are you?

2
00:00:14,500 --> 00:00:14,500
same time
"""


class PipelineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder, _ = next(catalog.update(self.root, [entry()]))
        self.path = self.folder / 'transcripts' / 'abcdefghijk.srt'
        catalog.save(self.path, SAMPLE)

    def test_merge_and_rename(self):
        folder, _ = next(catalog.update(self.root, [entry(name='Updated', vid='ABCDEFGHIJK')]))
        self.assertEqual(self.folder, folder)
        self.assertEqual(len(catalog.load(folder)), 2)

    def test_identity_and_safe_paths(self):
        other, _ = next(catalog.update(self.root, [entry('UC02')]))
        self.assertNotEqual(self.folder, other)
        path, _ = next(catalog.update(self.root, [entry('UC03', '../../')]))
        self.assertEqual(path.resolve().parent, self.root.resolve())
        with self.assertRaises(ValueError):
            list(catalog.update(self.root, [entry(vid='../bad')]))

    def test_zero_duration_preserved_and_flagged(self):
        rows = transcript.read(self.path)
        self.assertEqual(rows[0], (1.225, 2.3, 'How are you?'))
        self.assertTrue(transcript.suspect(*rows[1]))
        self.assertEqual(transcript.intervals(rows, 30), [[0, 30]])

    def test_resume_without_download(self):
        with patch.object(media, 'audio') as download:
            media.process(self.folder, 'abcdefghijk', 'auto', False)
            download.assert_not_called()

    def test_offset_and_selective_export(self):
        catalog.save(self.folder / 'review' / 'abcdefghijk_12_28.srt', SAMPLE)
        config = self.root / 'topics.json'
        catalog.save(config, '{"Q":["how"]}')
        export(self.folder, config)
        index = self.folder / 'index'
        matches = (index / 'matches.jsonl').read_text().splitlines()
        self.assertEqual(json.loads(matches[0])['topics'], ['Q'])
        bundle(self.folder)
        with ZipFile(index / 'dataset.zip') as z:
            self.assertIsNone(z.testzip())
            self.assertNotIn('index/matches.jsonl', z.namelist())
            check = json.loads(z.read('index/recheck.jsonl').splitlines()[0])
            self.assertEqual(check['start_s'], 13.225)

    def test_invalid_topic_config(self):
        config = self.root / 'bad.json'
        catalog.save(config, '{"topic":"oops"}')
        with self.assertRaises(ValueError):
            export(self.folder, config)
