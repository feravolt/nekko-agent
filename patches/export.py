"""Generate and replay topic diffs in a temporary index without touching the checkout."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "patches"
BASE = (PATCHES / "base-commit").read_text().strip()
parser = argparse.ArgumentParser()
action = parser.add_mutually_exclusive_group(required=True)
action.add_argument("--write", action="store_true")
action.add_argument("--check", action="store_true")
opts = parser.parse_args()

def git(repo, *args, env=None):
    return subprocess.check_output(["git", "-C", str(repo), "-c", "core.autocrlf=false", *args], env=env)

def emit(name, expected):
    path = PATCHES / name
    if opts.write:
        path.write_bytes(expected)
    elif path.read_bytes() != expected:
        raise SystemExit(f"Regenerate {name} from committed changes")

def replay(repo, base, patches, excludes=()):
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git(repo, "read-tree", base, env=env)
        for p in patches:
            git(repo, "apply", "--cached", "--whitespace=nowarn", str(p), env=env)
        git(repo, "diff", "--exit-code", "--cached", "HEAD", "--", ".", *excludes, env=env)

def group(p):
    if any(s in p for s in ("russian", "ru.json", "ruEngine.json", "i18n.", "locale.ts", "texts.ts", "texts.test.ts", "onboardingMessages",
                            "firstPromptIntroGate", "CleanStartGreeting", "ChatMetrics.", "ComposerEffortPicker.test", "LanguagePicker", "WorkspaceCard.tsx", "agentPanelView.ts", "ModePanel.tsx", "electron.vite.")):
        return "0001-russian.patch"
    if any(s in p for s in ("/atomic/", "atomicPeers", "AtomicPanel", "RsiMemory", "ChatPane.tsx", "turns.rs", "openai_compat", "preload/", "windowChrome", "global.d.ts", "main/index.ts", "shared/src/chat")) and not p.endswith("launch.py"):
        return "0003-swarm-rsi-kilo.patch"
    if p.startswith(("docs/", "scripts/", "AGENTS", ".git", "spec/")):
        return "0004-build-and-docs.patch"
    return "0002-local-runtimes.patch"

topics = {}
exclude = ":(exclude)patches/**"
for path in git(ROOT, "diff", "--name-only", "-z", "--no-renames", BASE, "HEAD", "--", ".", exclude).decode().split("\0"):
    if path:
        topics.setdefault(group(path), []).append(path)
for name, files in sorted(topics.items()):
    emit(name, git(ROOT, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", "--full-index", "--binary",
                   "--no-color", "--diff-algorithm=myers", BASE, "HEAD", "--", *files))
series = sorted(topics)
if opts.check and sorted(p.name for p in PATCHES.glob('*.patch')) != series:
    raise SystemExit("Unexpected or missing Nekko topic patch")
emit("series", "".join(n + "\n" for n in series).encode())
replay(ROOT, BASE, [PATCHES / p for p in series], [exclude])
engine = ROOT / "vendor/atomic-engine"
atomic = sorted((PATCHES / "atomic-engine").glob("*.patch"))
emit("atomic-engine/series", "".join(p.name + "\n" for p in atomic).encode())
if (engine / ".git").exists():
    replay(engine, (PATCHES / "atomic-engine/base-commit").read_text().strip(), atomic)
    print("Atomic Engine replay OK")
sd = ROOT / "vendor/stable-diffusion.cpp"
diffusion = sorted((PATCHES / "stable-diffusion.cpp").glob("*.patch"))
emit("stable-diffusion.cpp/series", "".join(p.name + "\n" for p in diffusion).encode())
if (sd / ".git").exists():
    replay(sd, (PATCHES / "stable-diffusion.cpp/base-commit").read_text().strip(), diffusion)
    print("stable-diffusion.cpp replay OK")
print("Nekko replay OK")
tiny = sorted((PATCHES / "tinyasr").glob("*.patch"))
emit("tinyasr/series", "".join(p.name + "\n" for p in tiny).encode())
print(f"Patch inventory: Nekko {len(series)}, Atomic {len(atomic)}, SD {len(diffusion)}, TinyASR {len(tiny)}")
