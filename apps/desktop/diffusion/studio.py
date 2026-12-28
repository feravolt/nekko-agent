"""Local media worker. One request on stdin, progress and one bounded result on stdout."""
import base64
import ctypes
import gc
import io
import json
import math
import os
import re
import secrets
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# Audio-only jobs do not need the image stack or a DirectML runtime.
ROOT = Path('C:/AI/MODELS')

RUNTIME = HERE / "media"
SPEECH = ROOT / "audio/tts/kokoro-ru-v2"
FFMPEG = Path(os.environ["SystemRoot"]) / "ffmpeg.exe"
BASE_FPS = 12


def contain_children():
    """Close the job with this worker, including when the user presses Stop."""
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(k.CreateJobObjectW(None, None))
    info = (ctypes.c_uint32 * 36)()
    info[4] = 0x2000
    if not job or not k.SetInformationJobObject(job, 9, info, ctypes.sizeof(info)) or not k.AssignProcessToJobObject(job, ctypes.c_void_p(-1)):
        raise ctypes.WinError(ctypes.get_last_error())


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def run(command, work, name, *, data=None, capture=False, timeout=1500):
    if not Path(command[0]).is_file():
        raise FileNotFoundError(f'Не найден {Path(command[0]).name}. Проверьте комплект локальных движков.')
    with (work / 'engine.log').open('wb') as log:
        result = subprocess.run(list(map(str, command)), cwd=work, input=data,
                                stdout=subprocess.PIPE if capture else log, stderr=log,
                                timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        with (work / 'engine.log').open('rb') as log:
            log.seek(max(0, log.seek(0, os.SEEK_END) - 16384))
            tail = log.read().decode(errors='replace')
        if os.environ.get('NEKKO_STUDIO_DEBUG') == '1':
            print(tail[-1500:], file=sys.stderr)
        if re.search(r'out of (?:device |video )?memory|hipErrorOutOfMemory|VK_ERROR_OUT_OF_DEVICE_MEMORY|failed to allocate (?:GPU|device) memory', tail, re.I):
            raise MemoryError(f'{name} не хватило памяти.')
        raise RuntimeError(f'{name} завершился с ошибкой {result.returncode}. Проверьте модели и свободную видеопамять.')
    return result.stdout


def model(pattern):
    paths = sorted(ROOT.glob(pattern))
    if len(paths) != 1 or not paths[0].is_file():
        raise FileNotFoundError(f'Нужен один файл {pattern} в C:\\AI\\MODELS.')
    return paths[0]


def textval(obj, name, limit=1200):
    v = obj.get(name)
    if not isinstance(v, str) or v.strip().lower() in ('none', 'null', 'false'):
        return ''
    return v.strip().replace('\x00', '')[:limit]


def number(v, default, low, high):
    try:
        return min(high, max(low, float(v)))
    except (ValueError, TypeError):
        return default


def duration(text, proposed, kind):
    limits = {'film': (4, 1, 60), 'music': (24, 4, 300), 'sfx': (5, 1, 20)}
    # Do not read times in quoted lyrics as generation instructions.
    description = re.split(r'[«“"]|\[(?:verse|chorus)\]', text, maxsplit=1, flags=re.I)[0]
    clock = re.search(r'(?<![\d:])(\d{1,2}):([0-5]\d)(?![\d:])', description)
    if clock and clock[0] not in ('16:09', '9:16'):
        proposed = 60 * int(clock[1]) + int(clock[2])
    else:
        words = {'одну': 1, 'одна': 1, 'one': 1, 'a': 1, 'две': 2, 'два': 2, 'two': 2,
                 'три': 3, 'three': 3, 'четыре': 4, 'four': 4, 'пять': 5, 'five': 5, 'полторы': 1.5}
        unit = r'мин(?:ут[а-я]*)?|m(?:in(?:utes?)?)?|с(?:ек[а-я]*)?|s(?:ec(?:onds?)?)?'
        pattern = r'(?<![\w.,])(\d{1,4}(?:[.,]\d+)?|' + '|'.join(words) + r')[\s-]*(' + unit + r')(?:н[а-яё]*)?\b'
        values = {}
        for match in re.finditer(pattern, description.lower()):
            value, label = match.groups()
            multiplier = 60 if label.startswith(('m', 'м')) else 1
            values.setdefault(multiplier, multiplier * (words[value] if value in words else float(value.replace(',', '.'))))
        if values:
            proposed = sum(values.values())
        elif compound := re.search(r'(одно|двух|тр[её]х|четыр[её]х|пяти)минутн', description.lower().replace('ё', 'е')):
            proposed = 60 * ('одно', 'двух', 'трех', 'четырех', 'пяти').index(compound[1]) + 60
        elif re.search(r'на минуту|минутн(?:ый|ое|ую)|one.minute|minute.long', description, re.I):
            proposed = 60
    return round(number(proposed, *limits[kind]))


def segments(seconds):
    # Balanced whole seconds avoid a one-frame tail. Each boundary has a shared anchor.
    count = math.ceil(seconds / 3)
    return [seconds // count + (i < seconds % count) for i in range(count)]


def plan(request):
    kind, text = request['kind'], request['text'].strip()
    supplied = request.get('plan')
    props = supplied if isinstance(supplied, dict) else {}
    p = {key: textval(props, key, 4000 if key == 'lyrics' else 1000)
         for key in ('scene', 'style', 'lyrics', 'speech', 'sfx', 'voice', 'language')}
    p['kind'] = kind
    p['planned'] = bool(props)
    p['scene'] = p['scene'] or text[:1000]
    p['speed'] = number(props.get('speed'), 1, .75, 1.35)
    p['portrait'] = props.get('portrait') is True or bool(re.search(r'вертикальн|9[:×]16|portrait video', text, re.I))
    p['seed'] = secrets.randbelow(2147483646) + 1
    p['seconds'] = duration(text, props.get('seconds'), kind)
    if kind == 'sfx':
        p['sfx'] = p['sfx'] or p['scene']
        return p
    if kind == 'music':
        p['style'] = p['style'] or text[:1000]
        quoted = re.search(r'(?:текст(?:ом)?|слова(?:ми)?|lyrics)\s*[:—-]?\s*[«“"]([^»”"]+)[»”"]', text, re.I)
        if quoted:
            p['lyrics'] = quoted[1][:4000]
        elif supplied_lyrics := re.search(r'(?:^|\s)(?:слова|текст песни|lyrics)\s*:\s*(.+)|((?:\[verse(?: \d+)?\]|\[chorus\]).+)', text, re.I | re.S):
            p['lyrics'] = (supplied_lyrics[1] or supplied_lyrics[2]).strip()[:4000]
    if re.search(r'без (?:слов|вокала)|инструментальн|instrumental|no vocals', text, re.I):
        p['lyrics'] = ''
    if kind == 'film':
        dialog = re.search(r'(?:говорит|произносит|скажет|озвучь|says?|speaks?|narrates?)\s*[:—-]?\s*[«“"]([^»”"]+)[»”"]', text, re.I)
        if dialog:
            p['speech'] = dialog[1][:500]
        if not props and re.search(r'музык|саундтрек|music|soundtrack', text, re.I):
            p['style'] = text[:500]
        if re.search(r'без (?:музыки и )?(?:голоса|речи|слов)|no speech|no voice', text, re.I):
            p['speech'] = ''
        if re.search(r'без музык|no music|without music', text, re.I):
            p['style'] = ''
        if re.search(r'без (?:эффектов|шумов)|no sfx', text, re.I):
            p['sfx'] = ''
        if re.search(r'без звука|немое видео|silent video|no audio|mute video', text, re.I):
            p['style'] = p['speech'] = p['sfx'] = ''

        p['lips'] = bool(p['speech'] and (props.get('lips') is True or dialog)
                         and not re.search(r'за кадром|закадров|voice.?over|off.?screen', text, re.I))
    p['language'] = 'ru' if re.search('[А-Яа-яЁё]', p['speech'] or p['lyrics'] or text) else 'en'
    if p['voice'] not in ('masha', 'dima', 'sveta'):
        p['voice'] = 'dima' if re.search(r'мужск|male voice|man says', text, re.I) else 'masha'
    return p


def sfx(p, work):
    emit(stage='SA3 · звуковые эффекты')
    out = work / 'fx.wav'
    args = [RUNTIME / 'sa3/sa3-generate.exe']
    for arg, pattern in [('tok', '*vocab*'), ('t5', '*encoder*'), ('cond', '*conditioner*'),
                         ('dit', '*-dit-*'), ('same', '*-same-*')]:
        args.extend(['--'+arg, model('audio/sfx/'+pattern+'.gguf')])
    run([*args, '--prompt', p['sfx'], '--duration', p['seconds'], '--steps', 8, '--threads', 8,
         '--seed', p['seed'], '--out', out], work, 'SA3')
    return out


ACE = ROOT / 'music/ace-step-1.5/turbo/ace-step-1.5-turbo-q8_0.gguf'


def vocal_score(work, song, lyrics):
    # No transcription prompt or forced language. A translated or instrumental
    # take should not pass on the strength of the caption alone.
    whisper = HERE / 'whisper-cli.exe'
    stt = next(ROOT.glob('audio/stt/ggml-large-v3-turbo-q8_0.bin'), None)
    if not whisper.exists() or not stt:
        return None
    emit(stage='Whisper · проверяю русский вокал')
    clip = work / 'check.wav'
    ff(work, '-i', song, '-t', 45, '-ar', 16000, '-ac', 1, '-c:a', 'pcm_s16le', clip)
    prefix = work / 'lyrics'
    prefix.with_suffix('.txt').unlink(missing_ok=True)
    run([whisper, '-m', stt, '-l', 'auto', '-t', 8, '-nt', '-otxt', '-of', prefix, '-f', clip],
        work, 'Whisper', timeout=180)
    recognized = prefix.with_suffix('.txt').read_text(encoding='utf-8-sig')
    return lyric_match(lyrics, recognized)


def lyric_match(lyrics, recognized):
    from collections import Counter
    def words(text):
        return re.findall('[а-я]+', text.lower().replace('ё', 'е'))
    target = Counter(words(lyrics))
    actual = Counter(words(recognized))
    hits = sum((target & actual).values())
    return hits / max(1, min(sum(target.values()), max(8, sum(actual.values()))))


def music(p, work):
    lyrics = p['lyrics'].strip()
    ru = bool(re.search('[А-Яа-яЁё]', lyrics))
    if not ACE.is_file():
        raise FileNotFoundError('Установите ACE-Step 1.5 Turbo Q8 или включите онлайн-музыку в настройках.')
    language = 'ru' if ru else 'en'
    style = p['style']
    if lyrics:
        if not lyrics.startswith('['):
            lyrics = '[Verse]\n' + lyrics
        name = 'Russian' if ru else 'English'
        style = f'{name} song, clear articulate lead vocals in {name}, {style}, close microphone, no instrumental intro'
    else:
        style += ', instrumental, no vocals'
    best, score = None, -1
    for attempt in range(2):
        emit(stage='ACE-Step 1.5 Turbo · ' + ('повторяю вокал' if attempt else 'создаю музыку'))
        dest = work / f'music{attempt}.wav'
        run([RUNTIME / 'audio/audiocpp_cli.exe', '--task', 'gen', '--family', 'ace_step',
             '--model', ACE, '--backend', 'vulkan', '--threads', 8, '--task-route', 'text2music',
             '--session-option', 'ace_step.mem_saver=true', '--session-option', 'ace_step.vae_tile_frames=128',
             '--session-option', 'ace_step.vae_tile_overlap_frames=24',
             '--text', style, '--lyrics', lyrics or '[Instrumental]', '--request-option', 'language='+language,
             '--request-option', 'use_cot_caption=false', '--duration-seconds', max(16 if lyrics else 4, p['seconds']),
             '--seed', (p['seed'] + attempt * 104729) % 2147483647, '--out', dest], work, 'ACE-Step')
        if not ru:
            return 'ACE-Step Turbo Q8', dest
        try:
            match = vocal_score(work, dest, lyrics)
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            match = None
        if match is None:
            return 'ACE-Step Turbo Q8 · вокал не проверен', best or dest
        if match > score:
            score, best = match, dest
        if score >= .55:
            return 'ACE-Step Turbo Q8', best
    return 'ACE-Step Turbo Q8 · проверьте совпадение вокала с текстом', best


def speech(p, work):
    emit(stage='Kokoro · синтез речи')
    out = work / 'voice.wav'
    request = dict(text=p['speech'], language=p['language'], voice=p['voice'], speed=p['speed'])
    run([SPEECH / 'runtime/python.exe', '-I', '-B', '-X', 'utf8', HERE / 'speech.py', str(out)],
        work, 'Kokoro', data=json.dumps(request).encode('utf8'), timeout=180)
    with wave.open(str(out)) as f:
        duration = f.getnframes() / f.getframerate()
    if duration > p['seconds']:
        p['seconds'] = min(60, math.ceil(duration))
        if duration > 75:
            raise ValueError('Реплика длиннее ролика. Пожалуйста, сократите текст до минуты.')
        if duration > 60:
            fitted = work / 'voice-fit.wav'
            ff(work, '-i', out, '-af', f'atempo={duration/59.95}', fitted)
            out = fitted
    return out


def ff(work, *args, capture=False):
    return run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', *args], work, 'FFmpeg', capture=capture)


def wan(p, work, photo):
    from moss import Image, ImageOps
    emit(stage='Wan 2.2 TI2V · 480p')
    width, height = (480, 832) if p['portrait'] else (832, 480)
    frames = p['seconds'] * BASE_FPS + 1
    first, mask, base = '', '', 'init'
    if photo:
        # Wan's first latent encodes one still, later latents encode groups of four
        # frames. Feeding a temporal latent back as a still amplifies contrast.
        source = photo if isinstance(photo, bytes) else base64.b64decode(photo.split(',', 1)[1], validate=True)
        with Image.open(io.BytesIO(source),
                        formats=['JPEG', 'PNG', 'WEBP']) as image:
            if image.width * image.height > 48_000_000 or getattr(image, 'is_animated', False):
                raise ValueError('Нужен один неподвижный кадр до 48 Мп.')
            ImageOps.fit(ImageOps.exif_transpose(image).convert('RGB'), (width, height),
                         method=Image.Resampling.LANCZOS).save(work / 'first.png')
        first = '''
    first_frame = image::load("first.png")
    pixels = tensor::unsqueeze(image::to_f32(first_frame, channels = 3), axis = 2)
    first_latent = vae_to_dit_latents(vae, vae_encode(vae, pixels, rng = rng))'''
    if first:
        first += '''
    shape = tensor::shape(init)
    mask_blank = tensor::full([shape[0], shape[1], shape[2], 1, 1], 1)
    base = tensor::replace_slice(init, first_latent, axis = 2, start = 0)
    video_mask = tensor::index_fill(mask_blank, axis = 2, indices = [0], value = 0)'''
        mask, base = ', base = base, denoise_mask = video_mask, mask_input = true', 'base'
    t5 = model('text/umt5-xxl-encoder-*.gguf').as_posix()
    script = f'''var {{ prompt = "" }}
fn main() {{
    base_model = load_dit("{model('video/wan22-ti2v-5b-turbo-*.gguf').as_posix()}", family = "wan2_2_ti2v")
    loras = load_loras(["{model('loras/DR34ML4Y_TI2V_5B*.safetensors').as_posix()}"])
    model = apply_loras(base_model, loras, weights = [1.0])
    text = load_text_encoder("{t5}", family = "wan2_2_ti2v", t5_path = "{t5}")
    vae = load_vae("{model('vae/wan22-vae-*.safetensors').as_posix()}", family = "wan2_2_ti2v", params_backend = "cpu")
    rng = make_rng("cuda", seed = {p['seed']})
    init = tensor::zeros(latent_shape(vae, width = {width}, height = {height}, frames = {frames})){first}
    positive = encode_prompt(text, prompt, width = {width}, height = {height})
    pos = predictor(model, positive)
    sigmas = make_sigmas(pos, latent = {base}, steps = 4, scheduler = "simple", flow_shift = 3.0)
    start = add_noise(pos, {base}, tensor::randn_like(init, rng = rng), sigma = sigmas[0])
    latent = sample(start, sigmas, predict = pos, method = "euler", rng = rng{mask}, cache = cache(mode = "cache_dit", residual_diff_threshold = 0.04, max_warmup_steps = 1, fn_compute_blocks = 16, bn_compute_blocks = 2))
    return {{raw = dit_to_vae_latents(vae, latent)}}
}}
'''
    (work / 'wan.dgl').write_text(script, encoding='utf8')
    run([HERE / 'sd-cli.exe', '-M', 'dgl', '--max-vram', '6.25', '--script', 'wan.dgl', '--dgl-arg', 'prompt='+p['scene'],
         '--tensor', 'raw', 'raw.npy', '-t', 8], work, 'Wan')
    return frames


def session(path):
    from moss import ort
    opts = ort.SessionOptions()
    opts.enable_mem_pattern = False
    opts.intra_op_num_threads = 4
    opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
    return ort.InferenceSession(str(path), opts, providers=['DmlExecutionProvider', 'CPUExecutionProvider'])


def limit_drift(latent, ceiling):
    from moss import np
    # Conditioned extensions can accumulate excess contrast. Use the first
    # shot's range as a ceiling for later groups, without amplifying quiet shots.
    # Group zero is a single still and has a different variance.
    temporal = latent[:, :, 1:]
    spread = temporal.std(axis=(1, 3, 4), keepdims=True)
    if ceiling is None:
        return max(.5, float(spread.max()) * 1.04)
    temporal *= ceiling / np.maximum(spread, ceiling)
    return ceiling


def decode_strips(latent, net, state):
    """Decode 480p in fixed-shape strips. Keep causal history for each strip separately."""
    from moss import np
    h, w = latent.shape[-2:]
    # Each 24x30 latent strip spans 384x480 pixels. Neighbours share 160px.
    if (h, w) not in ((52, 30), (30, 52)):
        feed = {'latent': np.ascontiguousarray(latent)}
        feed.update({'cache'+str(n): v for n, v in enumerate(state)})
        pixels, *updated = net.run(None, feed)
        return pixels, updated

    vertical = h > w
    joined, updated = None, []
    # Crop the first and last two latent cells from the transition, then crossfade.
    ramp = np.clip((np.arange(160, dtype=np.float32) - 32 + .5) / 96, 0, 1)
    for idx, pos in enumerate((0, 14, 28)):
        strip = latent[..., pos:pos+24, :] if vertical else latent[..., pos:pos+24]
        feed = {'latent': np.ascontiguousarray(strip)}
        if state:
            feed.update({'cache'+str(n): v for n, v in enumerate(state[idx])})
        pixels, *cache = net.run(None, feed)
        updated.append(cache)
        strip = pixels.swapaxes(-1, -2) if vertical else pixels
        if strip.shape[-2:] != (480, 384):
            raise RuntimeError('Неожиданный размер фрагмента LightVAE.')
        if joined is None:
            joined = np.empty((*strip.shape[:-1], 832), dtype=strip.dtype)
        start = pos * 16
        if idx:
            seam = joined[..., start:start+160]
            seam += (strip[..., :160] - seam) * ramp
            joined[..., start+160:start+384] = strip[..., 160:]
        else:
            joined[..., :384] = strip
    return (joined.swapaxes(-1, -2) if vertical else joined), updated


def decode(work, frames, previous):
    import moss
    from moss import np
    latent = np.load(work / 'raw.npy')
    if not np.isfinite(latent).all():
        raise FloatingPointError('Wan')
    ceiling = limit_drift(latent, previous[2] if previous else None)
    decoder = None
    # At most one segment (37 RGB frames) stays in memory. A continuation
    # shares its unmodified first frame and the matching decoder state.
    state, images = (previous[0], [previous[1]]) if previous else ([], [])
    for i in range(len(images), latent.shape[2]):
        emit(stage=f'LightVAE Pro · {i+1}/{latent.shape[2]}')
        if decoder is None:
            decoder = session(model('vae/lightvae-pro-*/' + ('step' if i else 'start') + '.onnx'))
        pixels, state = decode_strips(latent[:, :, i:i+1], decoder, state)
        if i == 0:
            # Do not retain both 1.38 GB DirectML sessions at once.
            decoder = None
        if not np.isfinite(pixels).all():
            raise FloatingPointError('LightVAE')
        for rgb in pixels[0].transpose(1, 2, 3, 0):
            images.append(moss.as_image((rgb+1)*127.5))
    if len(images) != frames:
        raise RuntimeError('LightVAE вернул неполную последовательность.')
    return images, (state, images[-1], ceiling)


def mel(work, voice):
    from moss import np
    data = ff(work, '-i', voice, '-ar', 16000, '-ac', 1, '-f', 'f32le', 'pipe:1', capture=True)
    signal = np.frombuffer(data, dtype='<f4')
    samples = np.pad(np.r_[signal[0], signal[1:] - .97 * signal[:-1]], 400, mode='reflect')
    blocks = np.lib.stride_tricks.sliding_window_view(samples, 800)[::200]
    spectrum = np.abs(np.fft.rfft(blocks * np.hanning(801)[:-1])).T
    logstep = math.log(6.4) / 27
    bands = np.linspace(55 * .015, 15 + math.log(7.6)/logstep, 82)
    edges = np.where(bands < 15, bands / .015, 1000 * np.exp(logstep*(bands-15)))
    ramps = (np.fft.rfftfreq(800, 1/16000) - edges[:, None])
    lower = ramps[:-2] / np.diff(edges)[:-1, None]
    upper = -ramps[2:] / np.diff(edges)[1:, None]
    weights = np.minimum(lower, upper).clip(0) * (2 / (edges[2:] - edges[:-2]))[:, None]
    db = 20*np.log10(np.maximum(1e-5, weights @ spectrum)) - 20
    return (8*(db+100)/100-4).clip(-4, 4).astype(np.float32)


def lipsync(net, image, face, mel_chunk):
    import moss
    from moss import Image, np
    x, y, w, h = face[1]
    box = (max(0, round(x)), max(0, round(y)), min(image.width, round(x+w)), min(image.height, round(y+h*1.10)))
    crop = image.crop(box)
    bgr = np.asarray(crop.resize((96, 96)))[:, :, ::-1].astype(np.float32) / 255
    masked = bgr.copy()
    masked[48:] = 0
    target = np.concatenate([masked, bgr], axis=2).transpose(2, 0, 1)[None]
    result = net.run(None, {'source': mel_chunk[None, None], 'target': target})[0][0]
    rgb = moss.as_image(result[::-1].transpose(1, 2, 0) * 255)
    mask = Image.new('L', (96, 96))
    moss.ImageDraw.Draw(mask).ellipse((10, 49, 86, 93), fill=255)
    mask = mask.filter(moss.ImageFilter.GaussianBlur(5))
    image.paste(rgb.resize(crop.size), box, mask.resize(crop.size))


def video_filter(image, network, scale):
    import moss
    from moss import Image, np
    # All tiles use the same padded shape. Two halves eliminate redundant border work.
    w, h = image.size
    tw, th = (w // 2, h) if w > h else (w, h // 2)
    pad = 64 if scale == 1 else 32
    pixels = np.pad(np.asarray(image), ((pad, pad), (pad, pad), (0, 0)), mode='reflect')
    dest = Image.new('RGB', (w * scale, h * scale))
    for y in range(0, h, th):
        for x in range(0, w, tw):
            tile = pixels[y:y+th+2*pad, x:x+tw+2*pad].astype(np.float32) / 255
            border = pad * scale
            out = network(tile)[0][0, :, border:-border, border:-border].transpose(1, 2, 0)
            dest.paste(moss.as_image(out * 255), (x * scale, y * scale))
    return dest


def save_frame(image, size, path):
    from moss import Image, ImageOps
    ImageOps.fit(image, size, method=Image.Resampling.LANCZOS).save(path, compress_level=1)


def detail(p, work, voice, images, offset, anchor=None):
    import moss
    from moss import np
    from concurrent.futures import ThreadPoolExecutor

    audio = mel(work, voice) if voice and p['lips'] else None
    net = session(model('detailers/lipsync/wav2lip_gan_96*.onnx')) if audio is not None else None
    stats = {'providers': {}, '_models': {}}
    size = (720, 1280) if p['portrait'] else (1280, 720)
    matched = 0
    dest = work / 'detail'
    dest.mkdir()
    # Resize and write one result while the GPU works on the next frame.
    # Never submit unbounded 4x images or share a DirectML session across threads.
    pending = None
    with ThreadPoolExecutor(max_workers=1) as writer:
        for i, image in enumerate(images):
            emit(stage=f'Детализация и увеличение · {i+1}/{len(images)}')
            target = dest / f'{i:08d}.png'
            if i == 0 and anchor is not None and audio is None:
                target.write_bytes(anchor)
                continue
            image = moss.restore_faces(image, stats)
            image = video_filter(image, moss.cached_network(moss.GATER, stats), 1)
            idx = offset * 80 + int(i * 80 / BASE_FPS)
            if net and idx < audio.shape[1]:
                faces = moss.detect(image, stats, speaker=True)
                if len(faces) == 1:
                    part = audio[:, idx:idx+16]
                    lipsync(net, image, faces[0], np.pad(part, ((0, 0), (0, 16-part.shape[1])), mode='edge'))
                    matched += 1
            image = video_filter(image, moss.cached_network(moss.CLEAR, stats), 4)
            if pending is not None:
                pending.result()
            pending = writer.submit(save_frame, image, size, target)
        if pending is not None:
            pending.result()
    return matched


def render_part(p, work, photo, voice, offset, output_file, previous):
    for attempt in range(2):
        frames = wan(dict(p, seed=(p['seed'] + attempt * 104729) % 2147483647), work, photo)
        try:
            images, state = decode(work, frames, previous)
            break
        except FloatingPointError as err:
            if attempt:
                raise
            emit(stage=f'{err} · повторяю фрагмент из-за ошибки вычисления')
    gc.collect()
    matched = detail(p, work, voice, images, offset, previous[3] if previous else None)
    del images
    # If lips can move, always re-evaluate the boundary at its audio offset.
    anchor = None if voice and p['lips'] else (work / 'detail' / f'{frames-1:08d}.png').read_bytes()
    gc.collect()
    emit(stage='RIFE · интерполяция до 24 кадров/с')
    dest = work / 'smooth'
    dest.mkdir()
    count = 2 * frames - 1
    run([RUNTIME / 'rife/rife-ncnn-vulkan.exe', '-i', 'detail', '-o', dest,
         '-m', model('detailers/interpolation/rife-v4.6-*/flownet.param').parent,
         '-n', count, '-g', 0, '-f', '%08d.png'], work, 'RIFE')
    output = sorted(dest.glob('*.png'))
    if len(output) != count:
        raise RuntimeError('RIFE не закончил интерполяцию.')
    emit(stage='Собираю MP4')
    args = ['-framerate', 24, '-start_number', int(output[0].stem), '-i', dest/'%08d.png']
    # The last interpolated frame is the next segment's first frame.
    ff(work, *args, '-frames:v', count-1, '-c:v', 'libx264', '-threads', 8, '-crf', 17, '-preset', 'fast',
       '-vf', 'scale=out_color_matrix=bt709,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709',
       '-color_trc', 'bt709', output_file)
    boundary = io.BytesIO()
    state[1].save(boundary, 'PNG', compress_level=1)
    return matched, boundary.getvalue(), (*state, anchor)


def movie(p, work, photo, voice, tracks):
    durations = segments(p['seconds'])
    files = []
    offset = matched = 0
    previous = None
    index = 0
    while index < len(durations):
        seconds = durations[index]
        emit(stage=f'Фрагмент {index+1}/{len(durations)} · {offset} из {p["seconds"]} с')
        output_file = work / f'part{index:02}.mp4'
        # Only one segment of lossless frames resides on disk at a time.
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            part = dict(p, seconds=seconds, seed=(p['seed'] + index) % 2147483647)
            try:
                hits, photo, previous = render_part(part, Path(tmp), photo, voice, offset, output_file, previous)
            except (FloatingPointError, MemoryError) as err:
                if isinstance(err, MemoryError):
                    if seconds == 1:
                        raise RuntimeError(f'{err} Освободите видеопамять и повторите попытку.') from err
                    emit(stage='Мало видеопамяти. Продолжаю более короткими фрагментами.')
                if seconds == 1:
                    raise RuntimeError(f'{err} вернул повреждённый кадр после повторной попытки.') from err
                # Keep the last valid anchor and completed scenes. Shorter attention
                # windows also reduce peak memory on cards with a small VRAM budget.
                if isinstance(err, MemoryError):
                    # Cap all remaining parts too. Do not repeat the oversized allocation.
                    left = sum(durations[index:])
                    limit = seconds - 1
                    durations[index:] = [limit] * (left // limit) + ([left % limit] if left % limit else [])
                else:
                    durations[index:index+1] = [seconds-1, 1]
                continue
        index += 1
        matched += hits
        offset += seconds
        files.append(f"file '{output_file.name}'\n")
    (work / 'parts.txt').write_text(''.join(files), encoding='ascii')
    args = ['-f', 'concat', '-safe', 1, '-i', 'parts.txt']
    if tracks:
        filters = []
        for i, (_, path, gain) in enumerate(tracks, 1):
            args.extend(['-i', path])
            filters.append(f'[{i}:a]aresample=48000,volume={gain}[s{i}]')
        sources = ''.join(f'[s{i+1}]' for i in range(len(tracks)))
        filters.append(f'{sources}amix=inputs={len(tracks)}:duration=longest:normalize=0,alimiter=limit=0.94,apad[a]')
        args.extend(['-filter_complex', ';'.join(filters), '-map', '0:v', '-map', '[a]', '-c:a', 'aac', '-ac', 2, '-b:a', '192k'])
    out = work / 'movie.mp4'
    ff(work, *args, '-t', p['seconds'], '-c:v', 'copy', '-movflags', '+faststart', out)
    note = ' · Wav2Lip' if matched else (' · нет однозначного лица для синхронизации' if p['lips'] else '')
    return out, 'Wan 2.2 · 720p · 24 кадра/с'+note


def create(request, work):
    p = plan(request)
    tracks, voice = [], None
    if p['kind'] == 'film' and p['speech']:
        voice = speech(p, work)
        tracks.append(('Kokoro', voice, 1.0))
    if p['kind'] in ('music', 'film') and p['style']:
        engine, track = music(p, work)
        tracks.append((engine, track, .28 if voice else .85))
    if p['kind'] in ('sfx', 'film') and p['sfx']:
        tracks.append(('SA3', sfx(p, work), .44 if tracks else 1.0))
    labels = [label for label, _, _ in tracks]
    if p['kind'] == 'film':
        out, info = movie(p, work, request.get('photo'), voice, tracks)
        labels.insert(0, info)
        mime = 'video/mp4'
    else:
        out = work / 'sound.mp3'
        ff(work, '-i', tracks[0][1], '-t', p['seconds'], '-c:a', 'libmp3lame', '-b:a', '224k', out)
        mime = 'audio/mpeg'
    if not 1000 < out.stat().st_size <= (384 if p['kind'] == 'film' else 20) * 1024 * 1024:
        raise ValueError('Не удалось сохранить результат. Выберите более короткую длительность.')
    library = os.environ.get('NEKKO_FILMS_DIR')
    if library and mime == 'video/mp4' and out.stat().st_size > 12 * 1024 * 1024:
        directory = Path(library)
        directory.mkdir(parents=True, exist_ok=True)
        name = secrets.token_hex(32)
        destination = directory / (name + '.mp4')
        try:
            # The temporary segment directory is removed after the response.
            # A link publishes the complete file without copying its payload.
            os.link(out, destination)
        except OSError:
            import shutil
            with out.open('rb') as src, destination.open('xb') as stream:
                shutil.copyfileobj(src, stream, length=2**20)
        url = 'nekko-film:' + name
    else:
        data = base64.b64encode(out.read_bytes()).decode('ascii')
        url = f'data:{mime};base64,{data}'
    if not p['planned']:
        labels.append('без разбора Swift')
    return dict(name='Nekko-'+p['kind']+out.suffix, data=url, caption=' · '.join(labels))


if __name__ == '__main__':
    try:
        contain_children()
        with tempfile.TemporaryDirectory(prefix='nekko-studio-') as folder:
            result = create(json.load(sys.stdin), Path(folder))
        emit(**result)
    except Exception as exc:
        if os.environ.get('NEKKO_STUDIO_DEBUG') == '1':
            raise
        emit(error=str(exc)[:240] if isinstance(exc, (ValueError, RuntimeError, FileNotFoundError, MemoryError))
             else 'Не удалось обработать медиа. Проверьте файлы моделей.')
        sys.exit(1)
