import hashlib
import json
from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
HAND_URL = 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'
ENGINE_URL = 'https://github.com/LeelaChessZero/lc0/releases/download/v0.32.1/lc0-v0.32.1-windows-cpu-dnnl.zip'


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        print('Downloading', path.name, flush=True)
        request = urllib.request.Request(url, headers={'User-Agent': 'ChessCam/1.0'})
        with urllib.request.urlopen(request, timeout=120) as source, path.with_suffix('.part').open('wb') as dest:
            while chunk := source.read(1024 * 1024):
                dest.write(chunk)
        path.with_suffix('.part').replace(path)


def main():
    download(HAND_URL, ASSETS / 'models' / 'hand_landmarker.task')
    archive = ASSETS / 'engine' / 'lc0-v0.32.1-windows-cpu-dnnl.zip'
    download(ENGINE_URL, archive)
    if not list(archive.parent.rglob('lc0.exe')):
        with zipfile.ZipFile(archive) as bundle:
            for name in bundle.namelist():
                target = (archive.parent / name).resolve()
                if not target.is_relative_to(archive.parent.resolve()):
                    raise ValueError('Unsafe archive member')
            bundle.extractall(archive.parent)
    manifest = {'engine_version': '0.32.1', 'sources': [HAND_URL, ENGINE_URL], 'sha256': {}}
    for path in ASSETS.rglob('*'):
        if path.is_file() and path.name != 'manifest.json':
            manifest['sha256'][str(path.relative_to(ASSETS))] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ASSETS / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print('Assets ready; hashes recorded in assets/manifest.json')


if __name__ == '__main__':
    main()
