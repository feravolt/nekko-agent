"""Check Muse tool history with the local GGUF template, without exporting user data."""
from pathlib import Path
import importlib.util
from unittest.mock import patch
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
terminal = root / "vendor/atomic-engine/muse/terminal"
sys.path[:0] = [str(terminal), str(terminal/"tools"), str(root/"target/release/atomic/packages")]
from gguf_reader import GGUFFile
from serve.frontend import ChatTemplate, use_family

use_family("muse")

spec = importlib.util.spec_from_file_location("atomic_launcher", root/"apps/desktop/atomic/launch.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)
model = Path(sys.argv[1])
with tempfile.TemporaryDirectory() as temp:
    path = Path(temp)
    for requested, expected in (("dio", "dio"), ("mmap", "mmap"), ("auto", "auto")):
        with patch.dict("os.environ", NEKKO_MUSE_LOAD_MODE=requested):
            plan = launcher.configure(model, "muse", 131072, "mtp", "tq4", True, path)
            assert plan["args"][plan["args"].index("--load-mode")+1] == expected
    with patch.dict("os.environ", NEKKO_MUSE_LOAD_MODE=""):
        r3_file = path / "Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2-R3.gguf"
        r3_file.write_bytes(b"test")
        with patch.object(launcher, "available_ram", return_value=7):
            assert launcher.muse_read_mode(r3_file) == "auto"
        with patch.dict("os.environ", NEKKO_MUSE_PRIORITY="1"):
            def priority(cpu):
                cfg = launcher.muse_config(r3_file, "muse", 131072, path, cpu_ffn=cpu)
                return cfg["env"].get("NEKKO_MUSE_PRIORITY")
            assert priority("auto") == "above-normal"
            assert priority(1) is None
            with patch.dict("os.environ", NEKKO_MUSE_PRIORITY="0"):
                assert priority("auto") is None
        with patch.object(launcher, "available_ram", return_value=8):
            assert launcher.muse_read_mode(r3_file) == "mmap"
            assert launcher.muse_read_mode(path / "other.gguf") == "auto"
            with patch.dict("os.environ", NEKKO_MUSE_LOAD_MODE="dio"):
                assert launcher.muse_read_mode(r3_file) == "dio"
    args = plan["args"]
    assert plan["arch"] == "muse-glimmer" and args[args.index("--load-mode")+1] == "auto"
    assert plan["env"]["GLIMMER_COMPACT_TILE"] == "1"
    assert plan["env"]["GLIMMER_RDNA_LDS"] == "19"
    assert plan["env"]["GLIMMER_RDNA2_PROMPT_TYPES"] == "31"
    assert plan["env"]["GLIMMER_RDNA2_MUSE"] == "1"
    assert plan["env"]["GLIMMER_RDNA_GROUP16"] == "1"
    assert "--draft" not in args and "--qwen4-mtp" not in args
    assert args[args.index("--ctx")+1] == "131072"
    assert args[args.index("--vision-mode")+1] == "cpu"
    with patch.dict("os.environ", {"PROCESSOR_IDENTIFIER": "Intel64 Family 6 Model 63 Stepping 2", "NEKKO_VISION_AFFINITY": "1"}), patch("os.cpu_count", return_value=16):
        tuned = launcher.muse_config(model, "muse", 131072, path)
        assert tuned["env"]["NCXV_THREADS"] == "8"
        assert tuned["env"]["STRATA_VISION_SIMD"] == "avx2"
    r3 = model.stem.lower().endswith("-ru-rdna2-r3")
    with patch.dict("os.environ", GLIMMER_R3_QKVG="0", GLIMMER_KV_MAP_2M="0", GLIMMER_R3_HISTORY="0"):
        control = launcher.muse_config(model, "muse", 131072, path)
        for flag in ("GLIMMER_R3_QKVG", "GLIMMER_KV_MAP_2M", "GLIMMER_R3_HISTORY"):
            assert control["env"].get(flag) == ("0" if r3 else None)
    with patch.dict("os.environ", {}, clear=True):
        default = launcher.muse_config(model, "muse", 131072, path)
        for flag in ("GLIMMER_R3_QKVG", "GLIMMER_KV_MAP_2M", "GLIMMER_R3_HISTORY"):
            assert default["env"].get(flag) == ("1" if r3 else None)
    assert args[args.index("--prefill-chunk")+1] == ("512" if r3 else "1024")
    assert args[args.index("--kv")+1] == args[args.index("--kv-swa")+1] == "q8_0"
    hybrid = launcher.configure(model, "muse", 131072, "none", "q4_0", False, path, cpu_ffn=2)["args"]
    assert hybrid[hybrid.index("--cpu-ffn")+1] == "2"
    assert hybrid[hybrid.index("--kv")+1] == "q4_0"
    assert hybrid[hybrid.index("--kv-swa")+1] == "q8_0"
    assert args[args.index("--cpu-ffn")+1] == "auto"
    for used, low in ((1023, False), (1024, True)):
        if r3:
            a = launcher.configure(model, "muse", 131072, "none", "q8_0", False, path, used_mib=used)["args"]
            assert a[a.index("--prefill-chunk")+1] == ("256" if low else "512")
            assert a[a.index("--ctx")+1] == "131072"
            assert a[a.index("--kv")+1] == a[a.index("--kv-swa")+1] == "q8_0"
        a = launcher.configure(path / launcher.SWIFT, "swift", 131072, "none", "q8_0", False, path, used_mib=used)["args"]
        assert a[a.index("--prompt-batch")+1] == ("1024" if low else "2048")
        assert a[a.index("--max-context")+1] == "131072"
        assert "--expert-profile" not in a and "--kv-resident" not in a
        assert a[a.index("--vram-reserve-mib")+1] == "660"
    import hashlib
    seed = path / launcher.SWIFT_PROFILE
    seed.write_bytes(b"0 1 2\n")
    cache = path / "cache"
    cache.mkdir()
    assert launcher.swift_profile(path / launcher.SWIFT, cache) is None
    with patch.object(launcher, "SWIFT_PROFILE_SHA", hashlib.sha256(seed.read_bytes()).hexdigest()):
        a = launcher.configure(path / launcher.SWIFT, "swift", 131072, "none", "q8_0", False, cache)["args"]
        dest = Path(a[a.index("--expert-profile")+1])
        assert dest.parent == cache and dest.read_bytes() == seed.read_bytes()
        dest.write_bytes(b"0 1 3\n")
        assert launcher.swift_profile(path / launcher.SWIFT, cache).read_bytes() == b"0 1 3\n"
        assert seed.read_bytes() == b"0 1 2\n"
    template = path / "chat_template.jinja"
    template.write_text(GGUFFile(model).metadata["tokenizer.chat_template"], encoding="utf8")
    chat = ChatTemplate(template)
    def exchange(name, result, args):
        return [dict(role="user", content=name),
                dict(role="assistant", content="", tool_calls=[dict(id="call_1",type="function",
                     function=dict(name=name, arguments=args))]),
                dict(role="tool", tool_call_id="call_1", content=result)]
    for args in ({}, None, ""):
        first = exchange("weather", "СЏСЃРЅРѕ", args)
        following = [dict(role="assistant", content="РЇСЃРЅРѕ.")] + exchange("time", "12:00", {})
        render = lambda rows: chat.render(rows, reasoning_effort="low", add_generation_prompt=False)
        before = render(first)
        after = render(first + following)
        assert after.startswith(before) and 'tool_output name="weather"' in before
        assert 'tool_output name="time"' in after[len(before):]
        assert first[1]["tool_calls"][0]["function"]["arguments"] == args
print("Muse launch, CPU vision and tool history OK")
