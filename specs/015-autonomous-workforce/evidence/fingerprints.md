# Verification environment and source fingerprints

Working tree based on `c701f804eca59e4d58c5ab3df12c2571ac9d81fc` on macOS 26.6.2 arm64. Python 3.13.8, uv 0.11.7, Spec Kit 1.5.0, pytest 9.2.0, Ruff 0.17.7 and mypy 2.4.1. All test projects disposable. No service installation, live account, agent send, download or release. The wheel used the existing offline uv cache. The installed Balanced case used the existing local Docker engine and pinned Python image `sha256:46bc0916a30aded96609f43290be9dd00e74ebc6e9a6cb70adc021205b17641a`.

Source identification includes untracked working files. The test digest identifies the tree, not the set of executed cases. Commands above use shell brace expansion.

```text
feature 2 df1e1f9ec4c00f409bdbea816d4525dcd447ef6232c0653d4a19bcd0e31c4f1f
code 316 96578a32283d8dac3110535c95626e1fddab3cca9f6ff99b96e4122cabb8570b
tests 295 537ddb8dc40a0fbde7e64c10039af8b8d4b7c239de70a66db093e22efe149816
```

```sh
python - <<'PY'
from hashlib import sha256
from pathlib import Path
for label, paths in [
    ('feature', [Path('specs/015-autonomous-workforce', name+'.md') for name in ('spec','plan')]),
    ('code', [p for p in Path('src/alveo').rglob('*') if p.is_file() and p.suffix in ('.py','.html','.js','.md') and '__pycache__' not in p.parts]),
    ('tests', [p for p in Path('tests').rglob('*') if p.is_file() and p.suffix in ('.py','.cjs') and '__pycache__' not in p.parts]),
]:
    digest=sha256()
    for path in sorted(paths, key=str):
        digest.update(str(path).encode()+b'\0'+sha256(path.read_bytes()).digest())
    print(label,len(paths),digest.hexdigest())
PY
```
