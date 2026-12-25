"""Kokoro speech for a local movie or a persistent desktop JSON-lines pipe."""
import base64
import hashlib
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path('C:/AI/MODELS/audio/tts/kokoro-ru-v2')
GATEWAY = 'e74ce16e321d66ee039106fd965cd2f283f0f9efcc92857f67d5e2dfcf4f2b1b'


def load():
    if hashlib.sha256((ROOT / 'gateway.py').read_bytes()).hexdigest() != GATEWAY:
        raise ValueError('Проверьте версию Kokoro.')
    os.chdir(ROOT)
    import gateway
    config = json.loads((ROOT / 'audio.json').read_text(encoding='utf-8-sig'))
    config.update(model_directory=str(ROOT), tts_threads=8, frontend_threads=3)
    return gateway.SpeechEngine(config)


def synth(engine, job):
    text = job['text'].strip()
    if not 0 < len(text) <= 2000:
        raise ValueError('Недопустимая длина реплики.')
    lang = 'ru' if re.search('[А-Яа-яЁё]', text) else 'en'
    data, _, _ = engine.speech(dict(input=text, voice=job.get('voice', 'masha'), language=lang,
                                    response_format='wav', speed=max(.75, min(1.35, float(job.get('speed', 1))))))
    return data


if __name__ == '__main__':
    engine = load()
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_bytes(synth(engine, json.load(sys.stdin)))
    else:
        for line in sys.stdin:
            try:
                data = synth(engine, json.loads(line))
                print(json.dumps(dict(wav=base64.b64encode(data).decode('ascii'))), flush=True)
            except Exception:
                print(json.dumps(dict(error='Kokoro')), flush=True)
