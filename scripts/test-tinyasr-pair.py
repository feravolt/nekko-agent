"""Compare two packaged TinyASR workers on local signed 16-bit mono PCM files at 16 kHz."""
import argparse
import json
from pathlib import Path
import statistics
import struct
import subprocess
import time
from contextlib import ExitStack


def request(worker, pcm):
    start = time.perf_counter_ns()
    worker.stdin.write(struct.pack('<I', len(pcm)) + pcm)
    worker.stdin.flush()
    answer = json.loads(worker.stdout.readline())['text']
    return answer, (time.perf_counter_ns() - start) / 1e6


def compare(home, binaries, clips, runs):
    with ExitStack() as stack:
        workers = []
        for binary in binaries:
            w = stack.enter_context(subprocess.Popen(
                [str(binary.resolve(strict=True))], cwd=home,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            ))
            stack.callback(w.kill)
            assert json.loads(w.stdout.readline())['ready']
            workers.append(w)
        for clip in clips:
            pcm = clip.read_bytes()
            if not 1280 <= len(pcm) <= 3998000 or len(pcm) % 2:
                raise ValueError("Expected signed 16-bit PCM")
            # Compare silence and the exact 40 ms boundary and either side of it.
            # Even for an already aligned clip this tests an unaligned tail.
            padded = pcm + bytes((-len(pcm)) % 1280)
            for data in [bytes(2048), padded[:-2], padded, padded + bytes(2), pcm]:
                answers = [request(w, data)[0] for w in workers]
                assert answers[0] == answers[1], "Transcripts differ"
            assert answers[0].strip(), "Use a clip with speech"
            times = [[], []]
            for repeat in range(runs):
                for i in ((0, 1) if repeat % 2 == 0 else (1, 0)):
                    result, ms = request(workers[i], pcm)
                    assert result == answers[0], "Unexpected change between runs"
                    times[i].append(ms)
            print(f"{len(pcm) // 2} samples, {runs} pairs, identical text, medians (ms)",
                  [round(statistics.median(values), 3) for values in times], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path)
    parser.add_argument("workers", nargs=2, type=Path)
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument("--runs", type=int, default=9)
    args = parser.parse_args()
    compare(args.home, args.workers, args.clips, args.runs)

