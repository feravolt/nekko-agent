"""Local Kokoro speech with on-demand, reusable language and voice models."""
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import sys
import threading

ROOT = Path('C:/AI/MODELS/audio/tts/kokoro-ru-v2')
GATEWAY = 'e74ce16e321d66ee039106fd965cd2f283f0f9efcc92857f67d5e2dfcf4f2b1b'


def load():
    if hashlib.sha256((ROOT / 'gateway.py').read_bytes()).hexdigest() != GATEWAY:
        raise ValueError('Проверьте версию Kokoro.')
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    import gateway
    config = json.loads((ROOT / 'audio.json').read_text(encoding='utf-8-sig'))
    config.update(model_directory=str(ROOT), tts_threads=8, frontend_threads=3)

    class LocalSpeech(gateway.SpeechEngine):
        # The pinned gateway eagerly opens three models and runs three dummy utterances.
        # Keep its FP32 synthesis, voice mapping, dictionary, cache and encoder unchanged.
        def __init__(self):
            self.config = config
            self.model_root = ROOT
            self.lock = threading.Lock()
            self.cache_lock = threading.Lock()
            self.pending = {}
            self.cache = OrderedDict()
            self.cache_bytes = 0
            self.cache_limit = 16 * 1024 * 1024
            self.styles = {}
            self.startup = {}

        def frontend_for(self, lang):
            if lang == 'en':
                if not hasattr(self, 'english_frontend'):
                    from misaki.en import G2P
                    from misaki.espeak import EspeakFallback
                    self.english_vocab = json.loads((ROOT / 'english/config.json').read_text('utf8'))['vocab']
                    self.english_frontend = G2P(british=False, fallback=EspeakFallback(british=False))
                return
            if hasattr(self, 'frontend'):
                return
            if config.get('startup_cache', True):
                from import_acceleration import install
                install()

            def frontend_session(path, *args, **kwargs):
                kwargs['sess_options'] = gateway.session_options(config['frontend_threads'])
                return gateway.ort.InferenceSession(path, *args, **kwargs)

            for module in ('accent_model', 'omograph_model', 'stress_usage_model', 'yo_homograph_model'):
                importlib.import_module('ruaccent.' + module).InferenceSession = frontend_session
            from ru_g2p import RuG2P
            self.vocab = json.loads((ROOT / 'config.json').read_text('utf8'))['vocab']
            self.frontend = RuG2P(vocab_path=ROOT / 'config.json', omograph_model_size='turbo3.1',
                                  indexed_dictionaries=bool(config.get('startup_cache', True)))

        def acoustic(self, variant):
            if not variant:
                return self.create_model_session(config['tts_threads'])
            from kokoro_acceleration import SplitKokoroSession
            return SplitKokoroSession(ROOT / variant, threads=config['tts_threads'],
                                      encoder_threads=int(config.get('encoder_threads', 4)),
                                      startup_cache=bool(config.get('startup_cache', True)))

        def prepare(self, voice, lang):
            name = gateway.resolve_voice(voice, lang)
            variant = 'english' if lang == 'en' else ('dima' if name == 'dima' else '')
            attr = variant + '_session' if variant else 'session'
            if name not in self.styles:
                folder = ROOT / 'english' if lang == 'en' else ROOT
                self.styles[name] = gateway.np.fromfile(folder / 'voices' / (name + '.bin'), dtype='<f4').reshape(510, 256)
            if not hasattr(self, attr):
                with ThreadPoolExecutor(max_workers=1) as executor:
                    session = executor.submit(self.acoustic, variant)
                    self.frontend_for(lang)
                    setattr(self, attr, session.result())
            else:
                self.frontend_for(lang)

    return LocalSpeech()


def synth(engine, job):
    text = job['text'].strip()
    if not 0 < len(text) <= 2000:
        raise ValueError('Недопустимая длина реплики.')
    lang = 'ru' if re.search('[А-Яа-яЁё]', text) else 'en'
    voice = job.get('voice', 'masha')
    engine.prepare(voice, lang)
    data, _, _ = engine.speech(dict(input=text, voice=voice, language=lang, response_format='wav',
                                    speed=max(.75, min(1.35, float(job.get('speed', 1))))))
    return data


if __name__ == '__main__':
    engine = load()
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_bytes(synth(engine, json.load(sys.stdin)))
    else:
        for line in sys.stdin:
            job = {}
            try:
                job = json.loads(line)
                if job.get('warm'):
                    engine.prepare(job.get('voice', 'masha'), job.get('language', 'ru'))
                    continue
                data = synth(engine, job)
                print(json.dumps(dict(wav=base64.b64encode(data).decode('ascii'))), flush=True)
            except Exception:
                if not isinstance(job, dict) or not job.get('warm'):
                    print(json.dumps(dict(error='Kokoro')), flush=True)
