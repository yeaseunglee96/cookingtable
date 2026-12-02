"""Durable window replay and one-clip CPU staging; no sampling/model changes."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import shutil
import time


def key(record):
    value={k:record[k] for k in ('window','frame_plan','prompt_sha256')}
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def load_cache(directory):
    result={}
    path=directory/'windows.jsonl'
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                record=json.loads(line)
                json.loads(record['output'])
                result[key(record)]=record
            except (ValueError,KeyError):
                continue
    return result


def install_replay(pipeline,current,emit):
    original=pipeline.Predictor.predict
    def predict(self,request):
        from flora_runtime.video_segmentation.fine_subtask import FINE_RESPONSE_SCHEMA
        from batch_utils.preprocessing import instruction_suffix
        if request['source']['source_id']!=self.source.source_id or request['model_binding']!=self.bound:
            raise RuntimeError('Replay binding mismatch')
        predictions=[]
        for payload in request['windows']:
            window=pipeline.a.window_from_payload(payload,self.source)
            plan=pipeline.a.temporal_frame_plan(window,list(self.videos['main'].pts_us))
            prompt=pipeline.a.temporal_prompt(window,self.pool)+instruction_suffix(self.instruction)
            text=self.proc.apply_chat_template([dict(role='user',content=prompt.replace('<video>',self.proc.video_token))],tokenize=False,add_generation_prompt=True,enable_thinking=False)
            wanted=dict(window=window.worker_payload(),frame_plan=plan,prompt_sha256=hashlib.sha256(text.encode()).hexdigest())
            fingerprint=key(wanted)
            cached=current['cache'].get(fingerprint)
            if cached is not None:
                self.calls.append(cached)
                predictions.append(dict(scope_id=window.scope_id,prediction_json=cached['output']))
                emit('window_replayed',clip_sha256=current['directory'].name,fingerprint=fingerprint)
                continue
            offset=len(self.calls)
            single=dict(request,windows=[payload])
            try:
                result=original(self,single)
                predictions.extend(result['predictions'])
            finally:
                for record in self.calls[offset:]:
                    current['cache'][key(record)]=record
                    with (current['directory']/'windows.jsonl').open('a') as stream:
                        stream.write(json.dumps(record,default=str)+'\n')
                        stream.flush()
        return dict(schema_version=FINE_RESPONSE_SCHEMA,source_id=self.source.source_id,model_io_contract=self.bound['model_io_contract'],model_binding=self.bound,predictions=predictions)
    pipeline.Predictor.predict=predict


def install_transport_cache(pipeline,current,limit=128):
    original=pipeline.human_transport
    cache=OrderedDict()
    def transport(images):
        identity=current['directory'].name
        missing={i:image for i,image in images.items() if (identity,i) not in cache}
        fresh=original(missing) if missing else {}
        result={i:fresh[i] if i in fresh else cache[(identity,i)] for i in images}
        for i,image in result.items():
            cache[(identity,i)]=image;cache.move_to_end((identity,i))
        while len(cache)>limit:cache.popitem(last=False)
        return result
    pipeline.human_transport=transport


class Stager:
    def __init__(self,data,root,media,enabled=True):
        self.data,self.root,self.media,self.enabled=data,root,media,enabled
        root.mkdir(parents=True,exist_ok=True)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='clip-stage')
        self.pending={}

    def prepare(self,clip):
        started=time.monotonic()
        source=self.data/clip['video'];oid=clip['clip_sha256']
        if self.enabled:
            folder=self.root/oid;folder.mkdir(exist_ok=True)
            target=folder/'video.mp4'
            if not target.exists():
                temporary=folder/'video.mp4.part'
                with source.open('rb') as inp,temporary.open('wb') as out:
                    digest=hashlib.sha256()
                    while block:=inp.read(8*1024*1024):out.write(block);digest.update(block)
                if digest.hexdigest()!=oid:raise ValueError('Staging source SHA mismatch')
                temporary.replace(target)
            path=target
        else:path=source
        video=self.media.probe(path)
        if video.sha256!=oid:raise ValueError('Probe source SHA mismatch')
        return video,time.monotonic()-started

    def submit(self,clip):
        oid=clip['clip_sha256']
        if oid not in self.pending:self.pending[oid]=self.pool.submit(self.prepare,clip)

    def get(self,clip):
        self.submit(clip)
        return self.pending.pop(clip['clip_sha256']).result()

    def release(self,clip):
        folder=self.root/clip['clip_sha256']
        if self.enabled and folder.is_dir() and folder.parent.resolve()==self.root.resolve():shutil.rmtree(folder)

    def close(self):self.pool.shutdown(wait=True,cancel_futures=True)


class FrameLRU:
    def __init__(self,decode,limit=128):self.decode,self.limit,self.frames=decode,limit,OrderedDict()
    def __call__(self,video,wanted,canonical=False):
        if canonical:return self.decode(video,wanted,canonical)
        wanted=set(wanted);identity=video.sha256
        missing=[i for i in wanted if (identity,i) not in self.frames]
        fresh=self.decode(video,missing,canonical) if missing else {}
        # Materialize requested references before eviction; a request may span more than the cache.
        result={i:fresh[i] if i in fresh else self.frames[(identity,i)] for i in wanted}
        for i,image in result.items():
            self.frames[(identity,i)]=image;self.frames.move_to_end((identity,i))
        while len(self.frames)>self.limit:self.frames.popitem(last=False)
        return result
