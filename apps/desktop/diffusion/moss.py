"""One local MOSS frame in, one finished frame out. No model downloads."""
import base64
import io
import json
import math
import sys
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'atomic/packages')]
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFilter, ImageOps

ort.set_default_logger_severity(3)
ROOT = Path('C:/AI/MODELS')
FACES = ROOT / 'detailers/faces'
YUNET = FACES / 'face_detection_yunet_2023mar-FP32-original-2026-11-17.onnx'
GPEN = FACES / 'gpen_bfr_512-FP32-original-2026-11-17.onnx'
SFACE = FACES / 'face_recognition_sface_2021dec-FP32-original-2026-11-17.onnx'
GATER = ROOT / 'detailers/restoration/1xGaterV3Restore-FP32-original-2026-11-17.onnx'
CLEAR = ROOT / 'upscalers/ClearRealityV1-FP32-original-2026-11-17.onnx'
DETECTION, NMS, SIMILARITY = .82, .30, .97
VISIBILITY, FIDELITY, STRENGTH = .20, 1., 1.
FFHQ = [(192.98138, 239.94708), (318.90277, 240.19360), (256.63416, 314.01935),
        (201.26117, 371.41043), (313.08905, 371.15118)]
ARCFACE = [(38.2946, 51.6963), (73.5318, 51.5014), (56.0252, 71.7366),
           (41.5493, 92.3655), (70.7299, 92.2041)]


class Network:
    def __init__(self, path, stats):
        if not path.is_file():
            raise FileNotFoundError(f'Не найдена модель {path.name} в {path.parent}')
        self.path, self.stats = path, stats
        self.device = 'DmlExecutionProvider' in ort.get_available_providers()
        self.session = None

    def __call__(self, pixels):
        tensor = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None], dtype=np.float32)
        while True:
            try:
                if self.session is None:
                    options = ort.SessionOptions()
                    options.intra_op_num_threads = 8
                    options.enable_mem_pattern = False
                    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                    providers = ['CPUExecutionProvider']
                    if self.device:
                        providers.insert(0, 'DmlExecutionProvider')
                    self.session = ort.InferenceSession(str(self.path), options, providers=providers)
                    self.stats['providers'][self.path.stem.split('-')[0]] = self.session.get_providers()[0]
                outputs = self.session.run(None, {self.session.get_inputs()[0].name: tensor})
                if not all(np.isfinite(t).all() for t in outputs):
                    raise ArithmeticError('Некорректные значения на выходе модели')
                return outputs
            except Exception:
                if not self.device:
                    raise
                self.session = None
                self.device = False


def select_faces(candidates, size, *, speaker=False):
    """Global NMS across overlapping crops. Size is the longer side of the box."""
    scale = math.sqrt(math.prod(size) / (640 * 864))
    selected = []
    for score, box, points in sorted(candidates, key=lambda f: -f[0]):
        x, y, w, h = box
        if score < DETECTION or max(w, h) < 32 * scale or (not speaker and max(w, h) > 128 * scale):
            continue
        for _, (a, b, u, v), _ in selected:
            area = max(0, min(x+w, a+u)-max(x, a)) * max(0, min(y+h, b+v)-max(y, b))
            if area > NMS * (w*h + u*v - area):
                break
        else:
            selected.append((score, box, points))
            if len(selected) == 2:
                break
    return selected


def detect(image, stats, *, speaker=False):
    model = cached_network(YUNET, stats)
    ratio = 960 / max(image.size)
    resized = image.resize(tuple(max(1, round(n * ratio)) for n in image.size), Image.Resampling.LANCZOS)
    candidates = []
    for top in sorted({0, max(0, resized.height - 640)}):
        for left in sorted({0, max(0, resized.width - 640)}):
            rgb = np.asarray(resized.crop((left, top, left + 640, top + 640)))
            outputs = model(rgb[:, :, ::-1])
            data = {out.name: value[0] for out, value in zip(model.session.get_outputs(), outputs)}
            for s in (8, 16, 32):
                scores = np.sqrt(data[f'cls_{s}'].clip(0, 1) * data[f'obj_{s}'].clip(0, 1)).ravel()
                for i in np.flatnonzero(scores >= DETECTION):
                    grid = np.array([i % (640 // s), i // (640 // s)])
                    rect = data[f'bbox_{s}'][i]
                    center = ((grid + rect[:2]) * s + (left, top)) / ratio
                    if np.any(center < 0) or np.any(center >= image.size):
                        continue
                    wh = np.exp(rect[2:]) * s / ratio
                    marks = data[f'kps_{s}'][i].reshape(5, 2)
                    points = ((marks + grid) * s + (left, top)) / ratio
                    box = tuple(center - wh / 2) + tuple(wh)
                    candidates.append((float(scores[i]), box, points))
    return select_faces(candidates, image.size, speaker=speaker)


def alignment(template, points):
    # PIL maps output coordinates to the input. Fit rotation, uniform scale and translation.
    matrix = []
    for x, y in template:
        matrix.extend(((x, -y, 1, 0), (y, x, 0, 1)))
    a, b, x, y = np.linalg.lstsq(matrix, np.ravel(points), rcond=None)[0]
    return np.array([[a, -b, x], [b, a, y], [0., 0., 1.]])


def warp(image, size, matrix):
    return image.transform(size, Image.Transform.AFFINE, matrix[:2].ravel(), Image.Resampling.BICUBIC)


def similarity(model, before, after, points):
    matrix = alignment(ARCFACE, points)

    def feature(frame):
        vector = model(np.asarray(warp(frame, (112, 112), matrix)))[0].ravel().astype(np.float64)
        return vector / max(1e-12, np.linalg.norm(vector))

    return float(feature(before) @ feature(after))


def as_image(rgb):
    return Image.fromarray(np.rint(rgb.clip(0, 255)).astype(np.uint8))


def cached_network(path, stats):
    # Video jobs keep one set of sessions until the last frame.
    if '_models' not in stats:
        return Network(path, stats)
    cache = stats['_models']
    if path not in cache:
        cache[path] = Network(path, stats)
    return cache[path]


def restore_faces(image, stats, detected=None):
    faces = detect(image, stats) if detected is None else select_faces(detected, image.size)
    stats['selected'] = len(faces)
    stats['accepted'] = 0
    stats['similarities'] = []
    if not faces:
        return image
    gpen, sface = cached_network(GPEN, stats), cached_network(SFACE, stats)
    mask = Image.new('L', (512, 512))
    ImageDraw.Draw(mask).ellipse((65, 44, 447, 472), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(19))
    for _, _, points in faces:
        matrix = alignment(FFHQ, points)
        crop = warp(image, (512, 512), matrix)
        tensor = np.asarray(crop, dtype=np.float32) / 127.5 - 1
        output = gpen(tensor)[0][0].transpose(1, 2, 0)
        # GPEN BFR has only an image input. Fidelity 1 uses its full prediction.
        restored = Image.blend(crop, as_image((output + 1) * 127.5), FIDELITY)
        inverse = np.linalg.inv(matrix)
        overlay = warp(restored, image.size, inverse)
        blended = Image.blend(image, overlay, VISIBILITY)
        trial = Image.composite(blended, image, warp(mask, image.size, inverse))
        score = similarity(sface, image, trial, points)
        stats['similarities'].append(round(score, 6))
        if score >= SIMILARITY:
            stats['accepted'] += 1
            image = trial
    return image


def tiled(image, model, scale, core=192, pad=32):
    """Fixed input shape for DirectML. Discard the contextual border of each tile."""
    w, h = image.size
    # Two adjacent ClearReality tiles share their border. Keep square inputs
    # elsewhere (Gater is context-sensitive), and a fixed shape per session.
    step_x = 2 * core if scale == 4 and core == 368 and w % (2 * core) == 0 and getattr(model, 'device', False) is True else core
    margins = [(pad, pad + (-n) % step) for n, step in ((h, core), (w, step_x))]
    source = np.pad(np.asarray(image), [*margins, (0, 0)], mode='reflect')
    dest = Image.new('RGB', (w * scale, h * scale))
    side = core + pad * 2
    border = pad * scale
    for y in range(0, h, core):
        for x in range(0, w, step_x):
            tile = source[y:y+side, x:x+step_x+pad*2].astype(np.float32) / 255
            out = model(tile)[0]
            if out.shape != (1, 3, side * scale, (step_x + pad * 2) * scale):
                raise ValueError('Неверный размер фрагмента после обработки')
            rgb = out[0, :, border:-border, border:-border].transpose(1, 2, 0)
            dest.paste(as_image(rgb * 255), (x * scale, y * scale))
    return dest


def tile_shape(size, scale):
    """Keep the 256 px input on thumbnails and narrow strips. Avoid unnecessary padded tiles."""
    w, h = size
    pad = 64 if scale == 1 else 32
    def work(core, border):
        return math.ceil(w / core) * math.ceil(h / core) * (core + 2 * border) ** 2
    # Six tiles cover 736 × 1104 exactly. A wider Gater margin reduces edge differences.
    if min(size) >= 368 and work(368, pad) < work(192, 32):
        return 368, pad
    return 192, 32


MATTE = ROOT / 'detailers/matting/modnet.onnx'


def portrait_alpha(image, stats):
    if not MATTE.is_file():
        raise FileNotFoundError('Для отделения портрета установите detailers/matting/modnet.onnx.')
    ratio = min(512 / min(image.size), 1280 / max(image.size))
    size = tuple(max(32, round(n * ratio / 32) * 32) for n in image.size)
    rgb = np.asarray(image.resize(size, Image.Resampling.BILINEAR), dtype=np.float32)
    pred = Network(MATTE, stats)(rgb / 127.5 - 1)[0].squeeze()
    if pred.ndim != 2 or np.mean(pred > .85) < .02 or np.mean(pred < .15) < .02:
        raise ValueError('Не удалось уверенно отделить человека от фона. Выберите другой портрет.')
    matte = as_image((pred - .02) * (255 / .96))
    return matte.resize(image.size, Image.Resampling.BILINEAR)


def edit_region(size, box, source=None, rendered=None):
    if not isinstance(box, list) or len(box) != 4 or not all(type(x) is int and 0 <= x <= 1000 for x in box):
        return None
    w, h = size
    x, y, r, b = [round(v * n / 1000) for v, n in zip(box, (w, h, w, h))]
    if min(r - x, b - y) < 8 or (r - x) * (b - y) > .85 * w * h:
        return None
    blur = max(2, round(min(w, h) * .012))
    area = Image.new('L', size)
    ImageDraw.Draw(area).rectangle((x-blur, y-blur, r+blur, b+blur), fill=255)
    if source is not None and rendered is not None:
        # Vision boxes are approximate. Recover an object's protruding edges only
        # where the render actually changed colour nearby. Work on a thumbnail.
        dx, dy = min(round(.12*w), round((r-x)*.3)), min(round(.12*h), round((b-y)*.25))
        window = (max(0, x-dx), max(0, y-dy), min(w, r+dx), min(h, b+dy))
        frame = (window[2]-window[0], window[3]-window[1])
        thumb = tuple(max(1, round(n * min(1, 256/max(frame)))) for n in frame)
        a, c = [np.asarray(pic.crop(window).resize(thumb, Image.Resampling.BOX), dtype=np.int16)
                for pic in (source, rendered)]
        change = np.max(np.abs(a-c), axis=2)
        # Do not grow a mask for a change across most of the scene.
        if np.mean(change > 36) < .55:
            edges = as_image((change-24)*6).filter(ImageFilter.MaxFilter(7))
            extra = edges.resize(frame, Image.Resampling.BILINEAR)
            area.paste(255, window, extra)
    return area.filter(ImageFilter.GaussianBlur(blur))


def keep_faces(original, rendered, stats, faces, *, anchored):
    """Only protect the anchor in its own pose. Never transplant faces between people."""
    if not faces:
        return rendered
    targets = [] if anchored else detect(rendered, stats, speaker=True)
    used = set()
    for _, (x, y, w, h), points in faces:
        fit = np.eye(3)
        if not anchored:
            matches = []
            for i, (_, (_, _, tw, th), landmarks) in enumerate(targets):
                if i in used or not .7 < tw / w < 1.4 or not .7 < th / h < 1.4:
                    continue
                dist = np.linalg.norm(landmarks-points, axis=1).mean()
                if dist > .34 * w:
                    continue
                transform = alignment(landmarks, points)
                residual = np.linalg.norm(landmarks @ transform[:2,:2].T + transform[:2,2] - points, axis=1)
                if residual.max() <= .09 * w:
                    matches.append((i, transform))
            if len(matches) != 1:
                continue
            i, fit = matches[0]
            used.add(i)
        mask = Image.new('L', original.size)
        ImageDraw.Draw(mask).ellipse((x-.15*w, y-.23*h, x+1.15*w, y+(.99 if anchored else 1.1)*h), fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(max(1., .055 * float(w))))
        if anchored:
            crop = original
        else:
            crop = warp(original, rendered.size, fit)
            mask = warp(mask, rendered.size, fit)
        trial = Image.composite(crop, rendered, mask)
        # Compare in the common frame, before any optional enlargement.
        marks = (points - fit[:2,2]) @ np.linalg.inv(fit[:2,:2]).T
        score = similarity(cached_network(SFACE, stats), crop, trial, marks)
        stats.setdefault('protectedSimilarity', []).append(round(score, 6))
        if score >= SIMILARITY:
            rendered = trial
            stats['protectedFaces'] = stats.get('protectedFaces', 0) + 1
    return rendered


def read_frame(data, upscale):
    with Image.open(io.BytesIO(base64.b64decode(data, validate=True)), formats=['PNG', 'JPEG', 'WEBP']) as frame:
        if getattr(frame, 'is_animated', False):
            raise ValueError('Выберите один неподвижный кадр.')
        if frame.width * frame.height > (16_777_216 if upscale else 48_000_000) or max(frame.size) > 16384:
            raise ValueError('Для увеличения 4× нужен кадр до 16 Мп, для восстановления 1× — до 48 Мп.')
        return ImageOps.exif_transpose(frame).convert('RGB')


def protect_frame(source, image, options, stats):
    if options.get('background') or options.get('direct'):
        if MATTE.is_file() or options.get('direct'):
            mask = portrait_alpha(source, stats)
            stats['matte'] = True
            return Image.composite(source, image, mask)
    region = edit_region(image.size, options.get('box'), source, image)
    if region is not None:
        image = Image.composite(image, source, region)
        stats['region'] = options['box']
    if not options.get('faceEdit'):
        faces = detect(source, stats, speaker=True)
        image = keep_faces(source, image, stats, faces, anchored=region is not None)
    return image


def finish(image, upscale, options=None):
    stats = {'providers': {}, 'ms': {}, 'upscale4x': upscale}
    start = perf_counter()
    source = None
    if options:
        stats['_models'] = {}
        source = read_frame(options['refs'][0].split(',', 1)[1], upscale)
        if options.get('direct'):
            # Both originals are available. A generative round trip would damage their detail.
            image = ImageOps.fit(image, source.size, Image.Resampling.LANCZOS)
        else:
            source = ImageOps.fit(source, image.size, Image.Resampling.LANCZOS)
    if not options or not options.get('direct'):
        image = restore_faces(image, stats)
    stats['ms']['faces'] = round(1000 * (perf_counter() - start))
    start = perf_counter()
    if not options or not options.get('direct'):
        restored = tiled(image, Network(GATER, stats), 1, *tile_shape(image.size, 1))
        image = restored if STRENGTH == 1 else Image.blend(image, restored, STRENGTH)
        del restored
        stats['ms']['gater'] = round(1000 * (perf_counter() - start))
    if source is not None:
        start = perf_counter()
        image = protect_frame(source, image, options, stats)
        stats['ms']['preserve'] = round(1000 * (perf_counter() - start))
        stats.pop('_models', None)
    del source
    if upscale:
        start = perf_counter()
        image = tiled(image, Network(CLEAR, stats), 4, *tile_shape(image.size, 4))
        stats['ms']['clearReality'] = round(1000 * (perf_counter() - start))
    stats['width'], stats['height'] = image.size
    return image, stats


def main():
    data = sys.stdin.buffer.read()
    payload = json.loads(data) if data.startswith(b'{') else {'frame': data}
    upscale = '--upscale4x' in sys.argv
    rgb = read_frame(payload['frame'], upscale)
    if all(lo == hi for lo, hi in rgb.getextrema()):
        raise ValueError('Однотонное изображение. Проверьте исходное фото или параметры генерации.')
    image, stats = finish(rgb, upscale, payload.get('protect'))
    image.info.clear()
    buf = io.BytesIO()
    image.save(buf, 'PNG', compress_level=2)
    return {'b64_json': base64.b64encode(buf.getvalue()).decode('ascii'), 'stats': stats}


if __name__ == '__main__':
    try:
        print(json.dumps(main(), separators=(',', ':')))
    except Exception as exc:
        print(json.dumps({'error': f'Не удалось обработать кадр MOSS. {str(exc)[:360]}'}))
        sys.exit(1)
