<div align="center">

<img src="docs/brand/feravolt.svg" width="88" alt="FeraVolt">

# FeraVolt AIO · Nekko Agent

**A local AI agent for code, files, voice and media with support for uncensored models**<br>
Windows x64 · 8–12 GB VRAM target · Radeon gfx1031 · English and Russian

[**Download**](https://github.com/feravolt/nekko-agent/releases/latest) · [**Русский**](README.ru.md) · [Muse R3](https://huggingface.co/FeraVolt/Muse-Glimmer-1.5-30B-Uncensored-R3-RDNA2-GGUF) · [Model files](docs/aio-gpt.md) · [Measurements](#measurements) · [Build](docs/feravolt.md#сборка-и-проверка) · [Patches](patches/README.md)

</div>

**[Models on Hugging Face](https://huggingface.co/FeraVolt/Nekko-AIO-Models)** · Choose a group for chat, vision, memory, speech or media. From the release source folder run `py -3.13 -B scripts/download-aio.py --list`, then replace `--list` with e.g. `chat vision agents`. SHA-256 is checked before saving.

The [downloader](docs/aio-gpt.md) gets 41 files from this collection and [five from their authors](https://huggingface.co/FeraVolt/Nekko-AIO-Models/blob/main/EXTERNAL.md). The 47th file, the [Wan LoRA](https://huggingface.co/FeraVolt/Nekko-AIO-Models/blob/main/loras/README.md), requires signing in to Civitai. Another [20 files for transcription and voice conversion](https://huggingface.co/FeraVolt/Nekko-AIO-Models/blob/main/audio/voice-packs/weights.json) are optional.

[Face restoration](https://huggingface.co/FeraVolt/Nekko-AIO-Models#restore) · [Upscaling](https://huggingface.co/FeraVolt/Nekko-AIO-Models/tree/main/upscalers) · [Speech and effects](https://huggingface.co/FeraVolt/Nekko-AIO-Models/tree/main/audio) · [Music](https://huggingface.co/FeraVolt/Nekko-AIO-Models/tree/main/music) · [Video](https://huggingface.co/FeraVolt/Nekko-AIO-Models#video)

FeraVolt AIO brings [Nekko Agent](https://github.com/nekko-labs/nekko-agent) and local Windows models into one chat. Fix code, discuss a project by voice, edit a photo or turn it into a narrated clip. Pick a free cloud model for chat or opt into online fallback for media.

**Windows release** · [0.12.1035-feravolt.3](https://github.com/feravolt/nekko-agent/releases/tag/v0.12.1035-feravolt.3) · Muse R3 by default, Atomic r20, SD r20, TinyASR and Tiny Vanya F1.

**Current source** · [30 patches](patches/README.md) across Nekko, Atomic, SD and TinyASR. The Strata runtimes omit 240 development files. For [Windows builds](docs/feravolt.md#сборка-и-проверка), run `git config --local nekko.buildInRepo true` to keep build caches and temporary files in the primary checkout’s `.scratch/build`.

**Hardware.** The Windows package targets Haswell AVX2 and Radeon RX 6700 XT (gfx1031). Tested with 12 GB VRAM and 64 GB RAM. The 8 GB calibration target applies to selected media workloads. Muse R3 with a 128K window can exceed it. Memory use varies with the model, driver and other apps. Other GPUs may need a different build.

## First run

1. Download **NekkoAgent-Setup** from [Releases](https://github.com/feravolt/nekko-agent/releases/latest) and verify its [SHA-256](https://github.com/feravolt/nekko-agent/releases/latest/download/SHA256SUMS.txt). The unsigned installer includes Atomic Engine and stable-diffusion.cpp.
2. Use the wizard or [model guide](docs/aio-gpt.md) to put the weights you need under `C:\AI\MODELS`. Start with Muse R3 and its INT4 projector for chat with images. Models, LoRAs and FFmpeg are separate. The downloader verifies SHA-256 and keeps existing files. The Wan LoRA needs a Civitai sign-in.
3. Restart the app. A new profile prefers Muse R3 when present. Choose a different chat model under **Settings → General → New chats** or in the composer. Updates keep your selection.
4. Under **General → Media and voice**, set one mode for all eight tasks. **Local** is the default. **Auto** tries the PC first and sends the request online after a failure. **Online** goes directly to the selected public service. Cancellation never requests a fallback.

For private work, select a local chat model, keep the swarm local, turn off sync and use local media. External providers may receive instructions, conversation history, attachments or audio and may keep or train on submitted data. Free access, queues, quotas and supported tasks can change. [Services and limits](docs/feravolt.md#медиа-и-голос).

## Beyond upstream Nekko

[Nekko Agent](https://github.com/nekko-labs/nekko-agent) provides the chat, workspace tools, approvals, skills, MCP and local server. The Windows fork adds the following.

### Agent, swarm and memory

| Feature | What you can do |
|---|---|
| Desktop | Start in Russian with Nord, switch to English, use one compact toolbar for attachments, access, mode, swarm, model, context and voice. Notifications follow your theme. Completed plans collapse. |
| Instructions | Edit and reset [shared rules](crates/nekkod/src/local-assistant.txt), your preferences and the [request template](crates/nekkod/src/local-wrapper.txt). Preview three instruction sizes. Use Ponytail, bilingual skills and shortcuts such as `/plan` and `/план`. |
| Chat | Choose reasoning depth on supported models. Keep Muse visible when switching to Kilo. View localized activity recaps with collapsed prompts, import Grok replies without inline search markers and keep your own examples intact. |
| Kilo Free | Pick any of five free primary models with [individual sampling profiles](apps/desktop/src/atomic/kilo-sampling.json). [Build checks](scripts/refresh-kilo.py) probe availability and sort by Intelligence Index, then HLE for remaining places. |
| Swarm | Ask up to five specialists to analyse, implement, review, research or test. Laya can pick three enabled peers. Local runs share one worker in sequence. Online peers run in parallel. Expand answers, see failures, or stop the run. |
| Experience | Successful compaction consolidates local notes. A method verified across three replies can become a skill. Search with `/опыт` and a topic. [How it works](docs/feravolt.md#опыт-при-сжатии-контекста) |
| RSI | Retrieve notes with E5 on CPU or keyword search. Inspect compact recall, save and update markers in the chat. Manage notes under Memory. Cloud peers receive only preset general rules from RSI. The chat request itself goes to the provider. |
| Decisions | Run bilingual Laya on CPU for routing, the `decide` tool and `/v1/decisions`. Approval decisions stay with you. |

### Media in the conversation

| Feature | Local workflow |
|---|---|
| Prompts | Attach references or continue from the last result. [Media skills](skills) refine descriptions of scenes, motion and audio. Requests and outputs stay in the conversation. |
| Photos | [Juggernaut MOSS Turbo V2 Q8_0 LSQ](https://huggingface.co/FeraVolt/Nekko-AIO-Models#photo) · 1152 × 1728 in six steps with Cache-DiT. Generate, edit, combine or restore photos in chat. |
| Preservation | Muse suggests the edit region. Restore source pixels outside the feathered mask. MODNet puts a subject on a second background without redrawing the face. Full scene changes can affect likeness. |
| Detail | YuNet selects up to two faces, GPEN restores them and SFace checks similarity. GaterV3 Restore runs at 1×. ClearReality enlarges new photos 4× unless you ask for “no upscale”. |
| Video | Wan 2.2 TI2V 5B Turbo, UMT5 XXL, DR34ML4Y LoRA, Wan VAE input, LightVAE Pro output and Cache-DiT. Generate from text or a photo, restore and enlarge 480p to 720p, interpolate to 24 fps with RIFE and export MP4. Segments support up to 60 seconds. |
| Sound | ACE-Step 1.5 Turbo Q8 creates songs and instrumentals up to five minutes. Russian vocals vary. SA3 makes effects up to 20 seconds. Add music, effects, speech and Wav2Lip sync to video. |
| Voice | [TinyASR and Tiny Vanya F1](docs/aio-gpt.md#tiny-vanya--tinyasr--sa3) preload on CPU. Dictate in Russian or English. The chat model answers. The same female voice speaks in Talk, Read aloud and video narration. Preview the voice and adjust speed and intonation in Settings. |
| Library | View, save, hide or restore images from regular local chats. Move disk files to the Windows Recycle Bin separately. Private and remote chats stay out of the gallery. |
| Free alternatives | Switch providers for speech, audio, photos, edits, enhancement and video. [Alternatives outside ZeroGPU](docs/feravolt.md#сервисы-без-zerogpu) include instrumental composition, edits, background replacement and camera moves. |

### Engines and access

- **Atomic Engine** runs the [Muse R3 calibration](scripts/muse/README.md) with 128K context, Q8_0 KV, CPU vision, AVX2 and tuned RDNA2 kernels. Choose Auto, GPU or hybrid placement and optional global Q4_0. TurboQuant 4, HybridSpec and MTP are engine features for compatible Qwen4 configurations. Muse runs without speculative decoding.
- **Media runtime** includes [SD patches](patches/README.md) for MOSS caching, large images, multilingual prompts, AVX2 INT8/W4, filtered resizing and temporal VAE tiles. Heavy GPU tasks take turns and release memory. CPU helpers and speech workers support preload.
- **Access** includes an optional startup password, API keys scoped to individual local models and optional Tailscale installation via WinGet for phone access. The password protects app entry. Disk encryption is separate.
- **Build and updates** use Haswell, O3, Rust full LTO, C/C++ ThinLTO and HIP/ROCm gfx1031. Both engines follow this fork. Each release includes source archives, binaries and checksums. The upstream tag is followed by `-feravolt.N`. Install over a legacy unsuffixed build once to move channels. [Build instructions](docs/feravolt.md#сборка-и-проверка) · [Verify weights](scripts/check-aio.py).

## From a photo to a film

Synthetic examples. For a direct composite, ask “Keep the person from the first photo and use the second as the background.”

| Original | “Make the scarf red” | Second input | “Let her hold the vase” |
|:--:|:--:|:--:|:--:|
| ![Original](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/portrait.png) | ![Edited image](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/edit.png) | ![Sunflowers](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/flowers.png) | ![New scene](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/combine.png) |

[Watch the local MP4](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/animate.mp4) · [Test conditions and limitations](docs/feravolt.md) · [Measurements](docs/perf-history.md#feravolt-windows-0121022--portrait-and-4-pipeline-2026-12-26) · [Background example](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/background.png)

## Measurements

These [measurements](docs/perf-history.md#muse-r17) span several builds and calibration profiles on a Xeon E5-1680 v3 and RX 6700 XT 12 GB. Muse throughput includes reasoning. Verify amounts and IDs against the original file, as long-context retrieval can select the wrong row. Wan timing includes encoding, decoding and interpolation.

| Model or pipeline | Workload | Result |
|---|---|---:|
| [Muse Glimmer 1.5 30B R3](docs/perf-history.md#muse-r17) | Atomic r17, 130,880 input tokens, seven replies | **30.54 tokens/s** at 256 tokens per block, **30.69** at 512. Correct amounts 5/7 on both. Exact copies 15/16 and 16/16 |
| Muse R3 + INT4 mmproj | First reply about a 512 × 512 icon, CPU vision | **15.829 s** |
| Multilingual E5 Small R1 | Single embedding via daemon, CPU | **6.14 ms** |
| Laya multilingual R1 | Russian routing request over local HTTP, CPU | **55.36 ms** |
| TinyASR INT4 | Synthetic Russian command, 46,065 samples, 7 paired runs during compilation | **62.223 → 60.618 ms** |
| Tiny Vanya F1 | 2.325 s Russian weather question, warm CPU worker, median of 5 | **60.14 ms** |
| [Juggernaut Turbo V2 · GaterV3 and ClearReality](docs/perf-history.md#juggernaut-r18) | 1152 × 1728 → 4608 × 6912, two warm post-processing runs | **1.69 + 1.11 s** |
| Wan 2.2 TI2V 5B + UMT5 XXL + Wan VAE + RIFE | Photo → 3 s MP4, calibration run | **79.062 s** |
| ACE-Step 1.5 Turbo Q8 | 5 min instrumental, calibration run | **112.902 s** |
| RIFE 4.6 | 13 → 25 frames, 720p PNG, including startup and file I/O | **3.973 s** |
| Stable Audio 3 Small SFX | 2 s sound effect | **2.30 s** |

**DirectML components.** Median of five warm calls with synthetic tensors. Each row covers a single crop, tile or strip.

| Model | Input | Time |
|---|---|---:|
| YuNet | 640 × 640 | 3.183 ms |
| GPEN BFR 512 | 512 × 512 | 72.419 ms |
| SFace | 112 × 112 | 2.398 ms |
| GaterV3 Restore | 496 × 496 | 133.776 ms |
| ClearReality V1 4× | 432 × 432 | 36.156 ms |
| MODNet | 512 × 512 | 24.954 ms |
| Wav2Lip | 96 × 96 + mel 80 × 16 | 4.374 ms |
| LightVAE Pro · start | 1 × 48 × 1 × 30 × 24 | 246.588 ms |

**Free Kilo models.** [Artificial Analysis](https://artificialanalysis.ai/leaderboards/models) scores from the [build snapshot](apps/desktop/src/atomic/kilo-models.json). HLE is a separate test. Only compare scores within the same column.

| Model | Intelligence Index | HLE |
|---|---:|---:|
| Solar Mini 4.5 | 22.76 | — |
| Beam 1.0 | 15.40 | 34.66% |
| Nemotron 3 Ultra 550B A55B | — | 28.41% |
| Nemotron 3.5 Lightning | — | 10.57% |
| Nemotron 3 Nano Omni 30B A3B Reasoning | — | 4.82% |

[DirectML conditions](docs/perf-history.md#media-onnx) · [Vision and CPU helpers](docs/perf-history.md#helpers-r12) · [Voice](docs/perf-history.md#local-voice-and-vision) · [Calibration profiles](https://huggingface.co/FeraVolt/Nekko-RX6700XT-Calibration)

“Uncensored” describes the selected local fine-tune. Model behaviour varies. Sandbox and tool approvals still apply. GPT describes the chat experience. No OpenAI weights are bundled. Check each model’s licence before use or redistribution.

## License

MIT (c) [Nekko Labs](https://nekkolabs.com). Contributions welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

The MIT license covers the code, not our names and marks. Nekko Agent, Nekko Labs, the cat logo, the app icon and Nekko the mascot are trademarks of Nekko Labs: you may use them to write about Nekko Agent (logos in the [brand and press kit](https://nekkoagent.com/docs/brand)), and a fork you share needs its own name and icon. See [TRADEMARKS.md](TRADEMARKS.md).
