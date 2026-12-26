"""Anonymous, bounded public APIs. No provider tokens, user paths or remote code."""
import base64
import io
import json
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


def call(base, method, args):
    url = base + '/call/' + method
    task = json.loads(read(url, json.dumps({'data': args}).encode()))['event_id']
    if not re.fullmatch('[a-zA-Z0-9_-]{1,100}', task):
        raise ServiceError('Некорректный номер задания.')
    until = time.monotonic() + 260
    with opener.open(url + '/' + task, timeout=120) as stream:
        state = b''
        while time.monotonic() < until:
            line = stream.readline(MB)
            if not line or len(line) == MB:
                break
            if line.startswith(b'event:'):
                state = line[6:].strip()
            if not line.startswith(b'data:'):
                continue
            if state == b'complete':
                return json.loads(line[5:])[0]
            if state == b'error':
                if b'quota' in line.lower() or b'rate limit' in line.lower():
                    raise ServiceError('Бесплатная квота Hugging Face исчерпана. Повторите позже.')
                raise ServiceError('Hugging Face не выполнил задание. Проверьте доступность модели или повторите позже.')
    raise ServiceError('Сервис не прислал результат вовремя.')


def upload(base, payload, audio=False):
    boundary = secrets.token_hex(16)
    name, mime = ('voice.wav', 'audio/wav') if audio else ('picture.png', 'image/png')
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
    if kind == 'combine':
        kind = 'edit'
    russian = kind == 'tts' and re.search('[а-яё]', text, re.I)
    host, method, label = SPACES['silero' if russian else kind]
    base = 'https://' + host + '.hf.space/gradio_api'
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
        args = ['small-' + kind, text, duration, 8, 1.0, 'pingpong', seed]
    else:
        refs = job.get('images') or []
        if kind != 'film' and not 1 <= len(refs) <= (4 if kind == 'edit' else 1):
            raise ServiceError('Прикрепите фото к запросу.')
        files = []
        for url in refs:
            raw = base64.b64decode(url.split(',', 1)[1], validate=True)
            blob, width, height = png(raw)
            if len(blob) > 12*MB:
                raise ServiceError('Размер одного снимка после преобразования превышает 12 МБ.')
            files.append(upload(base, blob))
        if kind == 'enhance':
            args = [files[0], '4x' if job.get('upscale') else '2x']
        elif kind == 'edit':
            args = [[{'image': f, 'caption': None} for f in files], text, seed, False, 1.0, 4, 256, 256, False]
        else:
            args = [text, 'blurry, distorted', files[0] if files else None, None,
                    512, 704, 'image-to-video' if files else 'text-to-video', 2, 9, seed, False, 1, True]
    result = call(base, method, args)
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
