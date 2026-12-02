"""재개형 LoRA 파일럿의 완성된 체크포인트만 공개한다."""

import hashlib
import json
import os
import re
import shutil
import uuid
import warnings
from pathlib import Path


def digest_inputs(data_dir, examples, config):
    """선택한 학습 예제의 내용과 설정을 묶어 재개 계약을 만든다."""
    digest = hashlib.sha256(json.dumps(config, sort_keys=True, ensure_ascii=False).encode())
    for example in examples:
        digest.update(json.dumps(example, sort_keys=True, ensure_ascii=False).encode())
        for relative in example["sheets"]:
            path = (Path(data_dir) / relative).resolve()
            if not path.is_relative_to(Path(data_dir).resolve()):
                raise ValueError(f"학습 사진이 자료 폴더 밖에 있습니다: {relative}")
            digest.update(str(relative).encode())
            with path.open("rb") as source:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    digest.update(block)
    return digest.hexdigest()


def _atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as target:
            json.dump(value, target, ensure_ascii=False, sort_keys=True)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def latest(root, expected_digest):
    root = Path(root)
    pointer = root / "latest.json"
    if not pointer.exists():
        return None
    info = json.loads(pointer.read_text(encoding="utf-8"))
    if info.get("input_digest") != expected_digest:
        raise ValueError("학습 입력·설정 해시가 달라 재개하지 않습니다")
    generation = info.get("generation", "")
    if not generation.startswith("step-") or "/" in generation or "\\" in generation:
        raise ValueError("체크포인트 이름이 잘못됐습니다")
    folder = root / generation
    if not (folder / "adapter" / "adapter_config.json").is_file() or not (folder / "state.pt").is_file():
        raise ValueError("체크포인트 파일이 불완전합니다")
    return folder, info


def _prune_generations(root, current, keep=2):
    """확인된 최신 세대와 이전 세대 하나를 남겨 디스크 증가를 제한한다."""
    pattern = re.compile(r"step-(\d{6})-[0-9a-f]{12}$")
    generations = []
    for folder in root.iterdir():
        match = pattern.fullmatch(folder.name)
        if folder.is_dir() and match:
            generations.append((int(match.group(1)), folder.name, folder))
    generations.sort(reverse=True)
    retained = {current}
    retained.update(folder.name for _, _, folder in generations if folder.name != current and len(retained) < keep)
    for _, _, folder in generations:
        if folder.name not in retained:
            shutil.rmtree(folder)


def publish(root, ack, input_digest, step, position, save_adapter, save_state):
    """어댑터와 옵티마이저를 완성한 뒤 포인터·조정기 확인 파일을 바꾼다."""
    root, ack = Path(root), Path(ack)
    root.mkdir(parents=True, exist_ok=True)
    name = f"step-{step:06d}-{uuid.uuid4().hex[:12]}"
    staging = root / f".{name}.tmp"
    final = root / name
    try:
        staging.mkdir()
        save_adapter(staging / "adapter")
        save_state(staging / "state.pt")
        if not (staging / "adapter" / "adapter_config.json").is_file() or not (staging / "state.pt").is_file():
            raise ValueError("체크포인트 저장이 끝나지 않았습니다")
        os.replace(staging, final)
        info = {"generation": name, "input_digest": input_digest, "step": step,
                "position": position}
        _atomic_json(root / "latest.json", info)
        _atomic_json(ack, info)
        try:
            _prune_generations(root, name)
        except OSError as exc:
            warnings.warn(f"완성된 체크포인트는 남았지만 이전 세대 정리에 실패했습니다: {exc}", RuntimeWarning)
        return final
    finally:
        if staging.exists():
            shutil.rmtree(staging)


def acknowledge(ack, info):
    """새 걸음 전에 중단됐을 때 이미 완성된 체크포인트를 다시 확인한다."""
    _atomic_json(ack, info)
