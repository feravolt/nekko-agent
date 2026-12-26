"""Anonymous, bounded public APIs. No provider tokens, user paths or remote code."""
import base64
import io
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from urllib import request, parse, error

sys.path.insert(0, str(Path(__file__).resolve().parent / 'atomic/packages'))
MB = 1024**2
SPACES = {
    'tts': ('qwen-qwen3-tts', 'generate_custom_voice', 'Qwen3-TTS'),
    'silero': ('andreyboy-silero-tts-mcp-hf', 'generate', 'Silero'),
    'stt': ('gobeldan-insanely-fast-whisper-webui', 'transcribe_webui', 'Whisper Base'),
    'music': ('stabilityai-stable-audio-3', 'infer', 'Stable Audio 3 · Music'),
    'sfx': ('stabilityai-stable-audio-3', 'infer', 'Stable Audio 3 · SFX'),
    'film': ('lightricks-ltx-video-distilled', 'text_to_video', 'LTX Video'),
    'animate': ('lightricks-ltx-video-distilled', 'image_to_video', 'LTX Video'),
    'edit': ('linoyts-qwen-image-edit-2511-fast', 'infer', 'Qwen Image Edit'),
    'enhance': ('termai-realesrgan', 'predict', 'Real-ESRGAN'),
}


class ServiceError(Exception):
    pass


class DirectOnly(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ServiceError('Сервис перенаправил запрос. Данные не отправлены по новому адресу.')


opener = request.build_opener(DirectOnly())


def read(url, data=None, mime='application/json', limit=MB):
    req = request.Request(url, data=data, headers={'Content-Type': mime} if data else {})
    with opener.open(req, timeout=90) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ServiceError('Слишком большой ответ сервиса.')
    return payload


def call(base, method, args, index=0):
    url = base + '/call/' + method
    task = json.loads(read(url, json.dumps({'data': args}).encode()))['event_id']
    if not re.fullmatch('[a-zA-Z0-9_-]{1,100}', task):
        raise ServiceError('Некорректный номер задания.')
    until = time.monotonic() + 260
    with opener.open(url + '/' + task, timeout=120) as stream:
        state = b''
        while time.monotonic() < until:
            line = stream.readline(5 * MB)
            if not line or len(line) == 5 * MB:
                break
            if line.startswith(b'event:'):
                state = line[6:].strip()
            if not line.startswith(b'data:'):
                continue
            if state == b'complete':
                return json.loads(line[5:])[index]
            if state == b'error':
                if b'quota' in line.lower() or b'rate limit' in line.lower():
                    raise ServiceError('Бесплатная квота Hugging Face исчерпана. Повторите позже.')
                raise ServiceError('Hugging Face не выполнил задание. Проверьте доступность модели или повторите позже.')
    raise ServiceError('Сервис не прислал результат вовремя.')


def upload(base, payload, audio=False, *, midi=False):
    boundary = secrets.token_hex(16)
    name, mime = ('voice.wav', 'audio/wav') if audio else ('picture.png', 'image/png')
    if midi:
        name, mime = 'music.mid', 'audio/midi'
    header = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
              f'Content-Type: {mime}\r\n\r\n').encode()
    blob = header + payload + f'\r\n--{boundary}--\r\n'.encode()
    path = json.loads(read(base + '/upload', blob, 'multipart/form-data; boundary=' + boundary))[0]
    if not re.fullmatch(r'/tmp/gradio/[\w-]+/[\w.-]+', path):
        raise ServiceError('Ошибка загрузки вложения.')
    return {'path': path, 'orig_name': name, 'meta': {'_type': 'gradio.FileData'}}


def download(base, result):
    if isinstance(result, list):
        result = result[0]['image']
    if 'video' in result:
        result = result['video']
    path = result['path']
    if not re.fullmatch(r'/tmp/gradio/[\w-]+/[\w. -]+', path):
        raise ServiceError('Некорректная ссылка на результат.')
    # Reconstruct only a same-Space file path, ignoring any server-supplied URL.
    return read(base + '/file=' + parse.quote(path), limit=24*MB)


def encode(blob):
    return base64.b64encode(blob).decode('ascii')


def png(blob):
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(blob), formats=['PNG', 'JPEG', 'WEBP']) as img:
        if img.width * img.height > 24_000_000:
            raise ServiceError('Для онлайн-обработки выберите снимок до 24 Мп.')
        output = io.BytesIO()
        picture = ImageOps.exif_transpose(img).convert('RGB')
        picture.info.clear()
        picture.save(output, 'PNG', compress_level=2)
        return output.getvalue(), picture.width, picture.height


def picture(provider, data, original=None):
    blob, width, height = png(data)
    if original and (width, height) != original:
        # The service returns 2x or 4x. Respect an explicit 1x result without a local model.
        from PIL import Image
        with Image.open(io.BytesIO(blob)) as image:
            buffer = io.BytesIO()
            image.resize(original, Image.Resampling.LANCZOS).save(buffer, 'PNG')
            blob = buffer.getvalue()
            width, height = original
    return dict(provider=provider, caption='Онлайн · ' + provider, width=width, height=height,
                data=[{'b64_json': encode(blob)}])


def compose(text):
    # Only musical instructions leave the device. The server that plays the
    # score receives a bounded MIDI file, never the chat, prompt or executable code.
    system = """Compose a new instrumental piece that matches the user's description.
Return only one JSON object. bpm: integer 50..190. instruments: three General MIDI program numbers (0..127) for lead, chords, bass.
bars: 4 to 8 distinct bars in 4/4. Each bar is [eight melody MIDI pitches, four-note chord, four bass pitches, eight drum pitches], each part a separate array.
Use 0 for rests. Pitched notes 24..96. General MIDI drums 35..81. Vary melody, rhythm and harmony. For solo instruments use rests for other parts.
Example with two bars, write at least four different ones: {"bpm":110,"instruments":[0,48,32],"bars":[[[64,0,67,69,72,0,67,0],[48,55,60,64],[36,0,43,0],[36,42,38,42,36,0,38,42]],[[67,0,69,0,65,67,64,0],[50,55,59,62],[43,38,43,0],[36,42,38,42,36,42,38,42]]]}"""
    for model, temp in [('upstage/solar-mini-4-5-free', 1.0), ('liquid/lfm-3-1.7b:free', 0.1)]:
        payload = dict(model=model, temperature=temp, max_tokens=2600,
                       messages=[dict(role='system', content=system), dict(role='user', content=text[:1800])])
        if model.startswith('liquid/'):
            payload.update(top_k=50, repetition_penalty=1.1)
        try:
            response = json.loads(read('https://ai-gateway.kilo.ai/api/v1/chat/completions',
                                       json.dumps(payload).encode()))
            content = response['choices'][0]['message']['content']
            score = json.loads(content[content.index('{'):content.rindex('}') + 1])
            bars = score['bars']
            if isinstance(bars, list) and len(bars) in range(8, 33, 4) and type(bars[0][0]) is int:
                score['bars'] = [bars[i:i+4] for i in range(0, len(bars), 4)]
            validate_score(score)
            return score, model
        except (OSError, KeyError, IndexError, ValueError, TypeError):
            continue
    raise ServiceError('Сервис не смог сочинить музыку. Попробуйте ещё раз или выберите другую модель.')


def validate_score(score):
    def notes(values, size, lo, hi):
        return isinstance(values, list) and len(values) == size and all(
            type(n) is int and (n == 0 or lo <= n <= hi) for n in values)
    if (not isinstance(score, dict) or type(score.get('bpm')) is not int or not 50 <= score['bpm'] <= 190
            or not notes(score.get('instruments'), 3, 0, 127) or not isinstance(score.get('bars'), list)
            or not 2 <= len(score['bars']) <= 8):
        raise ValueError('score')
    audible = False
    for bar in score['bars']:
        if not (isinstance(bar, list) and len(bar) == 4 and notes(bar[0], 8, 24, 96)
                and notes(bar[1], 4, 24, 96) and notes(bar[2], 4, 24, 96) and notes(bar[3], 8, 35, 81)):
            raise ValueError('bar')
        audible |= any(any(track) for track in bar)
    if not audible:
        raise ValueError('silence')


def midi_file(score, seconds):
    import struct

    def delta(ticks):
        data = [ticks & 127]
        while ticks > 127:
            ticks >>= 7
            data.append((ticks & 127) | 128)
        return bytes(reversed(data))

    validate_score(score)
    bpm = score['bpm']
    limit = round(seconds * bpm * 96 / 60)
    track = bytearray(b'\x00\xff\x51\x03' + round(60_000_000 / bpm).to_bytes(3, 'big'))
    for channel, program in enumerate(score['instruments']):
        track.extend([0, 192 + channel, program])
    events = []
    bars = score['bars']
    for start in range(0, limit, 384):
        bar = bars[(start // 384) % len(bars)]
        for part, (channel, step, length, volume) in enumerate([(0,48,45,91),(1,0,368,57),(2,96,89,76),(9,48,24,70)]):
            for k, note in enumerate(bar[part]):
                onset = start + k * step
                if note and onset < limit:
                    events.append((onset, 144 + channel, note, volume))
                    events.append((min(limit, onset + length), 128 + channel, note, 0))
    previous = 0
    for tick, *data in sorted(events):
        track.extend(delta(tick - previous))
        track.extend(data)
        previous = tick
    track.extend(delta(limit - previous) + b'\xff\x2f\x00')
    return b'MThd' + struct.pack('>IHHH', 6, 0, 1, 96) + b'MTrk' + struct.pack('>I', len(track)) + track


def keyframes(blob, text):
    """Prepare start and end framing only. FILM generates the intervening frames on its server."""
    from PIL import Image
    with Image.open(io.BytesIO(blob)) as source:
        # Keep dimensions divisible by 16 and within the remote worker's CPU budget.
        scale = min(1, 512 / max(source.size))
        width, height = (int(side * scale) // 16 * 16 for side in source.size)
        if min(width, height) < 64:
            raise ServiceError('Для движения камеры выберите фото с короткой стороной от 64 пикселей.')
        prompt = text.lower()
        dx = int(bool(re.search(r'вправо|направо|\bright\b', prompt))) - int(bool(re.search(r'влево|налево|\bleft\b', prompt)))
        dy = int(bool(re.search(r'вниз|\bdown\b', prompt))) - int(bool(re.search(r'вверх|\bup\b', prompt)))
        zoom_out = re.search(r'отдал|отъез|отъед|удаляет|zoom out|pull back', prompt)
        margin = 0.05 if re.search(r'медлен|плавн|slow', prompt) else 0.085
        frames = []
        for end in (False, True):
            pad = margin if end or dx or dy else 0
            x = pad * (1 + (dx if end else -dx))
            y = pad * (1 + (dy if end else -dy))
            box = (source.width*x, source.height*y, source.width*(1-2*pad+x), source.height*(1-2*pad+y))
            out = io.BytesIO()
            source.resize((width, height), Image.Resampling.LANCZOS, box=box).save(out, 'PNG')
            frames.append(out.getvalue())
        return frames[::-1] if zoom_out and not (dx or dy) else frames


def filter_name(text):
    filters = [
        (r'ч[её]рно[ -]?бел|оттенк\w* сер|монохром|ч/б|gr[ae]yscale|black and white|monochrome', 'Grayscale'),
        (r'резче|резкост|ч[её]тк|sharpen', 'Sharpen'),
        (r'контур|edge detection', 'Edge Detection'),
        (r'тепл|т[её]пл|warm', 'Warm'),
        (r'мульт|cartoon', 'Cartoon'),
        (r'размо\w* фон|размы\w* фон|боке|blur (?:the )?background|portrait blur', 'Portrait Blur'),
        (r'размо|размы|blur', 'Blur'),
    ]
    for pattern, value in filters:
        if re.search(pattern, text.lower()):
            return value
    raise ServiceError('Укажите фильтр: чёрно-белый, резкость, тёплый тон, размытие фона, размытие, контуры или мультфильм.')


def alternate(kind):
    # nekkod checks permission before starting this worker. Re-read only the
    # per-device service preference. Never take a URL or credentials from chat.
    directory = os.environ.get('NEKKO_FILMS_DIR')
    key = {'music': 'music', 'edit': 'edit', 'combine': 'edit', 'animate': 'video'}.get(kind)
    if not directory or not key:
        return False
    try:
        config = json.loads((Path(directory).parent / 'media-routing.json').read_text('utf-8-sig'))
        if config['enabled'] is not True or config['routes'][key] not in ('online', 'auto'):
            return False
        selected = config['alternatives'][key]
        return 'filters' if key == 'edit' and selected == 'filters' else selected is True
    except (KeyError, TypeError, ValueError, OSError):
        return False


def execute(job):
    kind = job['kind']
    text = (job.get('text') or '').strip()
    seed = int(job.get('seed') or secrets.randbelow(2**31)) % 2**31
    if kind != 'stt' and not text:
        raise ServiceError('Введите описание.')
    if kind == 'generate':
        if len(text.encode()) > 1800:
            raise ServiceError('Сократите описание изображения для онлайн-сервиса.')
        w, h = (max(256, min(1024, int(job.get(k) or 768))) for k in ('width', 'height'))
        url = 'https://image.pollinations.ai/prompt/' + parse.quote(text, safe='')
        query = parse.urlencode(dict(width=w, height=h, seed=seed, model='sana'))
        return picture('Pollinations · Sana', read(url + '?' + query, limit=16*MB))
    alternative = alternate(kind)
    combine = kind == 'combine'
    if combine:
        kind = 'edit'
    russian = kind == 'tts' and re.search('[а-яё]', text, re.I)
    host, method, label = SPACES['silero' if russian else kind]
    index = 0
    if alternative and kind == 'music':
        host, method, label = 'lucasmcmurtrie-advanced-midi-renderer', 'Render_MIDI', 'Kilo · MIDI'
        index = 4
    if alternative and kind == 'edit':
        host, method, label = 'bhavisha21-combine-two-images', 'combine_two_images', 'InstructPix2Pix'
    refs = job.get('images') or []
    if alternative == 'filters':
        if len(refs) == 2:
            host, method, label = 'mega-snowman-combine-images', 'predict', 'rembg'
        else:
            host, method, label = 'naveen123hh-photo-editor-opencv', 'process_image', 'OpenCV'
            effect = filter_name(text)
    base = 'https://' + host + '.hf.space/gradio_api'
    if alternative and kind == 'animate':
        base = 'https://freealise-video-frame-interpolation.hf.space'
        method, label = 'infer', 'FILM · движение камеры'
    if kind == 'tts':
        voice = {'masha': 'Serena', 'sveta': 'Vivian', 'dima': 'Ryan'}[job['voice']]
        args = ([text, 'eugene' if voice == 'Ryan' else 'xenia', False, 'eugene'] if russian else
                [text, 'English', voice, '', '0.6B'])
    elif kind == 'stt':
        wav = base64.b64decode(job['wav'], validate=True)
        if not (46 <= len(wav) <= 4000044 and wav[:4] == b'RIFF' and wav[8:12] == b'WAVE'):
            raise ServiceError('Нужна запись WAV.')
        args = ['openai/whisper-base', 'Automatic Detection', None, None, upload(base, wav, True),
                'transcribe', False, 30, 8]
    elif kind in ('sfx', 'music'):
        match = re.search(r'(\d+)\s*(сек|мин|sec|min|s\b)', text.lower())
        duration = int(match[1]) * (60 if match[2].startswith(('мин','min')) else 1) if match else (5 if kind == 'sfx' else 24)
        maximum = 20 if kind == 'sfx' else 120
        if not 1 <= duration <= maximum:
            raise ServiceError(f'Онлайн-модель поддерживает от 1 до {maximum} секунд.')
        if alternative:
            score, composer = compose(text)
            label = ('Solar Mini 4.5' if composer.startswith('upstage/') else 'LFM3') + ' · MIDI'
            file = upload(base, midi_file(score, duration), midi=True)
            args = [file, 'Render as-is', 'Super GM', '44100', True, -1, -1, 'Do not align', 0, False, False, False]
        else:
            args = ['small-' + kind, text, duration, 8, 1.0, 'pingpong', seed]
    else:
        if kind != 'film' and not 1 <= len(refs) <= (4 if kind == 'edit' else 1):
            raise ServiceError('Прикрепите фото к запросу.')
        if alternative and kind == 'edit' and (len(refs) > 2 or (combine and len(refs) != 2)):
            raise ServiceError('InstructPix2Pix принимает один снимок для правки или два для совмещения.')
        files, sizes = [], []
        for url in refs:
            raw = base64.b64decode(url.split(',', 1)[1], validate=True)
            blob, width, height = png(raw)
            sizes.append((width, height))
            if len(blob) > 12*MB:
                raise ServiceError('Размер одного снимка после преобразования превышает 12 МБ.')
            if alternative and kind == 'animate':
                files.extend(upload(base, frame) for frame in keyframes(blob, text))
            else:
                files.append(upload(base, blob))
        if alternative and kind == 'animate':
            args = [files, 4, 3]
        elif kind == 'enhance':
            args = [files[0], '4x' if job.get('upscale') else '2x']
        elif alternative == 'filters' and len(files) == 2:
            # rembg extracts the foreground and composites it on the server.
            fw, fh = sizes[0]
            scale = min(width / fw, height / fh)
            w, h = max(1, round(fw*scale)), max(1, round(fh*scale))
            left = 0 if re.search('слева|left', text.lower()) else width-w if re.search('справа|right', text.lower()) else (width-w)//2
            args = [files[0], False, files[1], left, height-h, 'size (width and height)', 1, 1, w, h, False]
        elif alternative == 'filters':
            scale = min(1, 1000 / max(width, height))
            args = [files[0], round(width*scale), round(height*scale), 0, 1, effect]
        elif alternative and kind == 'edit':
            args = [files[0], files[1] if len(files) == 2 else None, 0.5, text]
            args += [15, 1.5, 7, seed, False] if len(files) == 2 else [10, 1.25, 9, seed, False]
        elif kind == 'edit':
            args = [[{'image': f, 'caption': None} for f in files], text, seed, False, 1.0, 4, 256, 256, False]
        else:
            args = [text, 'blurry, distorted', files[0] if files else None, None,
                    512, 704, 'image-to-video' if files else 'text-to-video', 2, 9, seed, False, 1, True]
    result = call(base, method, args, index)
    if kind == 'stt':
        # Whisper returns a list of caption files. Only read the bounded SRT transcript.
        caption = next(f for f in result if f['path'].endswith('.srt'))
        srt = download(base, caption).decode('utf-8-sig').replace('\r', '')
        result = ' '.join(' '.join(chunk.splitlines()[2:]) for chunk in srt.strip().split('\n\n')).strip()
        if not result or len(result) > 20000:
            raise ServiceError('Сервис не распознал речь.')
        return dict(provider=label, text=result.strip())
    data = download(base, result)
    if kind in ('enhance', 'edit'):
        return picture(label, data, (width, height) if kind == 'enhance' and not job.get('upscale') else None)
    video = kind in ('film', 'animate')
    if len(data) < 512 or not (data[4:8] == b'ftyp' if video else data[:4] == b'RIFF' and data[8:12] == b'WAVE'):
        raise ServiceError('Сервис вернул неподдерживаемый формат.')
    ext, mime = ('mp4', 'video/mp4') if video else ('wav', 'audio/wav')
    return dict(provider=label, name='Nekko-' + kind + '.' + ext,
                data='data:' + mime + ';base64,' + encode(data), caption='Онлайн · ' + label)


if __name__ == '__main__':
    try:
        answer = execute(json.load(sys.stdin))
    except ServiceError as exc:
        answer = {'error': str(exc)}
    except error.HTTPError as exc:
        answer = {'error': 'Сервис временно ограничил запросы.' if exc.code == 429 else f'Сервис недоступен (HTTP {exc.code}).'}
    except (OSError, TimeoutError):
        answer = {'error': 'Не удалось подключиться к сервису. Проверьте сеть.'}
    except Exception:
        answer = {'error': 'Не удалось обработать ответ сервиса.'}
    print(json.dumps(answer, ensure_ascii=False))
