---
title: "FeraVolt Windows swarm and free Kilo roster"
area: agents
---

# FeraVolt Windows swarm

The Windows composer has a single swarm button. Pick the main model separately. Cloud rows display a model name and either the index or an explicitly labelled HLE percentage. Local rows show the five roles. The worker list remains collapsed until opened. Stop is available while routing and waiting for participants.

## Free roster during a daily provider limit

During a Windows release refresh, prefer five free candidates with AA results and verified text replies. When only four respond, retain a fifth entry only if its ID and AA model still match the previous roster, it still qualifies in the live catalogue and the probe explicitly reports the daily cap. Preserve AA ranking and log the missing live reply. Never accept empty output or a generic service error as a successful check. Do not send chat data to probe a candidate.

## Per-reply memory and local voice

Show a collapsed memory marker on the specific assistant reply only when the local review reports recalled, added or revised notes. Look up both chat and answer IDs in the active profile and scope. Move enable, delete and clear controls to Memory. Never include personal note text in the swarm's cloud rules. Keep private, remote, imported and child sessions excluded. Test profile isolation, reload and clearing. Earlier version notes below describe historical behavior.

Preload TinyASR and Kokoro on CPU without opening a microphone. Use a private pipe. Only an allowed online service can retry a failed local dictation in Auto. Never invoke a second local recognizer. Explicit online mode skips local warmup. Tested with synthetic Russian and English recordings, pending physical microphone verification.

## Windows worker scheduling

Keep local Muse R3 responsive while other programs use the CPU. On Windows with automatic CPU offload, launch only the Glimmer worker at above-normal priority. Manual offload, the HTTP server and the standalone image encoder keep their usual priorities. Setting NEKKO_MUSE_PRIORITY=0 before starting Nekko restores normal scheduling. This changes no model files, sampling options, context size or network permissions. Check both launch modes and measure generation under load separately from long-context throughput.

## Selection

Pick up to five roles per plain-text question. The selected local Muse worker executes them sequentially. Explicit cloud mode runs selected free Kilo participants concurrently and shows a training-policy warning. The cloud peers receive the current question and any enabled generic advice, without attachments or raw local notes. Offline chats keep cloud participants unavailable. Keep successful replies when another participant fails.

The Windows local profile uses a concise bilingual [assistant prompt](../../crates/nekkod/src/local-assistant.txt) for local providers only. Project rules, user choices and tool restrictions remain effective. With the local server enabled, load Laya multilingual FP16 for classification and multilingual E5 small UINT8 for semantic retrieval on CPU when configured. Neither grants permissions. Keep semantic vectors within a session. Fall back to keyword retrieval on embedding failure. Keep personal notes out of the online swarm and respect disabled memory. The [smoke test](../../scripts/test-aio-cpu.py) checks a fresh profile, two cross-language matches, two classification requests and Muse inference.

The normal Windows build resolves one shared desktop and daemon roster from Kilo's zero-priced text endpoints. Prefer Artificial Analysis Intelligence Index in descending order. Use Humanity's Last Exam scores separately to fill vacancies where the index is unavailable. Exclude endpoints without either AA metric. Drop ambiguous score matches and require a text reply to a fixed public test prompt. Exclude failing entries, deduplicate by release and stop if fewer than five qualify. Pinned reproductions reuse the committed list without live selection. A build-time probe verifies availability at that moment only.

## Windows fork 0.12.1022

While the team works, the question is visible and the composer accepts new typing. Work and memory summaries are folded by default. Expand a role to see its result without the internal role instruction. Built-in slash commands offer searchable Russian aliases and English names. Keep edited user prompts and plugin definitions intact. Dictation uses TinyASR by default on Windows, the chat model answers and optional Kokoro reads the response.

## Windows fork 0.12.1024

The public Windows update honours an existing per-user artwork directory outside the installation. Keep private artwork out of public packages. In narrow Focus chats reserve the extra vertical space only when a companion is actually open. The Russian settings pages distinguish built-in local instructions from editable additions. Seed the bundled Ponytail skill once per profile and respect removal.

When the packaged local speech stack is ready, Talk can start without enabling dictation. Show available TinyASR, Kokoro voice choices, playback and FFmpeg separately from downloadable packs. Microphone consent and chat network restrictions still apply. The optional setup action opens Tailscale or starts installation through WinGet. Authentication and phone pairing require the owner. Live microphone and phone operation are unverified.

When enabled, the desktop launch password gates startup before the daemon and normal windows. Closing the prompt must exit. This does not encrypt stored data, lock an existing session or protect the API. Autostart of the Windows bundled loopback server populates a missing server key. A scoped key must work for its named model only, including the decision and embedding routes. A mismatching model or service is rejected. Replacing the server key invalidates derived keys. Keep secrets out of logs and releases.

When the app language is Russian, daily, weekly, monthly and yearly summaries use a Russian request, headings, local dates, progress and timing. Match the saved default template exactly before substituting a translated prompt for an old task. Display recognised stock requests as an expandable line. Leave stored transcripts, edited prompts, chat content and model identifiers unchanged. Keep the digest exclusions, clipping and no-tools instruction. The Russian settings check runs with `NEKKO_LAYOUT_SANDBOX=russian-settings-sandbox.cjs` and `node apps/desktop/scripts/layout-evidence-integration.cjs` in an isolated profile.

## Windows fork 0.12.1025

The seven free routes include INTELLECT-4 and Flint 1.1 as unranked fallbacks in 0.12.1022-feravolt.3. The diffusion build enables Opus in WebM. The chat video pipeline still returns MP4. See the [usage settings](monitors-budget-split-and-icons.md) for paid API limits.

## Windows fork 0.12.1028

Opening Agents must render the swarm controls with the selected chat provider already available. Keep a user's explicit participants and show cloud data sharing before use. Apply the shared core instructions to local and Kilo consultations along with each role. Route limits and outages can change between builds. In the isolated desktop check the panel opens and sorts the seven routes. A live arithmetic check covered two Swift roles and seven concurrent Kilo routes. It does not establish the quality of their analysis.

## Windows fork on Nekko 0.12.1020

Reuse matching Swift context in the local worker across short alternating chats. Allow ten conversation slots starting at 512 tokens within the automatic RAM budget and a 768 MiB shared prefix cache. Keep the cache in memory only. The seven free cloud routes still require user selection. The refresh checks a synthetic prompt without transmitting local conversations. Roster availability is only established at probe time.

## Windows local dispatch and upgrades

A new Windows profile discovers Muse Glimmer, preferring R3. Keep a manual model selection across restarts. The Atomic bundle must ship the HIP Glimmer worker, its isolated tokenizer and chat adapter and notices without model weights or credentials. Default Muse to 131072 context tokens with elastic Q8_0 KV, automatic DIO with mmap fallback and CPU vision, without a draft model. Switching to media releases the local chat worker.

The Windows RDNA2 profile processes short uncached continuations in compact projection tiles. Retain the existing arithmetic, mask padded positions and test the dispatch boundaries against decoded GGUF blocks. A locally calibrated Muse GGUF may share the vision projector with the reference model. Keep source weights, calibration state and generated GGUF files off the release channel. Compare quality on separate answers from the BF16 checkpoint and on independent Russian tasks. Report short generation and near-capacity retrieval separately. A faster decode alone does not establish quality or make a candidate the default.

The Windows launcher accepts a separate `IQ2_S-RU-RDNA2-R3.gguf` suffix for the BF16-derived attention-output calibration. A fresh profile prefers R3 over GSQ and R2 when available. R3 shares the CPU vision projector, has its own ID in chat and in the swarm, and must not replace a saved selection. On a 12 GiB card R3 uses 512-token prompt chunks and keeps the 131072 context and Q8_0 cache. Other Muse profiles retain 1024-token chunks. For Q8_0 global attention, compare optimized and generic addressing bit for bit, including chunk tails and near-capacity positions. The 96 Russian tasks are a regression test, not an intelligence ranking. Six 130880-token prompts with 192 output tokens reached 29.04 tokens/s on the RX 6700 XT. The 35 tokens/s target remains open.

The swarm starts off. Inside an enabled swarm automatic assignment uses the locally loaded Laya multilingual classifier to rank checked roles, with at most 4096 characters from the current question. Take the three highest ranked eligible participants or the whole checked set if smaller. Never expand the checked set or enable the cloud. Use all checked roles if Laya is unavailable or automatic assignment is disabled. When a participant fails, fill that slot from the remaining checked roles in Laya's order. Keep successful replies and identify any replacements inside their details. Keep the original slot count, report any unresolved errors in plain language and pass only actual answers to the main model.

On Windows, Kilo peers request low reasoning effort and up to 2048 tokens. A successful response without visible text gets one retry with 4096 tokens under the original deadline. Recheck chat privacy and provider availability first. Keep hidden reasoning out of both the streamed preview and the result. Do not retry the same provider request on HTTP errors or explicit stream failures. Respect cancellation and the existing privacy restrictions. The classifier never runs tools. A cloud-only session must skip local routing. The opt-in integration test covers both RU and EN. Actual throughput depends on hardware and prompt length.

## Windows model controls

List the installed local chat model independently of the active cloud selection. Preserve a pending local lookup across unrelated catalogue refreshes. Offer low, medium, high and extra high for bundled Muse, with extra high as the model default and sampling 1.0 / 0.95 / 64 (temperature, top_p, top_k). Offer low through high for the curated Kilo routes. Preserve provider sampling profiles and explicit user overrides. A gateway accepting the parameter does not guarantee the backend honors it.

For Muse expose automatic placement, GPU text inference or a per-layer CPU FFN group count. A legacy GPU layer count has no meaning here. Keep the active and next-load configurations distinct. Use Q8_0 by default and permit Q4_0 for global attention only. Do not advertise TurboQuant for Glimmer. Never activate cloud inference when changing these settings.

## Desktop composer

Fresh Windows profiles in the Atomic bundle start with Nord. Existing choices persist. A regular desktop chat groups the model and swarm controls in one row with attachments, chat mode, permissions, context and voice. Reserve two text lines with 20 px of vertical padding on each side in the single-row desktop composer. Wrapping to the second line should leave the controls in place. Use the native button fill, radius and shadow on the swarm and model controls to match the chat and permissions controls. Longer drafts grow to the existing scroll limit. Keep the panel layout available. On a new chat or in a thread, position menus outside the whole composer when space allows. A shorter screen may require scrolling inside the menu. Keep individual actions keyboard accessible, including when a short label replaces the full model name.

The local swarm shows the current worker. Cloud participants have names, ranks and role labels. Automatic routing shows “авто” on the trigger. The list count is the eligible pool. The activity view shows the actual participants. Opening a menu sends nothing to Kilo.

## Windows fork 0.12.1022-feravolt.4

The single-row composer includes video mode and also applies to the detached composer and wall window. Keep the two-line minimum, menu access and active model visible at 720 × 560 through 1120 × 700. Keep the transcript, still image controls and voice layouts intact. In a new local profile prefer the R3 GGUF in the model guide. Preserve an existing selection. Keep third-party projectors separate.

Before loading a model, sample local Windows GPU memory without creating a GPU context. At 1024 MiB occupied, halve R3 prompt chunks without changing the context limit or KV precision. TinyASR always runs on CPU regardless of GPU load. A failed Wan allocation retries the current segment in shorter parts, retaining the previous anchor, offset and total duration. Stop after a one-second allocation fails. These local decisions do not authorize a network request. Retry logic is tested with simulated errors. Full-length video under memory pressure remains unverified.

### Windows RU/EN calibration R1

The E5 retrieval and Laya decision endpoints accept mixed precision vocabulary tables under the original ONNX filenames. The tokenizers, API names and CPU placement stay unchanged.

The 8 GiB figure describes a calibration experiment for media on the RX 6700 XT. It does not apply to Swift or Muse calibration. Do not impose that budget at runtime, import benchmark settings into user presets or route requests online based on it. MOSS honors the saved offload option. Wan leaves the SD memory budget unset and keeps the independent LightVAE strips and temporal state. ACE-Step uses the Vulkan backend with the engine's own memory and decoder defaults.
