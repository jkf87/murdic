import mlx_audio  # Real import smoke test; intentionally first executable line.
import argparse
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dictate.backend import CONFIG_DIR, Pipeline
from dictate.models import available


def main():
    parser = argparse.ArgumentParser(description='Transcribe WAVs through the app pipeline without saving model selection.')
    parser.add_argument('model', choices=[m.id for m in available(CONFIG_DIR)])
    parser.add_argument('wav', type=Path, nargs='+')
    parser.add_argument('--config-dir', type=Path, default=CONFIG_DIR)
    args = parser.parse_args()
    start = time.perf_counter()
    with redirect_stdout(sys.stderr):
        pipeline = Pipeline(args.config_dir, model_id=args.model)
    print(json.dumps(dict(model=args.model, load_ms=round((time.perf_counter()-start)*1000, 1))))
    for path in args.wav:
        with redirect_stdout(sys.stderr):
            result = pipeline.run(path)
        print(json.dumps(dict(model=args.model, wav=str(path), **result), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
