"""Run one local Atomic Engine behind Nekko's per-model HTTP supervisor."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TERMINAL = ROOT / "terminal"
SWIFT = "swift-qwen4-35b-a3b-uncensored-heretic-gsq-rco-iq3_s-00001-of-00002.gguf"


MUSE = {
    "muse-glimmer-1.5-30b-uncensored-iq2_s-ru-rdna2.gguf",
    "muse-glimmer-1.5-30b-uncensored-iq2_s-ru-rdna2-r3.gguf",
    "muse-glimmer-1.5-30b-uncensored-gsq-rco-iq2_s.gguf",
    "muse-glimmer-1.5-30b-gsq-rco-iq2_xs-r1.gguf",
    "muse-glimmer-1.5-30b-gsq-rco-iq2_xs-r1-rdna2.gguf",
}


def dedicated_mib():
    """Peak adapter usage across Windows GPUs, without creating a GPU context."""
    if os.name != "nt":
        return None
    import ctypes as ct

    class Value(ct.Structure):
        _fields_ = [("status", ct.c_uint32), ("bytes", ct.c_int64)]

    class Row(ct.Structure):
        _fields_ = [("name", ct.c_wchar_p), ("value", Value)]

    query = ct.c_void_p()
    counter = ct.c_void_p()
    size, count = ct.c_uint32(), ct.c_uint32()
    try:
        pdh = ct.WinDLL("pdh.dll", winmode=0x800)  # system32 only
        if pdh.PdhOpenQueryW(None, 0, ct.byref(query)):
            return None
        try:
            path = r"\GPU Adapter Memory(*)\Dedicated Usage"
            if pdh.PdhAddEnglishCounterW(query, path, 0, ct.byref(counter)):
                return None
            if pdh.PdhCollectQueryData(query):
                return None
            args = counter, 0x400, ct.byref(size), ct.byref(count)  # PDH_FMT_LARGE
            pdh.PdhGetFormattedCounterArrayW(*args, None)
            if not 0 < size.value <= 1024 * 1024:
                return None
            buf = ct.create_string_buffer(size.value)
            if pdh.PdhGetFormattedCounterArrayW(*args, buf) or count.value * ct.sizeof(Row) > len(buf):
                return None
            rows = (Row * count.value).from_buffer(buf)
            valid = [r.value.bytes for r in rows if r.value.status in (0, 1) and r.value.bytes >= 0]
            return max(valid) // (1024 * 1024) if valid else None
        finally:
            pdh.PdhCloseQuery(query)
    except (OSError, AttributeError):
        return None


def available_ram():
    """Available physical bytes, including reclaimable Windows standby pages."""
    if os.name != "nt":
        return 0
    import ctypes as ct

    class Status(ct.Structure):
        _fields_ = [("length", ct.c_uint32), ("load", ct.c_uint32),
                    ("total", ct.c_uint64), ("available", ct.c_uint64),
                    ("other", ct.c_uint64 * 5)]

    status = Status()
    status.length = ct.sizeof(status)
    return status.available if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)) else 0


def muse_read_mode(model):
    manual = os.environ.get("NEKKO_MUSE_LOAD_MODE", "").lower()
    if manual in {"auto", "dio", "mmap"}:
        return manual
    # A second R3 load after switching media models can reuse Windows' file
    # cache. Leave a model-sized margin for the rest of the desktop.
    if model.name.lower().endswith("-ru-rdna2-r3.gguf") and model.is_file():
        size = model.stat().st_size
        if size > 0 and available_ram() >= 2 * size:
            return "mmap"
    return "auto"


def muse_config(model, name, context, work, pressure=False, kv="q8_0", cpu_ffn="auto"):
    mode = muse_read_mode(model)
    # R3 adds 528 MiB in attention projections. Smaller chunks leave room for
    # the elastic KV cache at 128K on a 12 GiB card without reducing precision.
    chunk = "512" if model.name.lower().endswith("-ru-rdna2-r3.gguf") else "1024"
    if pressure:
        chunk = "256"
    args = ["--serve", "--load-mode", mode, "--model", str(model), "--ctx", str(context),
            "--elastic", "1", "--kv-init", str(min(context, 4096)),
            "--kv", "q4_0" if kv == "q4_0" else "q8_0", "--kv-swa", "q8_0", "--cpu-ffn", str(cpu_ffn),
            "--prefill-chunk", chunk, "--suffix", "auto"]
    mmproj = model.with_name("mmproj-Muse-Glimmer-1.5-30B-INT4.gguf")
    if mmproj.is_file():
        args += ["--mmproj", str(mmproj), "--vision-mode", "cpu", "--mmproj-ram", "1"]
    env = {"OMP_NUM_THREADS": "8", "HIP_VISIBLE_DEVICES": "0", "GLIMMER_RDNA2_ROW1": "1",
           "GLIMMER_RDNA2_PREFILL": "1", "GLIMMER_COMPACT_TILE": "1", "GLIMMER_RDNA2_PROMPT_TYPES": "31",
           "GLIMMER_RDNA_GROUP16": "1", "GLIMMER_RDNA2_MUSE": "1", "STRATA_GLIMMER_PA_RDNA2": "1",
           "GLIMMER_FAST_TOPK": "1", "GLIMMER_RDNA_GU": "1", "GLIMMER_SPLIT_QKVG": "1", "GLIMMER_FIXED_K": "11", "GLIMMER_RDNA_LDS": "19"}
    if (mmproj.is_file() and os.cpu_count() == 16 and "Family 6 Model 63 " in os.environ.get("PROCESSOR_IDENTIFIER", "")
            and os.environ.get("NEKKO_VISION_AFFINITY") != "0"):
        env["NCXV_THREADS"] = os.environ.get("NCXV_THREADS", "8")
        env["STRATA_VISION_SIMD"] = os.environ.get("STRATA_VISION_SIMD", "avx2")
    if model.name.lower().endswith("-ru-rdna2-r3.gguf"):
        env["GLIMMER_ADAPTIVE_TILES"] = os.environ.get("GLIMMER_ADAPTIVE_TILES", "1")
        env["GLIMMER_R3_TILES"] = os.environ.get("GLIMMER_R3_TILES", "31")
        env["GLIMMER_R3_QKVG"] = os.environ.get("GLIMMER_R3_QKVG", "1")
        env["GLIMMER_R3_HISTORY"] = os.environ.get("GLIMMER_R3_HISTORY", "1")
        env["GLIMMER_KV_MAP_2M"] = os.environ.get("GLIMMER_KV_MAP_2M", "1")
        if str(cpu_ffn) == "auto" and os.environ.get("NEKKO_MUSE_PRIORITY") != "0":
            env["NEKKO_MUSE_PRIORITY"] = "above-normal"
    if "_xs-r1" in model.name.lower():
        env["GLIMMER_IQ_REPACK"] = "0"
    return dict(exe=str(ROOT / "bin" / "strata-glimmer.exe"), args=args, cwd=str(ROOT / "bin"),
                tokenizer=str(work / "tokenizer"), model_name=name, env=env,
                arch="muse-glimmer", reasoning_effort="xhigh",
                sampling=dict(temperature=1.0, top_p=0.95, top_k=64))


SWIFT_PROFILE = "feravolt-ru-en-r1.prof"
SWIFT_PROFILE_SHA = "e4a28288d65762f2f5de9fc97bc5132e4f7f500418110a2b5b715fbd68b18ec0"


def swift_profile(model, work):
    # Strata updates counts after every turn. Never let it overwrite the public seed.
    seed = model.with_name(SWIFT_PROFILE)
    try:
        if not seed.is_file() or seed.stat().st_size > 256 * 1024:
            return None
        data = seed.read_bytes()
        if hashlib.sha256(data).hexdigest() != SWIFT_PROFILE_SHA:
            return None
        profile = work / SWIFT_PROFILE
        if profile == seed:
            return None
        if not profile.exists():
            with tempfile.TemporaryDirectory(dir=work) as tmp:
                stage = Path(tmp) / SWIFT_PROFILE
                stage.write_bytes(data)
                try:
                    stage.rename(profile)
                except FileExistsError:
                    pass
        return profile
    except OSError:
        return None  # Optional optimization, including for read-only profiles.


def configure(model, name, context, draft, kv, loop, work, *, used_mib=None, cpu_ffn="auto"):
    # R3 needs about 10 GiB for device weights plus up to 1 GiB of KV.
    # Shrink transient allocations when the desktop already occupies a GiB.
    pressure = used_mib is not None and used_mib >= 1024
    if model.name.lower() in MUSE:
        return muse_config(model, name, context, work, pressure, kv, cpu_ffn)
    swift = model.name.lower() == SWIFT
    worker = ROOT / "bin" / "strata-poly.exe"
    args = ["--serve", "--model", str(model), "--max-context", str(context),
            "--threads", "8", "--lookup", "0", "--kv", kv,
            "--vram-reserve-mib", "660"]
    env = {"STRATA_PLE_THREADS": "8", "HIP_VISIBLE_DEVICES": "0"}
    if not swift:
        draft, loop = "none", False
    if draft == "none":
        args += ["--no-draft", "--window", "1"]
    else:
        if draft == "mtp":
            args += ["--qwen4-mtp", "--window", "3"]
        else:
            args += ["--qwen4-dflash2", str(model.parent), "--window", "8"]
            env.update(STRATA_POLY_DF2_QUANT="q4_0", STRATA_POLY_DF2_CB_Q4="1")
            if draft == "hybrid":
                args += ["--hybridspec"]
        vocab = model.with_name("draft-vocab-cyrillic.bin")
        if not vocab.is_file():
            raise FileNotFoundError(vocab)
        args += ["--draft-vocab-file", str(vocab)]
    if loop:
        adapter = model.parent / "default_t2"
        if not adapter.exists():
            adapter = Path(os.environ["LOCALAPPDATA"]) / "Nekko Agent" / "atomic" / "adapters" / "default_t2"
        if not (adapter / "loop_adapter_mlx.safetensors").is_file():
            raise FileNotFoundError(adapter)
        args += ["--loop-adapter", str(adapter), "--loop-passes", "2"]
    if swift:
        profile = swift_profile(model, work)
        if profile is not None:
            args += ["--expert-profile", str(profile)]
        # Reuse complete turns and common system prompts across agent roles.
        # The existing automatic conversation RAM budget still applies. No disk spill.
        args += ["--prompt-batch", "1024" if pressure else "2048", "--stage-ring", "1", "--stage-next", "1",
                 "--conversation-cache-slots", "10", "--conversation-cache-min-tokens", "512",
                 "--shared-prefix-mib", "768", "--radix-prefix"]
        env.update(STRATA_IQ3S_BMI2="1", STRATA_EXPERIMENT_IQ3S_ROWS="1",
                   STRATA_HIP_IQ3S_CACHE="1", STRATA_QWEN4_BELL="1", STRATA_POLY_BELL_MULTI="1")
    config = dict(exe=str(worker), args=args, cwd=str(ROOT / "bin"),
                  tokenizer=str(work / "tokenizer"), model_name=name, env=env)
    mmproj = model.with_name("mmproj-Qwen4-35B-A3B-Q8_0.gguf")
    if swift and mmproj.is_file():
        # Keep the CPU projector warm for Swift's lifetime. The model supervisor
        # frees both processes together before MOSS takes the GPU.
        config["vision"] = dict(exe=str(worker.with_name("strata-vision.exe")), model=str(model),
                                mmproj=str(mmproj), gpu=False, elastic=False, threads=14)
    return config


def main():
    if sys.argv[1:] == ["--used-vram"]:
        used = dedicated_mib()
        if used is not None:
            print(used)
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--context", type=int, default=131072)
    ap.add_argument("--draft", choices=["mtp", "dflash2", "hybrid", "none"], default="mtp")
    ap.add_argument("--cpu-ffn", choices=["auto", *map(str, range(79))], default="auto")
    ap.add_argument("--kv", choices=["q8_0", "iq4_nl", "tq4", "q4_0"], default="q8_0")
    ap.add_argument("--no-loop", action="store_true")
    a = ap.parse_args()
    if not a.model.is_absolute() or not a.model.is_file() or a.model.suffix.lower() != ".gguf":
        ap.error("Atomic needs an absolute path to a local GGUF")
    muse = a.model.name.lower() in MUSE
    terminal = ROOT / "muse/terminal" if muse else TERMINAL
    if muse:
        os.environ["PATH"] = str(ROOT / "bin") + os.pathsep + os.environ.get("PATH", "")
    sys.path[:0] = [str(terminal), str(terminal / "tools"), str(ROOT / "packages")]
    # HTTP framing runs in the Python server, outside the strata-poly worker.
    os.environ.setdefault("STRATA_FAST_SSE_BATCH", "1")
    from serve import server
    import strata_tokenizer
    # The supervisor may terminate us without Python cleanup. Reuse only complete,
    # immutable tokenizer exports. Keep all writable state out of the app folder.
    model = a.model
    stat = model.stat()
    key = hashlib.sha256(f"{model}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()
    cache = Path(os.environ["LOCALAPPDATA"]) / "Nekko Agent" / "atomic" / "tokenizers"
    cache.mkdir(exist_ok=True, parents=True)
    work = cache / ("muse-v1-" + key if muse else key)
    if not work.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            export = Path(tmp) / "export"
            strata_tokenizer.extract(model, export)
            try:
                export.rename(work)
            except FileExistsError:
                pass
    cfg = configure(model, a.name, a.context, a.draft, a.kv, not a.no_loop, work, used_mib=dedicated_mib(), cpu_ffn=a.cpu_ffn)
    # Keep the worker config local, unique to the port and free of credentials.
    conf = work / f"run-{a.port}.json"
    conf.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    os.chdir(work)
    try:
        return server._main(["--engine", "strata", "--config", str(conf), "--port", str(a.port),
                             "--host", "127.0.0.1", "--offline", "--no-batch-telemetry"])
    finally:
        conf.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
