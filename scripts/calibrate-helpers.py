"""Rebuild the two local CPU models. Never uses a user profile or conversation."""
from pathlib import Path
from time import perf_counter
from statistics import median
import argparse
import gc
import hashlib
import json
import os

os.environ['OMP_NUM_THREADS'] = '1'
os.environ['RAYON_NUM_THREADS'] = '1'

import numpy as np
import onnx
import onnxruntime as ort
from onnx import helper as h, numpy_helper as nh
from tokenizers import Tokenizer

TRAIN = """Прочитай условия заказа и сроки доставки. Проверь ошибки в документе.
Как восстановить пароль и открыть доступ к личному кабинету?
Возврат товара, оплату и тарифы обсуждаем на русском и английском языках.
Исправь неточность в коде, внеси изменения, проверь результат и запусти тесты.
Найди заметки проекта, создай файл со списком задач и кратким описанием.
Выбери действие и определи тип запроса. Что делать дальше?
Напиши сценарий, обработай изображение, сделай фото, видео или музыку.
Привет! Расскажи о себе. Что у тебя есть из инструментов? Какая сегодня погода?
Проверь настройки приложения, обнови программу, настрой память и голос.
Объясни, что означают эти числа. Мне нужно проверить время и цену.
Как улучшить качество изображения без изменения лица и позы человека?
Покажи сведения о компьютере, процессоре и видеокарте. Сколько памяти свободно?
Review code, fix the bug and run the tests. Check the build output before publishing.
Summarize this document, find the order status and verify the dates.
Account and billing support. Change the password, report an incorrect charge or update the payment method.
Decide whether the question is about a personal account, software or order details.
Generate an image of a forest. Write a short song about the changes of the seasons.
Rework the prompt and translate it to Russian and English. Show me the result.
What are the next steps? Compare the results, create a plan and save notes in the project.
I need to reset my password and sign in again. Explain how to access my saved data.
The first answer is correct. Read the original and check for missing information.
Write a Python script and a unit test. Build a desktop app. Plan a trip to the mountains.
Time to upgrade your computer and reduce memory consumption. Run benchmarks on Windows.
1234567890 / : , . ! ? - + = @ ( ) [ ] { } < > # _ ' " * |""".splitlines()
TEST = [
    ('Не удаётся войти после смены телефона', 'Восстановление доступа к аккаунту'),
    ('В выписке вижу два списания за вчера', 'Повторная оплата картой'),
    ('Как починить падающий модуль?', 'Отладка исходного кода'),
    ('Убрать фон с портрета', 'Редактирование фотографий'),
    ('My verification code never arrives', 'Signing into a locked account'),
    ('Why is my invoice higher this month?', 'Unexpected charges on the bill'),
    ('The script throws an exception at startup', 'Debugging program errors'),
    ('Make the sunset brighter in the picture', 'Adjust colors in an image'),
    ('Как добраться до побережья?', 'Маршрут к морю'),
    ('Which train stops near the airport?', 'Public transport connections'),
    ('Сравнить две сметы', 'Сопоставление расходов'),
    ('Кошка на подоконнике', 'The cat by the window')]
OPTIONS = ['Account access and authentication', 'Payments and refunds', 'Software development', 'Editing photos']


def digest(p):
    with p.open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()


def make(src, dst, tok, is_e5):
    model = onnx.load(src)
    g = model.graph
    t = max(g.initializer, key=lambda t: len(t.raw_data))
    ns = [n for n in g.node if t.name in n.input]
    assert len(ns) == 1 and ns[0].op_type == 'Gather' and (ns[0].input[1] == 'input_ids')
    base = ns[0]
    at = next((i for i, v in enumerate(g.node) if v == base))
    weight = nh.to_array(t)
    rows, width = weight.shape
    assert (rows, width) == ((250037, 384) if is_e5 else (256000, 768))
    # Quantize vocabulary rows independently. Gather only rows used by this request.
    # Exact copies of common calibration tokens bypass rounding.
    keep = sorted({i for text in TRAIN + ['query: ', 'passage: '] for i in tok.encode(text).ids} | set(range(256)) | {i for i in tok.get_added_tokens_decoder() if i < rows})
    mask = np.zeros(rows, dtype=np.int32)
    mask[keep] = np.arange(1, len(keep) + 1, dtype=np.int32)
    exact = np.zeros((len(keep) + 1, width), np.float32)
    exact[1:] = weight[keep]
    scales = np.zeros((rows, 1), np.float32)
    mins = np.empty_like(scales)
    codes = np.empty((rows, width), np.uint8)
    for k in range(0, rows, 2048):
        sl = slice(k, k + 2048)
        x = weight[sl].astype(np.float32)
        a = x.min(axis=1, keepdims=True)
        step = np.maximum((x.max(axis=1, keepdims=True) - a) / 255, 1e-12)
        q = np.clip(np.rint((x - a) / step), 0, 255)
        # Least squares fit for the slope and intercept of each row.
        z = q - q.mean(axis=1, keepdims=True)
        s = np.sum(z * (x - x.mean(axis=1, keepdims=True)), axis=1, keepdims=True) / np.maximum(np.sum(z * z, axis=1, keepdims=True), 1e-08)
        scales[sl] = s
        mins[sl] = (x - q * s).mean(axis=1, keepdims=True)
        codes[sl] = q.astype('uint8')
    scales[keep] = 0
    mins[keep] = 0
    codes[keep] = 0
    out = base.output[0]
    dtype = t.data_type
    assert dtype in (1, 10)
    del weight
    g.initializer.remove(t)
    del t
    nodes = []

    def node(op, ins, o, **kwargs):
        nodes.append(h.make_node(op, ins, [o], name='RDNA2_' + str(len(nodes)), **kwargs))
    for idx, v in enumerate((codes, scales, mins, mask, exact)):
        key = 'fv_table' + str(idx)
        g.initializer.append(nh.from_array(v, key))
        node('Gather', [key, 'input_ids' if idx != 4 else 'fv3'], 'fv' + str(idx))
    node('Cast', ['fv0'], 'fvq', to=1)
    node('Mul', ['fvq', 'fv1'], 'fvscaled')
    node('Add', ['fvscaled', 'fv2'], 'fvapprox')
    node('Add', ['fvapprox', 'fv4'], out if dtype == 1 else 'fvfull')
    if dtype != 1:
        node('Cast', ['fvfull'], out, to=dtype)
    del g.node[at]
    for n in reversed(nodes):
        g.node.insert(at, n)
    meta = model.metadata_props.add()
    meta.key = 'feravolt.calibration'
    meta.value = 'RU/EN rowwise uint8 least squares with exact token exceptions, v1'
    onnx.save(model, dst)
    return len(keep)


def inputs(tok, is_e5):

    def enc(text):
        return tok.encode(text, add_special_tokens=False).ids
    if is_e5:
        for q, p in TEST:
            for s in ('query: ' + q, 'passage: ' + p):
                ids = np.array([tok.encode(s).ids], np.int64)
                yield dict(input_ids=ids, attention_mask=np.ones_like(ids), token_type_ids=np.zeros_like(ids))
    else:
        sep = tok.token_to_id('<eos>')
        mask = tok.token_to_id('<mask>')
        for q, p in TEST[:8]:
            ids = [tok.token_to_id('<bos>')] + enc('choice question: Choose the service category.') + [sep]
            markers = []
            for op in OPTIONS:
                markers.append(len(ids))
                ids += [mask] + enc(' ' + op)
            ids += [sep] + enc(q) + [sep]
            ids = np.array([ids], np.int64)
            yield dict(input_ids=ids, attention_mask=np.ones_like(ids), marker_pos=np.array([markers], np.int64), marker_mask=np.ones((1, 4), bool), qtype=np.zeros(1, np.int64))


def evaluate(file, xs, threads, is_e5):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    opts.log_severity_level = 3
    opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
    session = ort.InferenceSession(str(file), opts, providers=['CPUExecutionProvider'])
    session.run(None, xs[0])
    outputs = []
    times = []
    for rep in range(3):
        for x in xs:
            start = perf_counter()
            y = session.run(None, x)[0]
            times.append((perf_counter() - start) * 1000)
            assert np.isfinite(y).all()
            if rep == 0:
                outputs.append(y.mean(axis=1).ravel() if is_e5 else y.ravel())
    result = np.stack(outputs)
    return (np.round(median(times), 3).item(), result)


def run(kind, work, models):
    e5 = kind == 'e5'
    path = models / ('embeddings/multilingual-e5-small' if e5 else 'decision/laya-multilingual')
    original = path / ('model_int8.onnx' if e5 else 'model_fp16.onnx')
    src = work / 'e5-source.onnx' if e5 else original
    if e5:
        assert digest(src) == '4aa845c27760e06e9a686b9d8b5d440eae4b6612cd09e5b522b716d3941f77ff'
    if not e5:
        assert digest(src) == 'd5b9c4cff507b3370ab19c4dcd6302bd529bca8e9adaede6d48e95a2364e6d42', 'Expected original Laya FP16'
    tok = Tokenizer.from_file(str(path / 'tokenizer.json'))
    tok.no_padding()
    xs = list(inputs(tok, e5))
    dst = work / (kind + '-ru-en-q8.onnx')
    if dst.exists():
        raise FileExistsError(dst)
    print(kind, 'exact token rows', make(src, dst, tok, e5), flush=True)
    gc.collect()
    ref = None
    for name, file, threads in [('source', src, 4), ('installed', original, 4 if e5 else 8)] + [('r1', dst, n) for n in [2, 4, 6, 8]]:
        ms, y = evaluate(file, xs, threads, e5)
        if ref is None:
            ref = y
        if e5:
            norm = lambda z: z / np.linalg.norm(z, axis=1, keepdims=True)
            cos = (norm(y) * norm(ref)).sum(1)
            sim = norm(y)[::2] @ norm(y)[1::2].T
            metrics = dict(mean=float(cos.mean()), minimum=float(cos.min()), correct=int((sim.argmax(1) == np.arange(len(TEST))).sum()))
        else:
            top = y.argmax(axis=-1)
            metrics = dict(agreement=int((top == ref.argmax(axis=-1)).sum()), correct=int((top == np.array([0, 1, 2, 3] * 2)).sum()), max_logit_delta=float(abs(ref - y).max()))
        print(json.dumps(dict(kind=kind, name=name, threads=threads, ms=ms, size=file.stat().st_size, **metrics)), flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path, help='Empty output directory, with e5-source.onnx for E5')
    parser.add_argument('models', type=Path, help='Original AIO files, before installing R1')
    parser.add_argument('names', nargs='+', choices=('e5', 'laya'))
    args = parser.parse_args()
    for name in args.names:
        run(name, args.work, args.models)
