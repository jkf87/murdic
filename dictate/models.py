"""Single model registry shared by the CLI and menu app (no MLX imports)."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    engine: str
    repo: str | None
    revision: str | None
    files: tuple[str, ...]
    size_mb: int


MODELS = (
    Model('small', 'Whisper small', 'whisper', 'mlx-community/whisper-small-mlx',
          '45f3915923c7a79a5a5b5a7d909d39aeb0e5630e', ('config.json', 'weights.npz'), 488),
    Model('cohere2', 'Cohere 2.0 (8bit)', 'cohere', 'mlx-community/cohere-transcribe-2.0-8bit',
          '062c60e1cbad7fdb2591235b569fb8ba6b709f8b', ('*.json', '*.safetensors', '*.model', '*.jinja', 'LICENSE'), 2570),
    Model('cohere2_ko', 'Cohere 2.0 용어 강화 (8bit)', 'cohere', 'JUNGU/murdic-cohere-transcribe-2.0-ko-terms-8bit',
          'fe198f2ad23f75bc8994f9c0de8322b74fcce752', ('*.json', '*.safetensors', '*.jinja', 'LICENSE'), 2570),
    Model('t1_03', '용어 강화 small (이 맥 전용)', 'whisper', None, None, (), 488),
)


def path_for(directory, model):
    folder = model.repo.replace('/', '--') if model.repo else (
        'local--t1_03_small' if model.id == 't1_03' else f'local--{model.id}')
    return Path(directory) / 'models' / folder


def available(directory):
    return [m for m in MODELS if m.repo or path_for(directory, m).is_dir()]


def selected(directory, model_id=None):
    if model_id is None:
        try:
            model_id = json.loads((Path(directory) / 'settings.json').read_text()).get('model_id')
        except (OSError, ValueError, AttributeError):
            pass
    return next((m for m in available(directory) if m.id == model_id), MODELS[0])


def save(directory, model_id):
    directory = Path(directory)
    model = selected(directory, model_id)
    if model.id != model_id:
        raise ValueError('사용할 수 없는 모델입니다.')
    target = directory / 'settings.json'
    try:
        data = json.loads(target.read_text())
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data['model_id'] = model.id
    directory.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False) + '\n')
    temporary.replace(target)


def listing(directory):
    return dict(selected=selected(directory).id, models=[asdict(m) for m in available(directory)])
