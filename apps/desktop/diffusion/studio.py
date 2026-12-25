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
import moss
from moss import Image, ImageOps, np, ort, ROOT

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
        if os.environ.get('NEKKO_STUDIO_DEBUG') == '1':
            print((work / 'engine.log').read_bytes()[-1500:].decode(errors='replace'), file=sys.stderr)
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
    bounds = {'film': (4, 1, 10), 'music': (24, 4, 90), 'sfx': (5, 1, 20)}
    explicit = re.search(r'(?<![\d.])(\d{1,3})\s*(?:с(?:ек[а-я]*)?|s(?:ec(?:onds?)?)?)\b', text, re.I)
    p['seconds'] = round(number(explicit[1] if explicit else props.get('seconds'), *bounds[kind]))
    if kind == 'sfx':
        p['sfx'] = p['sfx'] or p['scene']
        return p
    if kind == 'music':
        p['style'] = p['style'] or text[:1000]
        quoted = re.search(r'(?:текст(?:ом)?|слова(?:ми)?|lyrics)\s*[:—-]?\s*[«“"]([^»”"]+)[»”"]', text, re.I)
        if quoted:
            p['lyrics'] = quoted[1][:4000]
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


def music(p, work):
    emit(stage='YuE2 · создаю музыку')
    dest = work / 'music.wav'
    lyrics = p['lyrics']
    # Very short semantic windows tend to omit the requested words or change language.
    count = (max(16, p['seconds']) if lyrics else p['seconds']) * 25
    style = p['style']
    guidance = []
    if lyrics:
        if not lyrics.startswith('['):
            lyrics = '[Verse]\n' + lyrics
        lang = 'Russian' if p['language'] == 'ru' else 'English'
        style = f'{lang}, {lang} lyrics, {style}, clear lead vocal, no intro, lyrics start immediately'
        guidance = ['--request-option', 'guidance_scale=2.2', '--request-option', 'lyrics_guidance_scale=3.2']
    else:
        style += ', instrumental, no vocals'
    run([RUNTIME / 'audio/audiocpp_cli.exe', '--task', 'gen', '--family', 'yue2', '--model',
         ROOT / 'music/yue2', '--backend', 'vulkan', '--threads', 8,
         '--session-option', 'yue2.model_gguf='+model('music/yue2/yue2-3b-*.gguf').name,
         '--session-option', 'yue2.vae_gguf='+model('music/yue2/yue2-vae-*.gguf').name,
         '--lyrics', lyrics, '--request-option', 'style='+style, *guidance,
         '--request-option', 'cot=off', '--request-option', f'semantic_min_tokens={count-5}',
         '--request-option', f'semantic_max_tokens={count}', '--out', dest], work, 'YuE2')
    return dest


def speech(p, work):
    emit(stage='Kokoro · синтез речи')
    out = work / 'voice.wav'
    request = dict(text=p['speech'], language=p['language'], voice=p['voice'], speed=p['speed'])
    run([SPEECH / 'runtime/python.exe', '-I', '-B', '-X', 'utf8', HERE / 'speech.py', str(out)],
        work, 'Kokoro', data=json.dumps(request).encode('utf8'), timeout=180)
    with wave.open(str(out)) as f:
        duration = f.getnframes() / f.getframerate()
    if duration > p['seconds']:
        p['seconds'] = min(10, math.ceil(duration))
        if duration > 13:
            raise ValueError('Реплика длиннее ролика. Пожалуйста, сократите текст до двух коротких фраз.')
        if duration > 10:
            fitted = work / 'voice-fit.wav'
            ff(work, '-i', out, '-af', f'atempo={duration/9.95}', fitted)
            out = fitted
    return out


def ff(work, *args, capture=False):
    return run([FFMPEG, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', *args], work, 'FFmpeg', capture=capture)


def wan(p, work, photo):
    emit(stage='Wan 2.2 TI2V · 480p')
    width, height = (480, 832) if p['portrait'] else (832, 480)
    frames = p['seconds'] * BASE_FPS + 1
    first, mask, base = '', '', 'init'
    if photo:
        with Image.open(io.BytesIO(base64.b64decode(photo.split(',', 1)[1], validate=True)),
                        formats=['JPEG', 'PNG', 'WEBP']) as image:
            if image.width * image.height > 48_000_000 or getattr(image, 'is_animated', False):
                raise ValueError('Нужен один неподвижный кадр до 48 Мп.')
            ImageOps.fit(ImageOps.exif_transpose(image).convert('RGB'), (width, height),
                         method=Image.Resampling.LANCZOS).save(work / 'first.png')
        first = '''
    first_frame = image::load("first.png")
    pixels = tensor::unsqueeze(image::to_f32(first_frame, channels = 3), axis = 2)
    shape = tensor::shape(init)
    mask_blank = tensor::full([shape[0], shape[1], shape[2], 1, 1], 1)
    first_latent = vae_to_dit_latents(vae, vae_encode(vae, pixels, rng = rng))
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
    run([HERE / 'sd-cli.exe', '-M', 'dgl', '--script', 'wan.dgl', '--dgl-arg', 'prompt='+p['scene'],
         '--tensor', 'raw', 'raw.npy', '-t', 8], work, 'Wan')
    return frames


def session(path):
    opts = ort.SessionOptions()
    opts.enable_mem_pattern = False
    opts.intra_op_num_threads = 4
    opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
    return ort.InferenceSession(str(path), opts, providers=['DmlExecutionProvider', 'CPUExecutionProvider'])


def decode(work, frames):
    start = session(model('vae/lightvae-pro-*/start.onnx'))
    step = session(model('vae/lightvae-pro-*/step.onnx'))
    latent = np.load(work / 'raw.npy')
    state, count = [], 0
    for i in range(latent.shape[2]):
        emit(stage=f'LightVAE Pro · {i+1}/{latent.shape[2]}')
        feed = {'latent': np.ascontiguousarray(latent[:, :, i:i+1])}
        feed.update({'cache'+str(n): v for n, v in enumerate(state)})
        pixels, *state = (step if i else start).run(None, feed)
        if not np.isfinite(pixels).all():
            raise RuntimeError('Ошибка декодирования кадра.')
        for rgb in pixels[0].transpose(1, 2, 3, 0):
            moss.as_image((rgb+1)*127.5).save(work / f'{count}.png', compress_level=1)
            count += 1
    if count != frames:
        raise RuntimeError('LightVAE вернул неполную последовательность.')


def mel(work, voice):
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


def detail(p, work, voice, frames):
    audio = mel(work, voice) if voice and p['lips'] else None
    net = session(model('detailers/lipsync/wav2lip_gan_96*.onnx')) if audio is not None else None
    stats = {'providers': {}, '_models': {}}
    size = (720, 1280) if p['portrait'] else (1280, 720)
    matched = 0
    dest = work / 'detail'
    dest.mkdir()
    for i in range(frames):
        emit(stage=f'Детализация и увеличение · {i+1}/{frames}')
        with Image.open(work / f'{i}.png') as src:
            image = src.convert('RGB')
        image = moss.restore_faces(image, stats)
        image = moss.tiled(image, moss.cached_network(moss.GATER, stats), 1, *moss.tile_shape(image.size, 1))
        idx = int(i * 80 / BASE_FPS)
        if net and idx < audio.shape[1]:
            faces = moss.detect(image, stats, speaker=True)
            if len(faces) == 1:
                part = audio[:, idx:idx+16]
                lipsync(net, image, faces[0], np.pad(part, ((0, 0), (0, 16-part.shape[1])), mode='edge'))
                matched += 1
        image = moss.tiled(image, moss.cached_network(moss.CLEAR, stats), 4, *moss.tile_shape(image.size, 4))
        ImageOps.fit(image, size, method=Image.Resampling.LANCZOS).save(dest / f'{i:08d}.png', compress_level=1)
    return matched


def movie(p, work, photo, voice, tracks):
    frames = wan(p, work, photo)
    decode(work, frames)
    gc.collect()
    matched = detail(p, work, voice, frames)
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
    if tracks:
        filters = []
        for i, (_, path, gain) in enumerate(tracks, 1):
            args.extend(['-i', path])
            filters.append(f'[{i}:a]aresample=48000,volume={gain}[s{i}]')
        sources = ''.join(f'[s{i+1}]' for i in range(len(tracks)))
        filters.append(f'{sources}amix=inputs={len(tracks)}:duration=longest:normalize=0,alimiter=limit=0.94,apad[a]')
        args.extend(['-filter_complex', ';'.join(filters), '-map', '0:v', '-map', '[a]', '-c:a', 'aac', '-ac', 2, '-b:a', '192k'])
    out = work / 'movie.mp4'
    ff(work, *args, '-t', p['seconds'], '-c:v', 'libx264', '-threads', 8, '-crf', 17, '-preset', 'fast',
       '-vf', 'scale=out_color_matrix=bt709,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709',
       '-color_trc', 'bt709', '-movflags', '+faststart', out)
    note = ' · Wav2Lip' if matched else (' · нет однозначного лица для синхронизации' if p['lips'] else '')
    return out, 'Wan 2.2 · 720p · 24 кадра/с'+note


def create(request, work):
    p = plan(request)
    tracks, voice = [], None
    if p['kind'] == 'film' and p['speech']:
        voice = speech(p, work)
        tracks.append(('Kokoro', voice, 1.0))
    if p['kind'] in ('music', 'film') and p['style']:
        tracks.append(('YuE2', music(p, work), .28 if voice else .85))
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
    if not 1000 < out.stat().st_size <= 20 * 1024 * 1024:
        raise ValueError('Не удалось сохранить результат. Выберите более короткую длительность.')
    data = base64.b64encode(out.read_bytes()).decode('ascii')
    if not p['planned']:
        labels.append('без разбора Swift')
    return dict(name='Nekko-'+p['kind']+out.suffix, data=f'data:{mime};base64,{data}', caption=' · '.join(labels))


if __name__ == '__main__':
    try:
        contain_children()
        with tempfile.TemporaryDirectory(prefix='nekko-studio-') as folder:
            result = create(json.load(sys.stdin), Path(folder))
        emit(**result)
    except Exception as exc:
        if os.environ.get('NEKKO_STUDIO_DEBUG') == '1':
            raise
        emit(error=str(exc)[:240] if isinstance(exc, (ValueError, RuntimeError, FileNotFoundError))
             else 'Не удалось обработать медиа. Проверьте файлы моделей.')
        sys.exit(1)
