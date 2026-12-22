"""Keep media and plain-text outputs visible, and resumable state together."""

STATE = '.videostudy'
OUTPUT = '02 文本成果'
MEDIA = '01 原始媒体'


def channel(folder):
    return folder.parent if folder.name == STATE else folder


def media_path(folder, kind):
    if folder.name != STATE:
        return folder / kind
    return folder.parent / MEDIA / {'audio': '音频', 'video': '视频'}[kind]


def prepare(folder):
    root = channel(folder)
    state = root / STATE
    paths = [(root / name, state / name) for name in (
        'channel.json', 'catalog.jsonl', 'index', 'review', 'transcripts', 'logs',
        'ocr', 'speakers', 'cache', 'archive', 'metadata', 'topics.json')]
    paths += [(root / name, media_path(state, name)) for name in ('audio', 'video')]
    paths = [(src, dst) for src, dst in paths if src.exists()]
    for parent in (state, root / MEDIA, root / OUTPUT):
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise ValueError(f'Unsafe output folder: {parent}')
    for src, dst in paths:
        if src.is_symlink() or dst.exists() or dst.is_symlink():
            raise FileExistsError(f'Cannot move {src} to {dst}')
    for sub in (state, root / MEDIA, root / OUTPUT):
        sub.mkdir(exist_ok=True)
    for src, dst in paths:
        src.rename(dst)
    return state
