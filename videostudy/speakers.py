"""Optional local diarization. Labels are anonymous and local to each block."""
from pathlib import Path
import json
import subprocess
import sys
import os

from .media import RUNTIME, binary
from .catalog import save


def engine():
    if (RUNTIME / 'sherpa_onnx').is_dir() and str(RUNTIME) not in sys.path:
        sys.path.append(str(RUNTIME))
    try:
        import sherpa_onnx as s
        import numpy
    except ImportError as exc:
        raise ValueError('Install sherpa-onnx and numpy to use --speakers') from exc
    models = Path(os.environ.get('VIDEOSTUDY_SPEAKERS', RUNTIME / 'speakers'))
    if not all((models / name).is_file() for name in ('seg.onnx', 'emb.onnx')):
        raise ValueError(f'Install seg.onnx and emb.onnx in {models}')
    config = s.OfflineSpeakerDiarizationConfig(
        segmentation=s.OfflineSpeakerSegmentationModelConfig(
            pyannote=s.OfflineSpeakerSegmentationPyannoteModelConfig(
                model=str(models / 'seg.onnx')), num_threads=1),
        embedding=s.SpeakerEmbeddingExtractorConfig(model=str(models / 'emb.onnx'), num_threads=1),
        clustering=s.FastClusteringConfig(threshold=0.6),
        min_duration_on=0.25, min_duration_off=0.3)
    if not config.validate():
        raise ValueError('Check segmentation and embedding models')
    return s.OfflineSpeakerDiarization(config)


def process(folder, vid, model):
    import numpy as np
    target = folder / 'speakers' / (vid + '.json')
    if target.exists():
        return
    from .layout import media_path
    source = next(p for p in media_path(folder, 'audio').glob(vid + '.*')
                  if p.suffix in ('.webm', '.m4a', '.mp3', '.mp4', '.wav', '.opus', '.flac', '.mkv'))
    rows = []
    block = 600
    start = 0
    while True:
        raw = subprocess.check_output([binary('ffmpeg'), '-nostdin', '-v', 'error',
            '-ss', str(start), '-i', source, '-t', str(block), '-ac', '1', '-ar', '16000',
            '-f', 'f32le', '-'])
        if len(raw) < 32000:
            break
        result = model.process(np.frombuffer(raw, dtype='<f4'))
        labels = {}
        for r in result.sort_by_start_time():
            label = labels.setdefault(r.speaker, len(labels))
            rows.append(dict(start_s=round(start+r.start, 3), end_s=round(start+r.end, 3),
                             block=start//block+1, speaker=chr(65+label) if label < 26 else str(label)))
        if len(raw) < block*64000:
            break
        start += block
    save(target, json.dumps(rows))
