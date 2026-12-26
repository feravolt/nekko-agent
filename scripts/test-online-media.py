"""Offline by default. --live uses only a generated pattern and fixed public test phrases."""
import argparse
import base64
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import os
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
bin_dir = root / 'apps/desktop/resources/bin'
spec = importlib.util.spec_from_file_location('media', root / 'apps/desktop/diffusion/online_media.py')
media = importlib.util.module_from_spec(spec)
spec.loader.exec_module(media)


def offline():
    def unexpected(*args, **kwargs):
        raise AssertionError('Unexpected connection')

    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'NEKKO_FILMS_DIR': folder+'/studio-films'}), \
            patch.object(media.opener, 'open', unexpected):
        assert media.filter_name('Сделай фото чёрно-белым') == 'Grayscale'
        assert media.filter_name('Размой фон') == 'Portrait Blur'
        assert media.filter_name('sharpen') == 'Sharpen'
        path = Path(folder) / 'media-routing.json'
        for enabled, option, mode, active in [(True, True, 'local', False), (True, 'true', 'online', False),
                                               (False, True, 'online', False), (True, True, 'auto', True)]:
            path.write_text(json.dumps(dict(enabled=enabled, alternatives={'edit':option}, routes={'edit':mode})))
            assert media.alternate('edit') == active and media.alternate('combine') == active
            assert not media.alternate('film') and not media.alternate('tts')
        path.write_text(json.dumps(dict(enabled=True, alternatives=dict(edit='filters'), routes=dict(edit='online'))))
        assert media.alternate('combine') == 'filters'
        assert media.alternate('edit') == 'filters'
        score = dict(bpm=100, instruments=[0, 40, 32], bars=[[[60]*8,[60,64,67,72],[36]*4,[36]*8]]*4)
        midi = media.midi_file(score, 12)
        assert midi[:4] == b'MThd' and int.from_bytes(midi[18:22], 'big') == len(midi)-22
        for key, bad in [('bpm',0), ('bars',[]), ('bars',score['bars'] * 10), ('instruments',[0,1,256])]:
            try:
                media.midi_file({**score,key:bad}, 10)
                raise AssertionError('Unsafe MIDI input')
            except ValueError:
                pass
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


def live(alternatives):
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
    if alternatives:
        jobs = {k:jobs[k] for k in ['music','edit','combine','animate']}
        jobs['animate']['text'] = 'Плавно приблизь камеру'
        jobs['combine']['text'] = 'Show two yellow circles side by side on a sky-blue background'
    failures = []
    for kind, job in jobs.items():
        try:
            result = media.execute(dict(kind=kind, seed=42, **job))
            if alternatives:
                if kind in ('edit','combine'):
                    picture = Image.open(io.BytesIO(base64.b64decode(result['data'][0]['b64_json'])))
                    assert picture.width >= 256 and len(picture.getcolors(3) or []) != 1
                else:
                    data = base64.b64decode(result['data'].split(',', 1)[1])
                    if kind == 'music':
                        import wave
                        with wave.open(io.BytesIO(data)) as wav:
                            assert wav.getnframes() / wav.getframerate() > 5 and any(wav.readframes(wav.getnframes()))
                    else:
                        assert data[4:8] == b'ftyp' and b'mdat' in data and b'moov' in data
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
    parser.add_argument('--alternatives', action='store_true', help='Test the alternative services with synthetic input')
    offline()
    args = parser.parse_args()
    if args.live or args.alternatives:
        with patch.object(media, 'alternate', return_value=args.alternatives):
            live(args.alternatives)
