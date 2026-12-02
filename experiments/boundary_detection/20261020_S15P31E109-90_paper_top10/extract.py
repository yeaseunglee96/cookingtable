"""Extract only missing DINO patch-mean features; never change video/ files."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone
import numpy as np
from prepare import HERE, ROOT, sha, dump


def main(run_id):
    out = HERE / 'runs' / run_id
    frozen = json.loads((out / 'protocol.json').read_text(encoding='utf-8'))
    cfg = frozen['config']['dino']
    receipts = json.loads((out / 'feature_receipts.json').read_text(encoding='utf-8'))
    pending = [i for i in frozen['inputs'] if i['id'] not in receipts]
    pending.sort(key=lambda i: not (ROOT / i['lfs_object_path']).exists())
    if not pending:
        print('All features already available', flush=True)
        return
    import torch
    import transformers
    from transformers import AutoImageProcessor, AutoModel
    from PIL import Image
    import imageio_ffmpeg
    import cv2
    torch.set_num_threads(cfg['threads'])
    torch.manual_seed(0)
    model_dir = Path.home() / '.cache/huggingface/hub/models--facebook--dinov2-base/snapshots' / cfg['revision']
    processor = AutoImageProcessor.from_pretrained(str(model_dir), local_files_only=True)
    model = AutoModel.from_pretrained(str(model_dir), local_files_only=True).eval()
    weights = {p.name: sha(p) for p in model_dir.iterdir() if p.suffix in ('.safetensors', '.bin', '.json')}
    protocol = dict(created_utc=datetime.now(timezone.utc).isoformat(), execution_source_sha256=sha(Path(__file__)),
                    preparation_protocol_sha256=sha(out / 'protocol.json'), torch=torch.__version__, transformers=transformers.__version__,
                    numpy=np.__version__, device='cpu', dtype='float32', threads=cfg['threads'], model=cfg,
                    checkpoint_files_sha256=weights, preprocessing=processor.to_dict(),
                    reused_videos=len(receipts), new_video_ids=[i['id'] for i in pending],
                    note='Historical 13-video caches retained with their original environment. New 19 use the same pinned weights/pooling but current library versions. All five paper detectors share each video feature array.',
                    paid_api_calls=0, new_generative_calls=0)
    if (out / 'feature_protocol.json').exists():
        raise RuntimeError('Extraction protocol already exists; preserve failed attempts and use a new run')
    dump(out / 'feature_protocol.json', protocol)
    started = time.perf_counter()
    new_samples = batches = 0
    for item in pending:
        ident = item['id']
        source = ROOT / item['lfs_object_path']
        waited = 0
        while not source.exists():
            acquisition = out / 'media_fetch.json'
            if acquisition.exists() and json.loads(acquisition.read_text(encoding='utf-8'))['exit_code']:
                raise RuntimeError('Original acquisition failed')
            if waited >= 3600:
                raise RuntimeError('Original acquisition timed out')
            if waited % 60 == 0:
                print(json.dumps(dict(event='waiting_for_original', video_id=ident, waited_seconds=waited)), flush=True)
            time.sleep(5)
            waited += 5
        assert source.exists() and sha(source) == item['video_sha256'], ident
        cap = cv2.VideoCapture(str(source))
        width = cfg['frame_width']
        height = round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) / cap.get(cv2.CAP_PROP_FRAME_WIDTH) * width / 2) * 2
        cap.release()
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-threads', '2', '-i', str(source),
               '-vf', f'fps=2:start_time=0,scale={width}:{height}:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
        chunks, batch = [], []
        tick = time.perf_counter()
        log = out / 'decode_logs' / (ident + '.txt')
        log.parent.mkdir(exist_ok=True)
        def flush():
            nonlocal batches
            if not batch:
                return
            with torch.inference_mode():
                inp = processor(images=batch, return_tensors='pt')
                x = model(**inp).last_hidden_state[:, 1:, :].mean(1).float()
                x = torch.nn.functional.normalize(x, dim=-1)
                chunks.append(x.numpy())
            batches += 1
            batch.clear()
        with log.open('wb') as errors:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors)
            try:
                while True:
                    buf = proc.stdout.read(width * height * 3)
                    if not buf:
                        break
                    assert len(buf) == width * height * 3, 'Partial frame'
                    batch.append(Image.fromarray(np.frombuffer(buf, np.uint8).reshape(height, width, 3)))
                    if len(batch) == cfg['batch_size']:
                        flush()
                        count = sum(len(a) for a in chunks)
                        if count % 128 == 0:
                            print(json.dumps(dict(event='feature_progress', video_id=ident, frames=count,
                                                  seconds=round(time.perf_counter()-tick, 1))), flush=True)
                flush()
                assert proc.wait() == 0, str(log)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait()
                proc.stdout.close()
        x = np.concatenate(chunks)
        assert x.shape[1] == 768 and np.isfinite(x).all()
        assert abs(len(x) / 2 - item['duration_s']) < 1
        path = out / 'features' / (ident + '.npz')
        path.parent.mkdir(exist_ok=True)
        np.savez_compressed(path, dino_mean=x, times=np.arange(len(x)) / 2)
        new_samples += len(x)
        receipts[ident] = dict(path=path.relative_to(ROOT).as_posix(), sha256=sha(path), reused=False,
                               samples=len(x), seconds=time.perf_counter()-tick, video_sha256=item['video_sha256'])
        dump(out / 'feature_receipts.json', receipts)
        dump(out / 'feature_progress.json', dict(status='running', videos=len(receipts), new_samples=new_samples,
                                                new_model_batches=batches, elapsed_seconds=time.perf_counter()-started))
        print(json.dumps(dict(event='feature_video_done', video_id=ident, completed=len(receipts), total=32,
                              new_samples=new_samples, elapsed_seconds=round(time.perf_counter()-started, 1))), flush=True)
    assert sha(Path(__file__)) == protocol['execution_source_sha256']
    dump(out / 'feature_validation.json', dict(status='passed', videos=len(receipts), reused_videos=13,
                                               new_videos=len(pending), new_model_image_forwards=new_samples,
                                               new_model_batches=batches, new_generative_calls=0, paid_api_calls=0,
                                               elapsed_seconds=time.perf_counter()-started, source_unchanged=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    main(parser.parse_args().run_id)
