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
    margins = [(pad, pad + (-n) % core) for n in (h, w)]
    source = np.pad(np.asarray(image), [*margins, (0, 0)], mode='reflect')
    dest = Image.new('RGB', (w * scale, h * scale))
    side = core + pad * 2
    border = pad * scale
    for y in range(0, h, core):
        for x in range(0, w, core):
            tile = source[y:y+side, x:x+side].astype(np.float32) / 255
            out = model(tile)[0]
            if out.shape != (1, 3, side * scale, side * scale):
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


def finish(image, upscale):
    stats = {'providers': {}, 'ms': {}, 'upscale4x': upscale}
    start = perf_counter()
    image = restore_faces(image, stats)
    stats['ms']['faces'] = round(1000 * (perf_counter() - start))
    start = perf_counter()
    restored = tiled(image, Network(GATER, stats), 1, *tile_shape(image.size, 1))
    image = restored if STRENGTH == 1 else Image.blend(image, restored, STRENGTH)
    del restored
    stats['ms']['gater'] = round(1000 * (perf_counter() - start))
    if upscale:
        start = perf_counter()
        image = tiled(image, Network(CLEAR, stats), 4, *tile_shape(image.size, 4))
        stats['ms']['clearReality'] = round(1000 * (perf_counter() - start))
    stats['width'], stats['height'] = image.size
    return image, stats


def main():
    png = base64.b64decode(sys.stdin.buffer.read(), validate=True)
    upscale = '--upscale4x' in sys.argv
    with Image.open(io.BytesIO(png), formats=['PNG', 'JPEG', 'WEBP']) as frame:
        if getattr(frame, 'is_animated', False):
            raise ValueError('Выберите один неподвижный кадр.')
        if frame.width * frame.height > (16_777_216 if upscale else 48_000_000) or max(frame.size) > 16384:
            raise ValueError('Для увеличения 4× нужен кадр до 16 Мп, для восстановления 1× — до 48 Мп.')
        rgb = ImageOps.exif_transpose(frame).convert('RGB')
        if all(lo == hi for lo, hi in rgb.getextrema()):
            raise ValueError('Однотонное изображение. Проверьте исходное фото или параметры генерации.')
        image, stats = finish(rgb, upscale)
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
