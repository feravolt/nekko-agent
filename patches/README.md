# FeraVolt AIO · patch map

The fork keeps its own application and two independently replayable engine series. Use the source ZIPs for the exact patched engines, or start with the commits below. Engine checkouts and weights stay outside Git history.

| Project | Upstream base | Ordered changes | Scope |
|---|---|---|---|
| Nekko | [fb1a57b01](https://github.com/nekko-labs/nekko-agent/commit/fb1a57b010e9508857c373cfca3be59534c0c552) | [four topics](series) | Russian UI, runtimes, swarm and RSI, Windows build and docs |
| Atomic Engine | [39ed679c9](https://github.com/AtomicBot-ai/atomic-engine/commit/39ed679c9c54e102c622bb73afbdf0fd3f011bdd) | [sixteen patches](atomic-engine/series) | Windows HIP, Muse Glimmer 1.5 on RDNA2, Qwen4, MTP, HybridSpec, IQ3_S, TurboQuant experiments, ThinLTO, streaming and shared AVX2 vision input panels |
| stable-diffusion.cpp | [400a53052](https://github.com/leejet/stable-diffusion.cpp/commit/400a53052b71177602590abfb33f8a39829d7d0a) | [two patches](stable-diffusion.cpp/series) | MOSS Cache-DiT and [large embedded images](https://github.com/leejet/stable-diffusion.cpp/pull/2576) |

For the earlier 0.12.1024 tag, the correct patched diffusion tree for base `b8d5494a8` is `472b601d9ed8f99a358de761095513f777d82946`. Its build script retained the preceding tree check. Use that corrected tree ID when reproducing that archived version.

## Reproduce 0.12.1022-feravolt.1

Check out [v0.12.1022-feravolt.1](https://github.com/feravolt/nekko-agent/tree/v0.12.1022-feravolt.1) first.

Check out the release tag. See the [build environment](../docs/feravolt.md) for prerequisites. The Windows build initialises missing checkouts under `vendor/`, checks the expected Git trees, and archives each runtime and its patched source separately.

```powershell
pwsh -File scripts/build-gfx1031.ps1 -Tools $env:NEKKO_BUILD_TOOLS -Version 0.12.1022-feravolt.1 -Pinned
python -B patches/export.py --check
```

## Move to a new base

1. Fetch and review all three upstream branches and relevant open pull requests. Use a fresh worktree to merge the new application base. Resolve conflicts in source files first.
2. For each engine, use a clean checkout at its new base and apply the patches in `series` order. Drop changes already upstream. Retest and export any revised engine patches with `git format-patch`. Update its `base-commit`, the expected commit and tree in [build-gfx1031.ps1](../scripts/build-gfx1031.ps1), and the archive revision in [archive-gfx1031.py](../scripts/archive-gfx1031.py).
3. Update [base-commit](base-commit) and commit the application changes. Run `python -B patches/export.py --write`. Export reads committed content. Review and commit the refreshed diffs and series. Run `python -B patches/export.py --check` with both engine checkouts present. Expect three successful replay messages. Replay uses temporary Git indexes.
4. Run the application, hardware and model checks in the [guide](../docs/feravolt.md). An ordinary build refreshes the Kilo roster. Pin only when reproducing a known release. Verify hashes of the uploaded assets against the staged files.

A clean replay proves the source trees match. Each new base still needs runtime tests. The [release channel](https://github.com/feravolt/nekko-agent/releases) belongs to this fork.
