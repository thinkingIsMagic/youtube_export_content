"""Command line interface for channel ingestion, transcription and indexing."""
import argparse
from pathlib import Path
from subprocess import SubprocessError
import sys
from urllib.parse import urlparse

from . import catalog, media
from .export import bundle, export

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / 'outputs'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['fetch', 'run', 'index'])
    parser.add_argument('source', help='YouTube URL or existing channel folder name')
    parser.add_argument('--output', type=Path, default=DEFAULT_ROOT)
    parser.add_argument('--language', default='auto', help='Whisper language code or auto')
    parser.add_argument('--ids', nargs='+', help='Process only these video IDs')
    parser.add_argument('--topics', type=Path, help='Optional JSON keyword mapping')
    parser.add_argument('--review', action='store_true', help='Retry suspicious intervals')
    parser.add_argument('--bundle', action='store_true', help='Package derived data in a ZIP')
    args = parser.parse_args()
    root = args.output.expanduser().resolve()
    if args.action != 'run' and (args.review or args.ids):
        parser.error('--review and --ids require run')
    url = urlparse(args.source)
    if url.scheme:
        if args.action == 'index' or url.scheme != 'https' or url.hostname not in {
            'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'
        }:
            parser.error('Use a YouTube HTTPS URL for fetch/run or a channel name for index')
        jobs = list(catalog.update(root, media.discover(args.source)))
    else:
        folder = root / args.source
        if args.action == 'fetch' or folder.resolve().parent != root or not (folder / 'catalog.jsonl').is_file():
            parser.error('Use a channel URL or an existing channel folder name')
        jobs = [(folder, list(catalog.load(folder)))]
    if args.ids:
        missing = set(args.ids).difference(vid for _, ids in jobs for vid in ids)
        if missing:
            parser.error(f'Unknown video IDs: {sorted(missing)}')
    failures = []
    for folder, ids in jobs:
        if args.action == 'run':
            for vid in ids:
                if args.ids and vid not in args.ids:
                    continue
                print(vid, flush=True)
                try:
                    media.process(folder, vid, args.language, args.review)
                except (OSError, ValueError, SubprocessError) as exc:
                    failures.append(vid)
                    print(f'{vid}: {exc}', file=sys.stderr)
        export(folder, args.topics)
        if args.bundle:
            bundle(folder, bool(args.topics))
    if failures:
        print('Failed:', ', '.join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, SubprocessError) as error:
        sys.exit(str(error))
