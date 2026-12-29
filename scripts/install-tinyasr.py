"""Install the local bilingual dictation pack. Run once, outside application startup."""
import gzip
import hashlib
from pathlib import Path
import tempfile
from urllib.request import urlopen

BASE = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models/"
DEST = Path("C:/AI/MODELS/audio/stt/tinyasr")
PACK = {
    "en-ru-uk.tzf": "5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53",
    "silero_vad.onnx": "4f4fd094f7d05a852d037c5c190c91fd2c0b87047f4f788da63ad7322e7fbc13",
    "tinylid.bin": "40237963d6012b31ac8a62a3efe887f0a1a1a07ed6dd99bf0b3e48b739029876",
}


def install():
    manifest = Path(__file__).resolve().parents[1] / 'docs/aio-gpt.sha256'
    hashes = {name: digest for digest, name in
              (line.split('  ', 1) for line in manifest.read_text(encoding='utf8').splitlines())}
    DEST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST) as temp:
        for name, digest in PACK.items():
            target = DEST / name
            expected = hashes['audio/stt/tinyasr/' + name]
            if target.exists():
                if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
                    raise FileExistsError(f'Unexpected local file, please check {target}')
                continue
            print(name, flush=True)
            with urlopen(BASE + name + '.gz', timeout=90) as response:
                raw = response.read(40_000_000)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(f'Invalid download for {name}')
            data = gzip.decompress(raw)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f'Invalid weights for {name}')
            (Path(temp) / name).write_bytes(data)
        for path in Path(temp).iterdir():
            path.rename(DEST / path.name)
    print(DEST)


if __name__ == '__main__':
    install()
