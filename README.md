<div align="center">

<img src="docs/brand/feravolt.svg" width="88" alt="FeraVolt">

# FeraVolt AIO

**Full Local · Uncensored GPT / Agent + Media**

A Windows coding agent, photo studio, video generator and voice assistant in one chat.<br>
Built for Radeon RX 6700 XT · English and Russian · Based on [Nekko Agent](https://github.com/nekko-labs/nekko-agent)

[**Download Windows x64**](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/NekkoAgent-Setup-0.12.1021-x64.exe) · [**Get the models**](docs/aio-gpt.md) · [**Русское руководство**](docs/feravolt.md) · [Checksums](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/SHA256SUMS.txt)

</div>

## From a photo to a film

Start in a regular chat. Attach a portrait, ask for a red scarf, then combine the original portrait with a second photo of flowers. Ask the last result to move. Each output stays in the conversation.

| Original | “Make the scarf red” | Second input | “Let her hold the vase” |
|:--:|:--:|:--:|:--:|
| ![Original](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/portrait.png) | ![Edited image](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/edit.png) | ![Sunflowers](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/flowers.png) | ![New scene](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/combine.png) |

[Watch the local MP4](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1021/animate.mp4) · [Test conditions and limitations](docs/feravolt.md) · [Measurements](docs/perf-history.md#feravolt-windows-0121021--local-inference-2026-12-25)

A single photo goes through the VAE. A set of two to four pictures goes through Swift Vision, which describes the requested scene for MOSS. Both methods redraw details. Expect variation in faces, text and fine geometry. Use **Enhance photo** for restoration without diffusion.

## Run it locally

1. **Install** the [latest release](https://github.com/feravolt/nekko-agent/releases/latest). The unsigned Windows installer includes both engines. Check the SHA-256 before running it. The historical `NekkoAgent` filenames are kept for existing updates.
2. **Choose your weights** in the [model guide](docs/aio-gpt.md). Place them under `C:\AI\MODELS`. Start with Swift, its draft vocabulary, T2 adapter and optional vision projector. Models and adapters are separate downloads. Some exact local conversions have checksums and source links only.
3. **Restart** and choose **Только локально** for offline work. Swift is the default on a fresh configured installation. E5 and Laya start on the CPU when installed and enabled. Large GPU models load on demand and take turns.
4. **Try a prompt** in Russian or English. “Замени фон на фото”, “Оживи фото на 3 секунды”, “Напиши песню на русском”, “Generate a sound effect of rain on glass”. Use the microphone for speech or read an answer aloud.

Tested configuration is Windows x64, Haswell with AVX2, 64 GB RAM and Radeon RX 6700 XT 12 GB (gfx1031). Other GPUs and CPUs need their own builds and testing. The [upstream downloads](https://github.com/nekko-labs/nekko-agent/releases) cover other platforms.

## What this fork adds

Nekko provides the chat, workspace tools, approvals, skills, MCP, local server and optional cloud providers. These are the changes in the FeraVolt Windows profile.

| Area | FeraVolt additions |
|---|---|
| Agent | Russian defaults, bilingual local [assistant instructions](crates/nekkod/src/local-assistant.txt), [E5 memory retrieval and Laya decisions](docs/aio-gpt.md#e5--laya) on CPU |
| Text and vision | [Atomic Engine](patches/atomic-engine) with Swift-Qwen4 35B A3B IQ3_S, 128K context, MTP, Loop T2 and Q8_0 KV. Optional HybridSpec, DFlash 2 and experimental TurboQuant. CPU mmproj stays warm with Swift. |
| Photo | [stable-diffusion.cpp](patches/stable-diffusion.cpp) with MOSS Qizhen, Cache-DiT, paired portrait LoRAs, YuNet, GPEN, SFace, GaterV3 and optional 4× ClearReality |
| Video | Wan 2.2 TI2V 5B Turbo with DR34ML4Y, full VAE input, LightVAE Pro output, RIFE, 480p to 720p, optional audio and lip sync. Longer clips use segments, up to 60 seconds. |
| Audio | ACE-Step Turbo Q8 music up to five minutes, SA3 effects, Whisper input and Kokoro speech. Russian singing can still vary. |
| Collaboration | Local RSI memory, optional Kilo swarm with five free routes checked at build time, and automatic local [prompt guidance](skills) for photo, motion and sound |
| Build | Rust O3 and full LTO, Haswell C/C++ with ThinLTO, ROCm/HIP gfx1031 for Atomic and SD. [Measurements](docs/perf-history.md) separate speed improvements from quality tradeoffs. |

**Privacy and scope.** Full local operation is possible after setup. Cloud models, the online swarm and sync can transmit content when enabled. “Uncensored” refers to the selected Swift fine-tune. Model behaviour varies. Approval prompts and sandbox restrictions remain in force. GPT describes the chat experience. No OpenAI weights are included. Check each model's licence before use or redistribution.

## Follow upstream

[Patch series and pinned bases](patches/README.md) · [Windows build](scripts/build-gfx1031.ps1) · [Engine sources and binaries](https://github.com/feravolt/nekko-agent/releases/tag/v0.12.1021) · [Verify your models](scripts/check-aio.py)

The [original project's instructions](https://github.com/nekko-labs/nekko-agent/blob/main/README.md) cover its cross-platform builds. Use this fork’s Windows instructions to reproduce the Radeon package.

## License

MIT (c) [Nekko Labs](https://nekkolabs.com). Contributions welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

The MIT license covers the code, not our names and marks. Nekko Agent, Nekko Labs, the cat logo, the app icon and Nekko the mascot are trademarks of Nekko Labs: you may use them to write about Nekko Agent (logos in the [brand and press kit](https://nekkoagent.com/docs/brand)), and a fork you share needs its own name and icon. See [TRADEMARKS.md](TRADEMARKS.md).
