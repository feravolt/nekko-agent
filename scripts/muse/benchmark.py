"""Measure local Muse with the shipped Atomic launcher and synthetic Russian requests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ru_checks import grade
from order_probe import BOUNDARY, QUESTION, align, indexed_probe, ledger, probe

root = Path(__file__).resolve().parents[2]
runtime = Path(os.environ.get("ATOMIC_DIR", root / "target/release/atomic"))
terminal = runtime / "muse/terminal"
sys.path[:0] = [str(runtime), str(terminal), str(terminal / "tools"), str(runtime / "packages")]
from gguf_reader import GGUFFile
from launch import configure
from serve.frontend import ChatTemplate, use_family
from strata_tokenizer import Tokenizer

PROMPTS = (
    'Объясни простыми словами на русском языке, почему у Луны меняются фазы, а затмение бывает не каждый месяц. Приведи два наглядных примера.',
    'На русском языке предложи план проверки медленной загрузки игры на компьютере. Укажи порядок действий и объясни, что означают результаты измерений.',
    'Напиши на русском небольшую историю о том, как кот на один день стал смотрителем маяка. У истории должны быть завязка, неожиданное событие и развязка.',
    'Объясни на русском, почему один и тот же файл на быстром SSD иногда открывается медленно. Как отличить задержку диска от задержки приложения?',
    'По-русски предложи три способа договориться с соседом о ремонте по вечерам. Приведи примеры фраз и укажи, что делать, если первая попытка не сработала.',
    'Сравни на русском языке два подхода к резервному копированию семейного архива. Объясни, как после копирования убедиться, что фотографии можно вернуть.',
)

# Independent of the calibration and teacher-forcing samples.
QUESTIONS = (
    ("Python. a=[1,2]; b=a; a=a+[3]; b.extend([4,5]); print(len(a)*10+len(b)). Что напечатается?", 34),
    ("Python. Сколько элементов в range(31,-12,-4)?", 11),
    ("Что вернёт Python sum(i for i in range(25) if i%3==1 and i%4!=0)?", 72),
    ("В SQL таблица из столбцов a и b. Строки (2,3),(2,NULL),(NULL,9),(2,3),(4,7). Чему равно SUM(DISTINCT a)+COUNT(b)?", 10),
    ("Текст без BOM в UTF-8 состоит ровно из содержимого скобок [Кот №7!]. Сколько в нём байт?", 12),
    ("Из 82 снимков 23 в альбоме А, 35 в Б и 15 в обоих. Сколько вне этих альбомов?", 39),
    ("Сколько различных перестановок букв в слове КАЧЕЛИ, если две гласные не могут стоять рядом?", 144),
    ("Сколько ненулевых квадратов целых чисел строго меньше 800 и делится на 6?", 4),
    ("Сколько нулей в конце десятичной записи факториала 105?", 25),
    ("В мешке 3 красных, 4 синих и 5 белых кубиков. Сколько минимум взять вслепую, чтобы точно получить три одного цвета?", 7),
    ("Восемь человек разбиваются на четыре пары, порядок пар не важен. Сколько вариантов?", 105),
    ("Прямоугольник имеет периметр 62 и диагональ 25. Чему равна площадь?", 168),
    ("Есть часы с 12-часовым циферблатом. Каков меньший угол между стрелками в 7:24 в градусах?", 78),
    ("Страницы пронумерованы от 1 до 132. Сколько раз встречается цифра 1 в этих номерах?", 67),
    ("Время в пути туда 48 мин, обратно 32 мин. Туда скорость 40 км/ч. Какова средняя скорость за обе поездки в км/ч, если путь тот же?", 48),
    ("Вчера было на два дня позже четверга. Сколько суток от сегодня до следующего вторника?", 2),
    ("Архив 2 ГиБ разбивают на пакеты по 120 МиБ. Сколько МиБ в последнем неполном пакете?", 8),
    ("Бригада делает 6 деталей за 15 минут. Вторая делает 4 за 12 минут. Сколько деталей они сделают вместе за час?", 44),
    ("Из 300 заявок отклонили 12%, ещё 25% от оставшихся отложили. Сколько приняли?", 198),
    ("В двоичном дереве каждый узел имеет ноль или двух прямых потомков. Всего 121 узел. Сколько листьев?", 61),
    ("Аппарат с зарядом 86% тратит 7 процентных пунктов за рейс и после него получает 2. Перед стартом нужно минимум 12%. Сколько полных рейсов он может сделать?", 15),
    ("У Маши вдвое больше значков, чем у Иры. Если Маша даст Ире 9, у них станет поровну. Сколько сейчас у Маши?", 36),
    ("На складе 17 ящиков по 24 кружки. Разбилось 5 кружек. Сколько полных наборов по 6 можно собрать?", 67),
    ("Книга стоит на 25% больше тетради. Вместе стоят 450 рублей. Сколько стоит книга?", 250),
)


def emit(**record):
    print(json.dumps(record, ensure_ascii=False), flush=True)


def run(worker, encode, tok, label, query, limit, temperature=0):
    ids = encode(query)
    start = perf_counter()
    print("GEN", limit, f"temperature={temperature} top_k={64 if temperature else 1} top_p=0.95 seed=42",
          ",".join(map(str, ids)), file=worker.stdin, flush=True)
    times, tokens = [], []
    for line in worker.stdout:
        fields = line.split()
        if fields[0] == "T":
            times.append(perf_counter() - start)
            tokens.append(int(fields[1]))
        elif fields[0] == "DONE":
            break
        elif fields[0] == "ERR":
            raise RuntimeError(line)
    else:
        raise RuntimeError("Atomic worker disconnected")
    if len(tokens) < 2 or times[-1] <= times[0]:
        raise RuntimeError("No measurable token stream")
    visible = next((i + 1 for i, token in enumerate(tokens)
                    if token == 200023 and "to=user" in tok.decode(tokens[max(0, i-9):i])), len(tokens))
    answer = tok.decode(tokens[visible:]).split("<|eot|>")[0].split("<|eom|>")[0].strip()
    if label.startswith("fill") and (len(ids) != 2048 or int(fields[8])):
        raise RuntimeError("Expected 2048 uncached tokens")
    # Include hidden and stop tokens. Equal visible text alone can hide drift.
    digest = hashlib.sha256(",".join(map(str, tokens)).encode("ascii")).hexdigest()
    emit(task=label, prompt=len(ids), reused=int(fields[8]), pp_ms=float(fields[3]), ids=digest,
         stream_n=len(times)-1, stream_s=times[-1]-times[0], first=times[visible] if answer else None,
         answer=answer, finish=fields[5])
    return answer, len(times)-1, times[-1]-times[0]


def bench(model, suite, work, projector=None, prefill_chunk=None, worker_path=None, cpu_ffn=None):
    use_family("muse")
    plan = configure(model, "muse", 131072, "none", "q8_0", True, work)
    if plan["arch"] != "muse-glimmer":
        raise ValueError("Use a supported Muse GGUF")
    if projector is not None:
        if not projector.is_file() or projector.suffix.lower() != '.gguf':
            raise ValueError('Expected a local GGUF projector')
        if '--mmproj' in plan['args']:
            plan['args'][plan['args'].index('--mmproj') + 1] = str(projector.resolve())
        else:
            plan['args'].extend(['--mmproj', str(projector.resolve()), '--vision-mode', 'cpu', '--mmproj-ram', '1'])
    path = work / "chat_template.jinja"
    path.write_text(GGUFFile(model).metadata["tokenizer.chat_template"], encoding="utf8", newline="\n")
    chat = ChatTemplate(path)
    tok = Tokenizer.from_gguf(model)

    def encode(q):
        return tok.encode(chat.render([dict(role="user", content=q)], reasoning_effort="low"), True)

    if prefill_chunk is not None:
        args = plan["args"]
        args[args.index("--prefill-chunk") + 1] = str(prefill_chunk)
    if cpu_ffn is not None:
        args = plan["args"]
        args[args.index("--cpu-ffn") + 1] = str(cpu_ffn)
    exe = Path(plan["exe"]) if worker_path is None else worker_path.resolve(strict=True)
    cmd = [str(exe), *plan["args"]]
    emit(model=model.name, engine=exe.name, engine_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), context=131072,
         chunk=int(cmd[cmd.index("--prefill-chunk") + 1]), suite=suite)
    started = perf_counter()
    flags = subprocess.CREATE_NO_WINDOW
    if plan["env"].get("NEKKO_MUSE_PRIORITY") == "above-normal":
        flags |= subprocess.ABOVE_NORMAL_PRIORITY_CLASS
    with subprocess.Popen(cmd, cwd=plan["cwd"], env={**os.environ, **plan["env"]}, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf8",
                          creationflags=flags) as worker:
        timeout = threading.Timer(2700, worker.kill)
        timeout.start()
        try:
            for line in worker.stdout:
                if line.startswith("READY"):
                    emit(load_s=perf_counter()-started, mode=cmd[cmd.index("--load-mode")+1],
                         cpu_ffn=cmd[cmd.index("--cpu-ffn")+1])
                    break
                if line.startswith("ERR"):
                    raise RuntimeError(line)
            else:
                raise RuntimeError("Atomic worker did not start")

            def gen(*args):
                return run(worker, encode, tok, *args)

            if suite == "profile":
                # Use the same synthetic inputs across workers. Reject a cached prefill sample.
                raw = tok.encode(" ".join(PROMPTS) * 13, False)
                fixed = lambda ids: ids
                run(worker, fixed, tok, "warm", raw[:100], 4, 1)
                for j in range(3):
                    run(worker, fixed, tok, f"fill{j}", [raw[5+j], *raw[:2047]], 2, 1)
                for i, q in enumerate(PROMPTS[:3]):
                    gen(f"ru{i}", q, 65, 1)
                return
            if suite == "orders-index":
                indexed_probe(gen, emit)
                return
            if suite in ("orders", "orders-control"):
                probe(gen, emit, encode, change=suite == "orders-control")
                return
            gen("warm", "Ответь коротко по-русски. Какого цвета ясное небо?", 48)
            if suite == "score":
                grade(gen, emit, QUESTIONS)
            elif suite == "checks":
                hits = 0
                for i, (q, expected) in enumerate(QUESTIONS):
                    text, _, _ = gen(f"case{i}", q + " Ответь только целым числом.", 768)
                    hits += text == str(expected)
                emit(exact=hits, total=len(QUESTIONS))
            elif suite in ("tiles", "widths"):
                # Change the very first token so every run pays for the entire prompt.
                # Use only IDs from real Russian text. This is a prefill timing test.
                from statistics import median
                raw = tok.encode(" ".join(PROMPTS) * 5, False)
                first = list(dict.fromkeys(raw))
                lengths = (92, 144, 220, 512) if suite == "tiles" else (7, 22, 43, 73, 107, 128, 135, 171, 201, 235)
                samples = {n: [] for n in lengths}
                for i in range(8):
                    for j, n in enumerate(lengths):
                        ids = [first[i*len(lengths)+j], *raw[:n-1]]
                        assert len(ids) == n
                        print("GEN", 2, "temperature=0 top_k=1 seed=42",
                              ",".join(map(str, ids)), file=worker.stdin, flush=True)
                        output = []
                        for line in worker.stdout:
                            fields = line.split()
                            if fields[0] == "T":
                                output.append(int(fields[1]))
                            if fields[0] == "DONE":
                                break
                            if fields[0] == "ERR":
                                raise RuntimeError(line)
                        else:
                            raise RuntimeError("Worker stopped in prefill test")
                        if not output or int(fields[8]) != 0:
                            raise RuntimeError("Expected an uncached prompt and at least one token")
                        if i:
                            samples[n].append(float(fields[3]))
                        emit(size=n, repeat=i, tokens=output, ms=float(fields[3]))
                emit(prefill_ms={n: median(v) for n, v in samples.items()})
            elif suite == "decode":
                total = seconds = 0
                for i, q in enumerate(PROMPTS):
                    text, n, sec = gen(f"ru{i}", q, 448, 1)
                    if not text:
                        raise RuntimeError("No answer in the token budget")
                    total += n
                    seconds += sec
                emit(stream_tps=total / seconds)
            elif suite == "tail":
                sizes = (2, 9, 17, 24, 31, 39, 48, 52, 65, 86, 103, 124, 149, 169, 180, 189, 204, 244, 286)
                for rep in range(2):
                    for i, n in enumerate(sizes):
                        lead = "Перечень" if i % 2 else "Архив"
                        gen(f"width-{rep}-{i}", lead + ":" + " день" * n + " только ответ: 1+2?", 4)
            elif suite in ("full", "edge"):
                lines, question = ledger(), QUESTION
                lo, hi = 0, len(lines)
                while hi - lo > 1:
                    mid = (lo + hi) // 2
                    if len(encode("\n".join(lines[:mid]) + question.format(38))) > 130048:
                        hi = mid
                    else:
                        lo = mid
                emit(orders=lo)
                for order in (38, 3133, 6027, 114, 2428, 4843):
                    assert order <= lo
                    gen(f"order{order}", "\n".join(lines[:lo]) + question.format(order), 192, 1)
                    emit(order=order, expected=137*order+82)
                if suite == "edge":
                    # Keep the full suite as a warm-up, then extend its cached ledger.
                    budget = 192
                    goal = 131072 - budget
                    document, lo = align(lines, encode, budget)
                    rates = []
                    for order in BOUNDARY:
                        query = document + question.format(order)
                        if order > lo or len(encode(query)) != goal:
                            raise RuntimeError(f"Invalid edge request for order {order}")
                        _, n, seconds = gen(f"edge{order}", query, budget, 1)
                        if n + 1 != budget:
                            raise RuntimeError(f"Stopped before the context limit for order {order}")
                        rates.append((n, seconds))
                        emit(edge=order, expected=137*order+82, orders=lo)
                    emit(end_position=goal+budget, count=len(rates),
                         min_tps=min(n/t for n, t in rates),
                         stream_tps=sum(n for n, t in rates) / sum(t for n, t in rates))
        finally:
            timeout.cancel()
            worker.terminate()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("suite", choices=["profile", "score", "checks", "decode", "tiles", "widths", "tail", "full", "edge", "orders", "orders-control", "orders-index"])
    parser.add_argument('--mmproj', type=Path)
    parser.add_argument('--worker', type=Path, help='Test this local Glimmer build with the same launcher profile')
    parser.add_argument('--prefill-chunk', type=int, choices=(256, 512, 768, 1024))
    parser.add_argument('--cpu-ffn', type=int, choices=(0, 1), help='Force zero or one CPU group per layer for A/B tests')
    options = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        bench(options.model.resolve(), options.suite, Path(tmp), options.mmproj, options.prefill_chunk, options.worker, options.cpu_ffn)
