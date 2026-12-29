"""Start the packaged daemon with an isolated profile, check local RU/EN inference."""
import argparse
import base64
import json
import math
from pathlib import Path
import secrets
import socket
import statistics
import subprocess
import tempfile
import time
import urllib.request


def media_turns(api, photos, output):
    """Use two supplied PNG fixtures in a fresh local chat, then animate the last result."""
    frames = ['data:image/png;base64,' + base64.b64encode(p.read_bytes()).decode() for p in photos]
    assert all(frame.startswith('data:image/png;base64,iVBOR') for frame in frames)
    chat = api('session:create')
    output.mkdir(exist_ok=False)
    for name, prompt, attachments in [
        ('background', 'Объедини фото. Человек с первого, фон со второго.', frames),
        ('edit', 'Измени цвет шарфа на ярко-красный. Сохрани фон, позу и пальто.', frames[:1]),
        ('combine', 'Объедини эти фото. Человек с первого фото держит вазу с подсолнухами со второго. Реалистичный портрет в саду.', frames),
        ('animate', 'Оживи последнее фото на 1 секунду без звука. Вертикальное видео, лёгкий ветер шевелит цветы.', []),
        ('generate', 'Создай фото кошки на подоконнике в утреннем свете.', []),
    ]:
        action = 'combine' if name == 'background' else name
        video = action == 'animate'
        model = 'studio/wan22' if video else 'moss/MOSS-Qizhen-V4-8steps-Q8_0-ACTCAL'
        params = dict(modelId=model, width=832 if video else 544, height=512 if video else 816,
                      cfgScale=1, steps=4 if video else 8, seed=281238)
        if action == 'generate':
            params.update(width=736, height=1104, enable_hr=True, upscale4x=True)
        opts = dict(sessionId=chat['id'], prompt=prompt, localAction=action, params=params)
        if attachments:
            opts['images'] = attachments
        start = time.perf_counter()
        print('Starting', action, flush=True)
        api('chat:generateImage', opts)
        updated = api('session:get', chat['id'], {'pictures': 'inline'})
        assert all(updated.get(k) == chat.get(k) for k in ('chatType', 'modelId', 'imageParams'))
        sent, reply = updated['messages'][-2:]
        assert sent['role'] == 'user' and sent['content'] == prompt
        assert reply['role'] == 'assistant', reply.get('content', '')[:250]
        if video:
            value = reply.get('localMedia', {}).get('data', '')
            assert value.startswith(('data:video/mp4;base64,', 'nekko-film:')), reply.get('content', '')[:250]
            if value.startswith('data:'):
                (output / 'animate.mp4').write_bytes(base64.b64decode(value.split(',', 1)[1]))
        else:
            assert reply.get('images'), reply.get('content', '')[:250]
            stats = reply['generated']['moss']
            print(name, stats, flush=True)
            if name == 'combine':
                assert stats['combined'] == 2 and 'Локальный анализ' in reply['content']
            if name == 'background':
                assert stats['combined'] == 2 and stats['matte']
            if name == 'generate':
                assert stats['upscale4x'] and (stats['width'], stats['height']) == (2944, 4416)
                assert all(k in stats['ms'] for k in ('faces', 'gater', 'clearReality'))
            listing = api('session:get', chat['id'], {'pictures': 'refs'})
            summary = next(s for s in api('sessions:summaries') if s['id'] == chat['id'])
            assert summary['imageCount'] > 0 and 'messages' not in summary
            reference = listing['messages'][-1]['images'][0]
            assert reference.startswith('nekko-blob:') and api('session:blob', reference) == reply['images'][0]
            data = base64.b64decode(reply['images'][0].split(',', 1)[1])
            assert data.startswith(b'\x89PNG') and len(data) > 10000
            (output / (name + '.png')).write_bytes(data)
        print(action, 'chat OK', round(time.perf_counter() - start, 2), 's', flush=True)


def exercise(exe, profile, photos=None, output=None, muse=False, vision=False):
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1', 0))
        port = reserve.getsockname()[1]
    token = secrets.token_hex(32)
    secret = secrets.token_hex(32)
    (profile / 'settings.json').write_text(json.dumps({
        'engine': {'port': port, 'autoStart': True, 'apiKey': secret, 'jitLoad': True}
    }), encoding='utf8')
    start = time.perf_counter()
    elapsed = lambda: round((time.perf_counter() - start) * 1000)
    proc = subprocess.Popen([exe, '--config-stdin'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=1, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        cfg = {'token': token, 'dataDir': str(profile), 'edition': 'desktop', 'autoStartEngine': True}
        proc.stdin.write((json.dumps(cfg) + '\n').encode())
        proc.stdin.flush()
        for line in proc.stdout:
            if line.startswith(b'NEKKOD_READY '):
                daemon = json.loads(line.split(maxsplit=1)[1])['port']
                break
        else:
            raise RuntimeError('Daemon stopped before ready')
        print('ready ms', elapsed(), flush=True)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def scoped(model, decision=False):
            import base64, hashlib, hmac
            def b64(raw):
                return base64.urlsafe_b64encode(raw).decode().rstrip('=')
            name = ('nkd1.' if decision else 'nk1.') + b64(model.encode())
            return name + '.' + b64(hmac.new(secret.encode(), name.encode(), hashlib.sha256).digest())

        def post(addr, path, data, key=None):
            request = urllib.request.Request(f'http://127.0.0.1:{addr}/{path}', json.dumps(data).encode(),
                                             {'Authorization': 'Bearer ' + (key or (secret if addr == port else token)), 'Content-Type': 'application/json'})
            with opener.open(request, timeout=1800 if path.endswith('generateImage') else 180) as response:
                return json.load(response)

        def api(channel, *args):
            return post(daemon, 'api/' + channel, {'args': args})

        settings = api('settings:get')
        selected = settings.get('defaultModelId', '')
        print('default', selected, 'server', settings['engine'].get('port'), flush=True)
        assert 'Muse-Glimmer' in selected and settings['defaultProviderId'] == 'nekko-engine'
        ids = [m['id'] for m in api('engine:models')]
        assert selected in ids and any('MOSS-Qizhen' in name for name in ids), ids
        # A side-by-side calibration shares the projector, never the API identity.
        stem = 'Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2'
        muse_dir = Path('C:/AI/MODELS/text/Muse-Glimmer-1.5')
        side_by_side = all((muse_dir / (stem + suffix)).is_file() for suffix in ('.gguf', '-R3.gguf'))
        if side_by_side:
            for name in (stem, stem + '-R3'):
                assert ids.count('muse/' + name) == 1, name
            print('Muse R2 and R3 registered separately', flush=True)
        while elapsed() < 45000:
            status = api('decide:status')
            if status.get('loaded') and status.get('embeddings') and api('engine:running'):
                break
            if 'error' in status:
                raise RuntimeError(status['error'])
            time.sleep(.1)
        else:
            raise RuntimeError(('No auto-load', status, settings.get('decisionModelDirs')))
        catalog = api('models:listStatus', 'nekko-engine')
        assert not catalog.get('error') and selected in [m['id'] for m in catalog['models']], 'chat cannot see the default model'
        assert not any(m['id'].startswith('moss/') or m['id'] == 'swift/Swift-Qwen4' for m in catalog['models'])
        engine_status = api('engine:status')
        for kind, prefix in [('install', 'Atomic Engine '), ('diffusionInstall', 'stable-diffusion.cpp ')]:
            item = engine_status[kind]
            assert item['version'].startswith(prefix) and item['backend'] == 'hip'
            print(kind, item['version'], item['backend'], flush=True)
        if any(p['id'] == 'kilo-free' and p.get('enabled', True) for p in api('providers:list')):
            cloud = api('models:listStatus', 'kilo-free')['models']
            assert len(cloud) == 5
            assert all([r['effort'] for r in m['effort']['levels']] == ['low', 'medium', 'high'] for m in cloud)
            api('settings:update', {'defaultProviderId':'kilo-free', 'defaultModelId':cloud[0]['id']})
            assert api('settings:get')['defaultProviderId'] == 'kilo-free'
            assert selected in [m['id'] for m in api('models:listStatus', 'nekko-engine')['models']]
            api('settings:update', {'defaultProviderId':'nekko-engine', 'defaultModelId':selected})
            print('All five Kilo models have effort levels and Muse remains available', flush=True)
        else:
            print('Kilo disabled in sample profile', flush=True)
        assert not any(secret == p.get('apiKey') for p in api('providers:list'))
        print('helpers ready ms', elapsed(), status['model'], status['ep'], status['embeddings'], flush=True)
        assert status['model'] == 'laya-multilingual' and status['ep'] == 'cpu'
        assert status['precision'] == 'fp16' and status['embeddings']['precision'] == 'int8'
        assert any('laya-multilingual' in m['dir'] for m in api('decisions:models'))
        strings = ['query: Как починить автомобиль?', 'query: Where does my kitten sleep?',
                   'passage: A mechanic repairs the broken car.', 'passage: Котёнок спит в корзинке у окна.']
        body = {'model': 'multilingual-e5-small', 'input': strings}
        from urllib.error import HTTPError
        if side_by_side:
            try:
                post(port, 'v1/chat/completions', dict(model='muse/' + stem + '-R3',
                     messages=[dict(role='user', content='1+1')], max_tokens=1), scoped('muse/' + stem))
                raise AssertionError('R3 accepted the key issued for R2')
            except HTTPError as error:
                assert error.code == 403, error.code
            print('R3 rejected the R2 key', flush=True)
        for key, path, code in [(scoped(selected), 'v1/embeddings', 403),
                                (scoped(body['model']) + 'bad', 'v1/embeddings', 401),
                                (scoped(selected), 'v1/decisions', 403),
                                (scoped('laya-multilingual', True), 'v1/embeddings', 403)]:
            try:
                post(port, path, body, key)
                raise AssertionError('Invalid scoped token was accepted')
            except HTTPError as exc:
                assert exc.code == code, exc.code
        assert settings['engine']['apiKey'] == secret
        assert any(s.get('skillId') == 'feravolt-ponytail' for s in api('skills:installed'))
        vectors = [v['embedding'] for v in post(port, 'v1/embeddings', body, scoped(body['model']))['data']]
        print('scoped API and Ponytail OK', flush=True)
        assert all(len(row) == 384 and abs(math.hypot(*row) - 1) < .001 for row in vectors)
        for i in range(2):
            scores = [sum(x*y for x, y in zip(vectors[i], p)) for p in vectors[2:]]
            print('cosines', [round(s, 4) for s in scores])
            assert scores[i] > max(.8, scores[1-i])
        times = []
        for i in range(11):
            then = time.perf_counter()
            assert len(api('decide:embed', {'input': strings[i % 2]})['data']) == 1
            times.append(1000 * (time.perf_counter() - then))
        print('E5 single median ms', round(statistics.median(times), 2))
        for text, expected in [('С карты дважды списали деньги. Верните вторую оплату.', 'billing'),
                               ('I cannot sign in. Please reset my password.', 'account')]:
            request = {'state': text, 'questions': {'team': {
                'type': 'choice', 'instructions': 'Which team should handle this request?',
                'criteria': {'account': 'Login, password and account access', 'billing': 'Payments and refunds'}
            }}}
            # Warm once, then time the same HTTP path a local client uses.
            samples = []
            key = scoped('laya-multilingual', True)
            payload = dict(request, model='laya-multilingual')
            for attempt in range(6):
                then = time.perf_counter()
                answer = post(port, 'v1/decisions', payload, key)['answers']['team']['choice']
                if attempt:
                    samples.append(1000 * (time.perf_counter() - then))
                assert answer == expected
            print('Laya', answer, 'median ms', round(statistics.median(samples), 2), flush=True)
        if muse:
            assert selected == 'muse/' + stem + '-R3', selected
            assert [m['id'] for m in catalog['models']].count(selected) == 1
            effort = next(m for m in catalog['models'] if m['id'] == selected)['effort']
            assert [row['effort'] for row in effort['levels']] == ['low', 'medium', 'high', 'xhigh']
            assert effort['default'] == 'xhigh'
            reply = post(port, 'v1/chat/completions', {
                'model': selected,
                'messages': [{'role': 'user', 'content': 'Сколько будет 23 + 19? Ответь только числом.'}],
                'max_tokens': 384, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False}
            }, scoped(selected))
            assert reply['choices'][0]['message']['content'].strip().strip('*.') == '42'
            assert api('decide:status')['loaded'] and api('decide:status')['embeddings']
            print('Muse R3 chat + CPU helpers OK')
        if vision:
            import base64
            icon = Path(__file__).resolve().parents[1] / 'apps/desktop/src/renderer/public/icon-512.png'
            url = 'data:image/png;base64,' + base64.b64encode(icon.read_bytes()).decode('ascii')
            for attempt in range(2):
                then = time.perf_counter()
                result = post(port, 'v1/chat/completions', {
                    'model': selected,
                    'messages': [{'role': 'user', 'content': [
                        {'type': 'image_url', 'image_url': {'url': url}},
                        {'type': 'text', 'text': 'Назови основной цвет значка. Ответь коротко.'}]}],
                    'max_tokens': 96, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False}
                }, scoped(selected))
                answer = result['choices'][0]['message']['content'].strip()
                assert answer
                print('Muse image', attempt, round(time.perf_counter() - then, 3), answer[:80], flush=True)
        if photos:
            media_turns(api, photos, output)
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=25)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    parser.add_argument('--vision', action='store_true', help='Test Muse on the bundled app icon twice')
    parser.add_argument('--muse', action='store_true', help='Check R3 as the default with the CPU helpers')
    parser.add_argument('--media', nargs=2, type=Path, metavar=('PORTRAIT_PNG', 'SUNFLOWERS_PNG'))
    parser.add_argument('--output', type=Path, help='New folder for the media results')
    args = parser.parse_args()
    if args.media and not args.output:
        parser.error('--media needs --output')
    with tempfile.TemporaryDirectory(prefix='nekko-cpu-') as folder:
        exercise(args.exe.resolve(strict=True), Path(folder), args.media, args.output, args.muse, args.vision)
