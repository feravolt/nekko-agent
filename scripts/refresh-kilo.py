"""Refresh the same verified free Kilo roster for the desktop and daemon."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from html import unescape
from decimal import Decimal, InvalidOperation

BASE = 'https://ai-gateway.kilo.ai/api/v1'
LEADERBOARD = 'https://artificialanalysis.ai/leaderboards/models'
DEST = Path(__file__).resolve().parents[1] / 'apps/desktop/src/atomic/kilo-models.json'
PROFILES = json.loads(DEST.with_name('kilo-sampling.json').read_text(encoding='utf-8'))
ALIASES = {
    'reflection/beam-contributor': 'reflection-beam',
    'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free': 'nemotron-3-nano-omni-30b-a3b',
    'nvidia/nemotron-3-ultra-550b-a55b:free': 'nemotron-3-ultra-550b-a55b',
}
COUNT = 5


def request(url, payload=None):
    cmd = ['curl.exe' if sys.platform == 'win32' else 'curl', '-q', '-sS', '--max-time', '45',
           '--connect-timeout', '12', '-w', r'\n%{http_code}', '--proto', '=https']
    if payload:
        cmd.extend(['-H', 'Content-Type: application/json', '--data-binary', '@-'])
    else:
        cmd.extend(['--retry', '2', '--location', '--proto-redir', '=https'])
    completed = subprocess.run(cmd+[url], input=json.dumps(payload).encode() if payload else None,
                               stdout=subprocess.PIPE, check=True)
    body, code = completed.stdout.decode('utf-8').rsplit('\n', 1)
    if not payload and code != '200':
        raise RuntimeError(f'Cannot refresh {url} ({code})')
    return int(code), body


def key(name):
    return re.sub('[^a-z0-9]', '', name.lower())


def scores(page):
    # Read raw, unrounded scores. The site also renders rows with missing scores as "--".
    text = unescape(page).replace(r'\"', '"')
    decoder = json.JSONDecoder()
    seen = set()
    for start in re.finditer(r'\{"id":"[^"]+","release":\{"slug":', text):
        try:
            model, _ = decoder.raw_decode(text, start.start())
        except ValueError:
            continue
        release = model['release']
        if model.get('deprecated') or model['id'] in seen:
            continue
        seen.add(model['id'])
        index = model.get('intelligenceIndex')
        hle = (model.get('scores') or {}).get('humanitys-last-exam')
        if type(index) not in (int, float) or not math.isfinite(index):
            index = None
        if type(hle) not in (int, float) or not 0 <= hle <= 1:
            hle = None
        if index is None and hle is None:
            continue
        yield dict(slug=release['slug'], name=release['name'], score=index, hle=hle,
                   reasoning=model.get('isReasoning'), short=model.get('shortName', ''))


def free(row):
    pricing = row.get('pricing') or {}
    try:
        zero = all(Decimal(str(pricing.get(k))) == 0 for k in {'prompt', 'completion', *pricing})
    except InvalidOperation:
        return False
    return (zero and row.get('architecture', {}).get('output_modalities') == ['text']
            and re.fullmatch(r'[a-zA-Z0-9._-]+/[a-zA-Z0-9._:-]+', row.get('id', ''))
            and row['id'] not in ('openrouter/free', 'kilo-auto/free')
            and isinstance(row.get('context_length'), int) and row['context_length'] > 0)


def candidates(catalog, ranked):
    matched = []
    for row in catalog:
        if not free(row):
            continue
        identifier = row['id']
        name = re.sub(r'\s*\(free\)$', '', row.get('name', ''), flags=re.I).split(': ')[-1]
        alias = ALIASES.get(identifier)
        slug = key(identifier.split('/')[1].split(':')[0].removesuffix('-free'))
        found = [m for m in ranked if (m['slug'] == alias if alias else
                 key(m['slug']) == slug or key(m['name']) == key(name))]
        if len(found) > 1:
            found = [m for m in found if m['reasoning'] == ('reasoning' in identifier or 'ultra' in identifier)]
        if len(found) != 1:
            continue
        m = found[0]
        matched.append(dict(id=identifier, name=m['name'], slug=m['slug'], contextLength=row['context_length'],
                            score=m['score'], hle=m['hle']))
    # Never compare the Intelligence Index to a percentage on a different scale.
    return sorted(matched, key=lambda m: (m['score'] is None, -(m['score'] if m['score'] is not None else m['hle']), m['id']))


class DailyQuota(Exception):
    pass


def probe(model):
    try:
        sampling = {k: v for k, v in PROFILES.get(model['id'], {}).items() if k != 'visionTemperature'}
        status, body = request(BASE + '/chat/completions', dict(model=model['id'], stream=True, max_tokens=512,
                               messages=[dict(role='user', content='Reply only OK')], **sampling))
    except (subprocess.CalledProcessError, ValueError):
        print(f"Skipping {model['id']} (unreachable)", flush=True)
        return False
    if status == 422 and 'key limit exceeded (daily limit)' in body.lower():
        raise DailyQuota
    if status == 200:
        for line in body.splitlines():
            if not line.startswith('data:') or line.endswith('[DONE]'):
                continue
            try:
                if json.loads(line[5:])['choices'][0]['delta'].get('content', '').strip():
                    return True
            except (KeyError, IndexError, ValueError, TypeError, AttributeError):
                pass
    print(f"Skipping {model['id']} (HTTP {status}, no text)", flush=True)
    return False


def select(ordered, responds, previous=()):
    # Prefer a live, scored replacement. Keep a previously verified model only
    # for a confirmed daily cap, never for an unknown failure or a removed model.
    prior = {(m['id'], m['slug']) for m in previous}
    result, seen, capped = [], set(), []
    for item in ordered:
        if item['slug'] in seen:
            continue
        try:
            active = responds(item)
        except DailyQuota:
            print(f"Daily provider quota exhausted for {item['id']}", flush=True)
            if (item['id'], item['slug']) in prior:
                capped.append(item)
            continue
        if not active:
            continue
        seen.add(item['slug'])
        result.append(item)
        if len(result) == COUNT:
            return result
    if len(result) == COUNT - 1:
        for item in capped:
            if item['slug'] not in seen:
                print(f"Retaining {item['id']} from the verified roster until reset. No live reply.", flush=True)
                return sorted([*result, item], key=ordered.index)
    raise RuntimeError(f'Only {len(result)} verified free peers. Snapshot unchanged. Retry after checking Kilo and AA.')


def main():
    catalog = json.loads(request(BASE + '/models')[1])['data']
    ranked = list(scores(request(LEADERBOARD)[1]))
    if sum(m['score'] is not None for m in ranked) < 5:
        raise RuntimeError('Incomplete Intelligence Index. Snapshot unchanged.')
    ordered = candidates(catalog, ranked)
    previous = json.loads(DEST.read_text(encoding='utf8')) if DEST.exists() else []
    selected = select(ordered, probe, previous)
    payload = json.dumps(selected, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if not DEST.exists() or DEST.read_text(encoding='utf8') != payload:
        stage = DEST.with_suffix('.tmp')
        stage.write_text(payload, encoding='utf8', newline='\n')
        stage.replace(DEST)
    for row in selected:
        print(row['id'], 'AA', row['score'], 'HLE', row['hle'])


if __name__ == '__main__':
    main()
