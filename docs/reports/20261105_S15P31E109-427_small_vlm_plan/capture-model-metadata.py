"""공식 제공자의 설정과 저장소 식별자만 수집한다. 가중치는 받지 않는다."""
import concurrent.futures
import datetime
import hashlib
import json
from pathlib import Path
import urllib.request

HERE = Path(__file__).resolve().parent
MODELS = ['Qwen/Qwen3.5-0.8B', 'Qwen/Qwen3.5-2B', 'Qwen/Qwen3.5-27B', 'google/embeddinggemma-2']

def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'robotable-plan-metadata/1.0'})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()

def capture(model_id):
    api_url = 'https://huggingface.co/api/models/' + model_id + '?blobs=true'
    try:
        metadata = json.loads(fetch(api_url))
        revision = metadata['sha']
        url = f'https://huggingface.co/{model_id}/raw/{revision}/config.json'
        raw = fetch(url)
        config = json.loads(raw)
        text = config.get('text_config', config)
        vision = config.get('vision_config', {})
        tokenizer_files = [{k: item[k] for k in ['rfilename', 'blobId', 'size'] if k in item}
            for item in metadata.get('siblings', [])
            if item.get('rfilename') in ['tokenizer.json', 'tokenizer_config.json', 'vocab.json', 'merges.txt']]
        return {'model_id': model_id, 'revision': revision, 'api_url': api_url, 'config_url': url,
            'config_sha256': hashlib.sha256(raw).hexdigest(),
            'architectures': config.get('architectures'), 'model_type': config.get('model_type'),
            'text': {k: text.get(k) for k in ['hidden_size', 'num_hidden_layers', 'intermediate_size',
                'num_attention_heads', 'num_key_value_heads', 'linear_num_value_heads', 'vocab_size', 'tie_word_embeddings']},
            'layer_types': dict((kind, text.get('layer_types', []).count(kind)) for kind in sorted(set(text.get('layer_types', [])))),
            'vision': {k: vision.get(k) for k in ['hidden_size', 'depth', 'out_hidden_size', 'patch_size', 'temporal_patch_size']},
            'tokenizer_file_metadata': tokenizer_files, 'config': config}
    except Exception as error:
        return {'model_id': model_id, 'error': str(error), 'status': '미확인'}

if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        records = list(pool.map(capture, MODELS))
    result = {'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'scope': '공식 공개 메타데이터·설정만 조회. 가중치·영상·모델 실행 없음.', 'models': records}
    (HERE / 'model-metadata.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps([{k: r.get(k) for k in ['model_id', 'revision', 'text', 'vision', 'layer_types', 'error']}
        for r in records], ensure_ascii=False, indent=2))
