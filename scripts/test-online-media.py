"""Offline by default. --live uses only a generated pattern and fixed public test phrases."""
import argparse
import base64
import importlib.util
import json
from pathlib import Path
import sys
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
bin_dir = root / 'apps/desktop/resources/bin'
spec = importlib.util.spec_from_file_location('media', root / 'apps/desktop/diffusion/online_media.py')
media = importlib.util.module_from_spec(spec)
spec.loader.exec_module(media)


def offline():
    def unexpected(*args, **kwargs):
        raise AssertionError('Unexpected connection')

    with patch.object(media.opener, 'open', unexpected):
        for path in ['https://example.com', '/tmp/gradio/../bad', '/tmp/gradio/a/foo/../../test', 'file:///secret']:
            try:
                media.download('https://example.hf.space/gradio_api', {'path': path})
                raise AssertionError(path)
            except media.ServiceError:
                pass
        with patch.object(media, 'read', return_value=b'bytes') as reader:
            media.download('https://example.hf.space/gradio_api',
                           {'url': 'https://example.com', 'path': '/tmp/gradio/hash/out.png'})
            assert reader.call_args.args[0] == 'https://example.hf.space/gradio_api/file=/tmp/gradio/hash/out.png'
        with patch.object(media, 'call', return_value={}) as remote, \
             patch.object(media, 'download', return_value=b'RIFF1234WAVE' + bytes(600)):
            for k in ['music', 'sfx']:
                result = media.execute(dict(kind=k, text='quiet music for 8 seconds'))
                assert result['data'].startswith('data:audio/wav;base64,')
                assert remote.call_args.args[2][0] == 'small-' + k
            for lang, text in [('silero', 'Привет'), ('tts', 'Hello')]:
                media.execute(dict(kind='tts', text=text, voice='dima'))
                assert media.SPACES[lang][0] in remote.call_args.args[0]
        with patch.object(media, 'call', return_value={}), patch.object(media, 'download', return_value=b'<html>'*200):
            try:
                media.execute(dict(kind='film', text='paper boat'))
                raise AssertionError('Accepted HTML')
            except media.ServiceError:
                pass
    print('Offline media checks passed')


def live():
    import io
    sys.path.insert(0, str(bin_dir / 'atomic/packages'))
    from PIL import Image, ImageDraw
    def picture(x):
        image = Image.new('RGB', (256, 256), 'skyblue')
        ImageDraw.Draw(image).ellipse((x, 100, x+60, 160), fill='yellow')
        buffer = io.BytesIO()
        image.save(buffer, 'PNG')
        return 'data:image/png;base64,' + media.encode(buffer.getvalue())
    jobs = dict(tts=dict(text='Доброе утро! Сегодня хорошая погода.', voice='masha'),
                generate=dict(text='A yellow daisy in a ceramic vase', width=512, height=768),
                enhance=dict(text='upscale', images=[picture(30)], upscale=True),
                music=dict(text='piano jazz instrumental for 8 seconds'),
                sfx=dict(text='gentle waves on a sandy beach for 4 seconds'),
                film=dict(text='A tiny paper boat floating on a lagoon'),
                animate=dict(text='The sun slowly moves up', images=[picture(60)]),
                edit=dict(text='Turn the yellow circle red', images=[picture(30)]),
                combine=dict(text='Show both circles side by side', images=[picture(20),picture(140)]))
    failures = []
    for kind, job in jobs.items():
        try:
            result = media.execute(dict(kind=kind, **job))
            print(kind, result['provider'], len(json.dumps(result)), flush=True)
            if kind == 'tts':
                wav = result['data'].split(',', 1)[1]
                assert base64.b64decode(wav)[:4] == b'RIFF'
                transcript = media.execute(dict(kind='stt', wav=wav))['text']
                assert 'утро' in transcript.lower()
                print('stt', transcript)
        except Exception as exc:
            failures.append(kind)
            print(kind, str(exc) if isinstance(exc, media.ServiceError) else type(exc).__name__)
    if failures:
        raise SystemExit('Failed: ' + ', '.join(failures))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    offline()
    if parser.parse_args().live:
        live()
