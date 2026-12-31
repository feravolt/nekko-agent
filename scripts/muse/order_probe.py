"""Contrastive retrieval probe. Never supply the expected amount to the sampler."""
import re


QUESTION = ("\nКакая сумма в заказе {}? Назови число, затем объясни по-русски, почему для бухгалтерии "
            "важно хранить подтверждения оплаты. Дай три конкретных примера.")
BOUNDARY = (3133, 6027, 2428, 4843, 3333, 1256)


def ledger():
    return [f"Заказ {j} выдан, адрес доставки проверен. Итог {137*j+82} руб." for j in range(1, 8001)]


def align(lines, encode, budget=192):
    goal = 131072 - budget
    lo, hi = 0, len(lines)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if len(encode("\n".join(lines[:mid]) + QUESTION.format(BOUNDARY[0]))) > goal - 8:
            hi = mid
        else:
            lo = mid
    document = "\n".join(lines[:lo])
    for digits in range(1, 101):
        archive = "\nАрхив № " + "1" * digits + "."
        if len(encode(document + archive + QUESTION.format(BOUNDARY[0]))) == goal:
            return document + archive, lo
    raise RuntimeError("Cannot align this tokenizer to the context limit")


def first_amount(text):
    # Score only the first field. A number mentioned later in the explanation
    # must never turn a wrong or truncated first answer into a hit.
    match = re.match(r"^[\s*_]*([0-9]+(?:[ \u00a0\u202f][0-9]{3})*)(?![0-9]|[.,][0-9])", text)
    return int("".join(match[1].split())) if match else None


def probe(gen, emit, encode, change):
    lines = ledger()
    target, other = 3133, 3333
    rival = 864209 if change else 137 * other + 82
    if change:
        lines[other-1] = lines[other-1].replace(str(137 * other + 82), str(rival))
    document, size = align(lines, encode)
    if max(BOUNDARY) > size:
        raise RuntimeError("Missing order in aligned ledger")
    # Read the oracle back from the document. Include the owner of a
    # wrong amount, so a plausible number from another row is detectable.
    amounts = {int(key): int(amount) for key, amount in re.findall(
        r"^Заказ ([0-9]+) [^\n]*Итог ([0-9]+) руб\.$", document, re.MULTILINE)}
    owners = {value: key for key, value in amounts.items()}
    if len(owners) != size or amounts.get(other) != rival:
        raise ValueError("Expected unique IDs and amounts in the synthetic ledger")
    emit(orders=size, distractor=other, distractor_amount=rival)
    counts = []
    rates = []
    for key in (*BOUNDARY, target):
        query = document + QUESTION.format(key)
        if len(encode(query)) != 130880:
            raise RuntimeError("Unexpected input length")
        label = "cold" if not counts else "hot" + str(key)
        text, n, seconds = gen(label, query, 192, 1)
        value = first_amount(text)
        expected = amounts[key]
        emit(order=key, expected=expected, observed=value, correct=value == expected,
             source_order=owners.get(value), followed_distractor=(key == target and value == rival))
        counts.append(value == expected)
        rates.append((n, seconds))
    emit(correct=sum(counts), queries=len(counts), complete=all(n == 191 for n, _ in rates),
         min_tps=min(n / s for n, s in rates),
         stream_tps=sum(n for n, _ in rates) / sum(s for _, s in rates))
    for key in (target, other, 3313, 3131, 3113, 3233, 1333, 1313):
        query = document + f"\nНайди строку с номером заказа {key}. Скопируй её дословно целиком. Без объяснений."
        for temperature in (0, 1):
            text, _, _ = gen(f"copy{key}-t{temperature}", query, 128, temperature)
            emit(copy_order=key, temperature=temperature, exact=text == lines[key-1])
    # Move the last question back by about 1K tokens. This measures actual
    # reuse, independently of the decode timings and the copy task.
    earlier = "\n".join(lines[:size-55]) + QUESTION.format(target)
    text, _, _ = gen("rewind", earlier, 192, 1)
    emit(removed_orders=55, observed=first_amount(text), expected=amounts[target])


def lookup(document, number):
    """Return one original line for an exact decimal ID, or fail closed."""
    if not re.fullmatch("[0-9]+", number):
        raise ValueError("Номер должен состоять из цифр")
    prefix = re.compile(rf"^[ \t]*Заказ[ \t]+(?:№[ \t]*)?{number}(?=[ \t]|$)", re.I)
    rows = [line for line in document.splitlines() if prefix.match(line)]
    if len(rows) != 1:
        raise ValueError(f"Заказ {number}. Найдено строк — {len(rows)}. Нужна ровно одна.")
    return rows[0]


def indexed_probe(gen, emit):
    """A short, assisted task. Never pool these timings with 128K decode."""
    from time import perf_counter
    lines = ledger()[:6931]
    for control in (False, True):
        if control:
            lines[3332] = lines[3332].replace("456703", "864209")
        document = "\n".join(lines)
        hits = 0
        keys = (3133, 3333, 3313, 3131, 3113, 3233, 1333, 1313)
        for key in keys:
            start = perf_counter()
            row = lookup(document, str(key))
            elapsed = perf_counter() - start
            if row != lines[key-1]:
                raise ValueError("Wrong source row")
            expected = int(row.split("Итог ")[1].split()[0])
            answer, _, _ = gen(f"lookup{int(control)}-{key}", row + QUESTION.format(key), 192, 1)
            observed = first_amount(answer)
            hits += observed == expected
            emit(lookup=key, lookup_ms=1000 * elapsed, expected=expected, observed=observed)
        emit(control=control, correct=hits, queries=len(keys))


if __name__ == "__main__":
    from argparse import ArgumentParser
    from pathlib import Path
    parser = ArgumentParser(description="Поиск одной строки по полному номеру заказа в тексте UTF-8")
    parser.add_argument("file", type=Path)
    parser.add_argument("number")
    args = parser.parse_args()
    try:
        print(lookup(args.file.read_text(encoding="utf-8-sig"), args.number))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
