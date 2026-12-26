<div align="center">

<img src="docs/brand/feravolt.svg" width="88" alt="FeraVolt">

# FeraVolt AIO

**Full Local · Uncensored GPT / Agent + Media**

A Windows coding agent, photo studio, video generator and voice assistant in one chat.<br>
Built for Radeon RX 6700 XT · English and Russian · Based on [Nekko Agent](https://github.com/nekko-labs/nekko-agent)

[**Download Windows x64**](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1026/NekkoAgent-Setup-0.12.1026-x64.exe) · [**Get the models**](docs/aio-gpt.md) · [**Русское руководство**](docs/feravolt.md) · [Checksums](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1026/SHA256SUMS.txt)

</div>

## From a photo to a film

Start in a regular chat. Attach a portrait, ask for a red scarf, then combine the original portrait with a second photo of flowers. Ask the last result to move. Each output stays in the conversation.

| Original | “Make the scarf red” | Second input | “Let her hold the vase” |
|:--:|:--:|:--:|:--:|
| ![Original](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/portrait.png) | ![Edited image](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/edit.png) | ![Sunflowers](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/flowers.png) | ![New scene](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/combine.png) |

[Watch the local MP4](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/animate.mp4) · [Test conditions and limitations](docs/feravolt.md) · [Measurements](docs/perf-history.md#feravolt-windows-0121022--portrait-and-4-pipeline-2026-12-26)

For small edits Swift estimates the area to redraw. The compositor restores the original pixels outside a feathered boundary. For a new scene the first image anchors the composition and up to three more inform the description. Large changes in pose, faces or lettering can still drift. [See a direct portrait composite](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/background.png). The examples above use synthetic inputs. To keep a portrait and use the other image directly, ask “Человек с первого фото, фон со второго” or “Use the second photo as background”.

## What runs locally

Large GPU jobs share the Radeon. The model files live under `C:\AI\MODELS` and are installed separately. Use [the model catalogue](docs/aio-gpt.md) to set up each feature.

| When | Model | Job |
|---|---|---|
| On startup, when configured | Multilingual E5 Small INT8 · CPU | Creates embeddings for relevant RSI notes. Keyword search remains available. |
| On startup, called on demand | Laya multilingual FP16 · CPU | Classifies Russian and English input for the `decide` tool and `/v1/decisions`. Approval choices stay with the user. |
| Chat and vision | Swift-Qwen4 35B A3B · Atomic HIP, CPU mmproj | Answers, runs tools, reads images, plans media prompts and reviews local memory. The optional local swarm reuses Swift. Kilo uses online providers. |
| Dictation and voice chat | Whisper Large v3 Turbo Q8 · whisper.cpp HIP | Transcribes microphone input. The selected chat model writes the answer. |
| Voice chat, read aloud and narration | Kokoro RU v2 · ONNX | Speaks Russian and English text locally. |
| Image generation and editing | MOSS Qizhen V4 8-step Q8, Qwen text encoder, Flux2 VAE | Makes pictures, edits a source frame and uses Swift Vision for multi-image prompts. |
| Photo finishing | YuNet, GPEN BFR 512, SFace, GaterV3, ClearReality V1 | Checks up to two eligible faces, restores details and enlarges new chat photos 4×. Say “no upscale” or “без увеличения” for 1×. |
| Portrait backgrounds | MODNet FP32 · ONNX | Separates hair, clothes and skin. Attach a portrait and a background, then say “Объедини фото. Человек с первого, фон со второго”. This path skips diffusion. |
| Video | Wan 2.2 TI2V 5B Turbo, UMT5 XXL, DR34ML4Y, Wan VAE, LightVAE Pro | Animates the initial photo or starts from text. RIFE 4.6 interpolates frames, Wav2Lip animates speech when requested. |
| Music and sound | ACE-Step 1.5 Turbo Q8, Stable Audio 3 Small SFX | Creates songs, instrumentals and effects, separately or as a soundtrack. |

Generated photos appear under **Library → Images** in the current profile. The gallery references the original chats, skips private and remote conversations and keeps generated entries out of file sync. Click to preview and save a copy. The slash menu accepts both `/план` and `/plan` in Russian.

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
| Photo | [stable-diffusion.cpp](patches/stable-diffusion.cpp) with MOSS Qizhen, Cache-DiT, paired portrait LoRAs, YuNet, GPEN, SFace, GaterV3 and 4× ClearReality |
| Video | Wan 2.2 TI2V 5B Turbo with DR34ML4Y, full VAE input, LightVAE Pro output, RIFE, 480p to 720p, optional audio and lip sync. Longer clips use segments, up to 60 seconds. |
| Audio | ACE-Step Turbo Q8 music up to five minutes, SA3 effects, Whisper input and Kokoro speech. Russian singing can still vary. |
| Collaboration | Local RSI memory, optional Kilo swarm with seven free routes checked at build time (unrated entries marked), and automatic local [prompt guidance](skills) for photo, motion and sound |
| Desktop | Optional launch password, per-model API keys, local RU/EN speech controls, built-in Russian agent instructions, Ponytail and an optional Tailscale setup link |
| Build | Rust O3 and full LTO, Haswell C/C++ with ThinLTO, ROCm/HIP gfx1031 for Atomic and SD. [Measurements](docs/perf-history.md) separate speed improvements from quality tradeoffs. |

**Choose your chat model.** In Settings → General → New chats, pick Swift or any of seven free Kilo models. The swarm is optional. Chat and swarm share [model-specific sampling profiles](docs/feravolt.md#основная-модель). Cloud providers receive chat context and may use it for training.

**Media routing.** In Settings → General → Media and voice, opt in to public services for eight media tasks. Choose local only, local with automatic online fallback, or online only for each. [Providers, quotas and tested limits](docs/feravolt.md#медиа-и-голос). Online mode sends prompts, speech or attached pictures to third parties. It does not switch back to local inference. [Alternatives without ZeroGPU](docs/feravolt.md#сервисы-без-zerogpu) include instrumental composition, photo editing, background replacement and camera moves on a still photo. Public servers still have queues and limits.

**Privacy and scope.** Full local operation is possible after setup. Cloud models, the online swarm and sync can transmit content when enabled. “Uncensored” refers to the selected Swift fine-tune. Model behaviour varies. Approval prompts and sandbox restrictions remain in force. GPT describes the chat experience. No OpenAI weights are included. Check each model's licence before use or redistribution.

## Follow upstream

[Patch series and pinned bases](patches/README.md) · [Windows build](scripts/build-gfx1031.ps1) · [Engine sources and binaries](https://github.com/feravolt/nekko-agent/releases/tag/v0.12.1026) · [Verify your models](scripts/check-aio.py)

The [original project's instructions](https://github.com/nekko-labs/nekko-agent/blob/main/README.md) cover its cross-platform builds. Use this fork’s Windows instructions to reproduce the Radeon package.

## License

MIT (c) [Nekko Labs](https://nekkolabs.com). Contributions welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

The MIT license covers the code, not our names and marks. Nekko Agent, Nekko Labs, the cat logo, the app icon and Nekko the mascot are trademarks of Nekko Labs: you may use them to write about Nekko Agent (logos in the [brand and press kit](https://nekkoagent.com/docs/brand)), and a fork you share needs its own name and icon. See [TRADEMARKS.md](TRADEMARKS.md).
