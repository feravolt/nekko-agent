# FeraVolt AIO · patch map

The fork keeps its own application and two independently replayable engine series. Use the source ZIPs for the exact patched engines, or start with the commits below. Engine checkouts and weights stay outside Git history.

| Project | Upstream base | Ordered changes | Scope |
|---|---|---|---|
| Nekko | [revision](base-commit) | [four topics](series) | Russian UI, runtimes, swarm and RSI, Windows build and docs |
| Atomic Engine | [revision](atomic-engine/base-commit) | [nineteen patches](atomic-engine/series) | Windows HIP, Muse Glimmer 1.5 on RDNA2, Qwen4, MTP, HybridSpec, IQ3_S, TurboQuant experiments, ThinLTO, AVX2 vision, adaptive prompt tiles and mixed R3 projections |
| stable-diffusion.cpp | [revision](stable-diffusion.cpp/base-commit) | [thirteen patches](stable-diffusion.cpp/series) | MOSS Cache-DiT and [large embedded images](https://github.com/leejet/stable-diffusion.cpp/pull/2576), AVX2 INT8/W4, image resize, temporal VAE assembly, multilingual prompts and LoRA links within the model directory |
| TinyASR | [revision](tinyasr/base-commit) | [two patches](tinyasr/series) | Reuse the filter bank and VAD buffers on CPU and share speech scores for completed clips |

For the earlier 0.12.1024 tag, the correct patched diffusion tree for base `b8d5494a8` is `472b601d9ed8f99a358de761095513f777d82946`. Its build script retained the preceding tree check. Use that corrected tree ID when reproducing that archived version.

For local voice, [install the TinyASR pack](../docs/aio-gpt.md#kokoro--tinyasr--sa3). The worker is built from pinned Rust sources and the three model files stay outside Git and the installer.

## Reproduce 0.12.1028-feravolt.1

Start from the [release tag](https://github.com/feravolt/nekko-agent/tree/v0.12.1028-feravolt.1). Check out the tag with a clean working tree. Use `-Pinned` only to reproduce that exact release. A new release must include the reviewed Nekko main commit in its history and rebuild both engines.

See the [build environment](../docs/feravolt.md) for prerequisites. The Windows build initialises missing checkouts under `vendor/`, checks the expected Git trees, and archives each runtime and its patched source separately.

```powershell
pwsh -File scripts/build-gfx1031.ps1 -Tools $env:NEKKO_BUILD_TOOLS -Version 0.12.1028-feravolt.1 -Pinned
python -B patches/export.py --check
```

## Reviewed changes for 0.12.1028-feravolt.1

- [Nekko fa373c6fc](https://github.com/nekko-labs/nekko-agent/commit/fa373c6fc) includes remote task status updates. The Windows adaptation of [#6267](https://github.com/nekko-labs/nekko-agent/pull/6267) hands off a pending first message to the existing swarm and media paths. An unconfirmed draft remains recoverable.
- [Atomic 398793e4e](https://github.com/AtomicBot-ai/atomic-engine/commit/398793e4e) updates DeepSeek. [Patch 0018](../docs/perf-history.md#muse-r14) tunes prompt tiles. [Patch 0019](../docs/perf-history.md#muse-r15) batches mixed R3 projections and split attention loads. It adapts [Strata #11175](https://github.com/Niko1221/Strata/pull/11175) to 2 MiB-aligned KV extents. [Patch 0020](../docs/perf-history.md#muse-r16) shares temporary buffers across disjoint phases, batches IQ2_S gate/up and retains more of the R3 conversation. [Reproduce the measurements](../scripts/muse/README.md#r16).
- [SD #2794](https://github.com/leejet/stable-diffusion.cpp/pull/2794) informed the single-pass whitespace normalization in patch 0013 for T5 and UMT5 prompts. The CPU path preserves UTF-8 bytes.
- TinyASR patch 0002 shares Silero scores within one completed clip. It builds on the CPU work inspired by [#123](https://github.com/dkaraush/tinyasr/pull/123). The [paired worker check](../scripts/test-tinyasr-pair.py) takes a model directory, two worker executables and 16 kHz mono signed 16-bit PCM clips.

## Reviewed changes for 0.12.1025-feravolt.1

- [Atomic 06df01ef3](https://github.com/AtomicBot-ai/atomic-engine/commit/06df01ef3) updates DeepSeek context sizing. The Windows fork keeps its HybridSpec path alongside upstream Qwen4 round selection. Patch 0017 handles partial prompt blocks on RDNA2. [Measurements](../docs/perf-history.md#muse-r13).
- [SD #2787](https://github.com/leejet/stable-diffusion.cpp/pull/2787) permits LoRA symlinks to files inside the model directory. A link outside that directory still fails the path check.
- [TinyASR #123](https://github.com/dkaraush/tinyasr/pull/123) informed the CPU buffer changes. The fork retains the original search and language detection. Build the Windows worker with `python -B scripts/build-tinyasr.py`.
- [Nekko #6161](https://github.com/nekko-labs/nekko-agent/pull/6161) moves the context popover outside the chat scroll area. The Russian labels fit narrow windows.

## Reviewed backports for 0.12.1023-feravolt.6

- [Nekko #4214](https://github.com/nekko-labs/nekko-agent/pull/4214) removes inline Grok search markers. The fork limits this to recognized citation cards in assistant messages.
- [SD #2774](https://github.com/leejet/stable-diffusion.cpp/pull/2774) includes the correction for signed −128. This dispatch targets the CPU INT8 and packed W4 linear paths. Ordinary GGUF Q8_0 and Q3_K inference on HIP uses different kernels.
- [SD #2779](https://github.com/leejet/stable-diffusion.cpp/pull/2779) separates the two filter axes and skips unused input columns. [SD #2628](https://github.com/leejet/stable-diffusion.cpp/pull/2628) assembles temporal VAE tiles once. The ONNX LightVAE decoder and RIFE file interface are separate.
- [SD #2775](https://github.com/leejet/stable-diffusion.cpp/pull/2775) keeps DAYBREAK intact. Patch 0011 also checks Unicode neighbours using SD’s existing utf8proc.
- Atomic [#18](https://github.com/AtomicBot-ai/atomic-engine/pull/18) is already represented in the HIP series. [#26](https://github.com/AtomicBot-ai/atomic-engine/pull/26) targets DeepSeek on CUDA. [#35](https://github.com/AtomicBot-ai/atomic-engine/pull/35) adds Qwen4 adapters to strata-poly. Neither targets Muse Glimmer on gfx1031.

Run `python -B scripts/test-sd-cpu.py` in the build environment with ROCm clang on PATH. The pinned upstream tensor header supplies the reference resize loop. Run `target/release/atomic/python/python.exe -I -B -X utf8 scripts/benchmark-media-onnx.py` with the optional weights installed for DirectML timings.

## Move to a new base

1. Fetch and review all three upstream branches and relevant open pull requests. Use a fresh worktree to merge the new application base. Resolve conflicts in source files first.
2. For each engine, use a clean checkout at its new base and apply the patches in `series` order. Drop changes already upstream. Retest and export any revised engine patches with `git format-patch`. Update its `base-commit`, the expected commit and tree in [build-gfx1031.ps1](../scripts/build-gfx1031.ps1), and the archive revision in [archive-gfx1031.py](../scripts/archive-gfx1031.py).
3. Update [base-commit](base-commit) and commit the application changes. Run `python -B patches/export.py --write`. Export reads committed content. Review and commit the refreshed diffs and series. Run `python -B patches/export.py --check` with both engine checkouts present. Expect three successful replay messages. Replay uses temporary Git indexes.
4. Run the application, hardware and model checks in the [guide](../docs/feravolt.md). An ordinary build refreshes the Kilo roster. Pin only when reproducing a known release. Verify hashes of the uploaded assets against the staged files.

A clean replay proves the source trees match. Each new base still needs runtime tests. The [release channel](https://github.com/feravolt/nekko-agent/releases) belongs to this fork.
