<div align="center">

<img src="docs/brand/feravolt.svg" width="88" alt="FeraVolt">

# FeraVolt AIO

**All-in-one GPT agent for Windows · Local uncensored models and optional free online services**

Code, files, voice, images, video and music in one chat.<br>
Radeon RX 6700 XT · English and Russian · Based on [Nekko Agent](https://github.com/nekko-labs/nekko-agent)

[**Download Windows x64**](https://github.com/feravolt/nekko-agent/releases/latest) · [**Muse R3**](https://huggingface.co/FeraVolt/Muse-Glimmer-1.5-30B-Uncensored-R3-RDNA2-GGUF) · [**All models**](docs/aio-gpt.md) · [**Что добавлено**](#что-добавлено-в-форке) · [**Руководство**](docs/feravolt.md) · [Checksums](https://github.com/feravolt/nekko-agent/releases/latest/download/SHA256SUMS.txt)

</div>

**Неко объединяет чат, работу с кодом и файлами, голос и медиастудию.** Основной сценарий — локальные модели без цензуры. Для нового профиля рекомендуем **Muse Glimmer R3**. В том же чате можно выбрать одну из пяти бесплатных моделей Kilo или собрать рой. Для медиа доступны локальный режим, онлайн и автоматическое переключение при ошибке. Внешние сервисы получают запрос и необходимые вложения. У них бывают очереди и лимиты. Для работы без отправки данных выберите «Только локально».

**Режимы Muse R3.** В [настройках чата](docs/feravolt.md#параметры-чата) можно выбрать глубину рассуждений и распределение вычислений. На коротких запросах с окном 128K режим «Авто» дал 33,55 токена/с, только GPU — 33,62, гибрид с двумя группами FFN на ЦП — 11,50. Для этой конфигурации оставили «Авто» и кэш Q8_0. [Условия проверки](docs/perf-history.md#feravolt-windows-0121023-feravolt1--muse-r3-2026-12-29).

**Анализ изображений на CPU.** В Atomic r9 проектор Muse обработал значок 512×512 за 9,76 с вместо 13,30 с, а фон 640×400 за 8,43 с вместо 11,64 с. Медианы трёх запусков на Xeon E5-1680 v3 без кэша. Выходные данные совпали побитово на обеих картинках. [Условия и результаты](docs/perf-history.md#muse-vision-r9)

## Muse on RX 6700 XT

Text generation benchmark on Atomic Engine r8 · Xeon E5-1680 v3 · 12 GiB VRAM · 131,072-token context · Q8_0 KV · no speculative decoding

| Muse Glimmer 1.5 30B | Short reply, tokens/s | ~130K input, tokens/s | First prefill, s | Russian checks |
|---|---:|---:|---:|---:|
| **FeraVolt R3** | **33.38** | **29.02** | 499.55 | **92/96** |
| FeraVolt R2 | 34.97 | 30.24 | 498.00 | 91/96 |
| GSQ IQ2_S | 32.57 | 28.24 | 491.58 | 92/96 |

Six streamed replies per run, including reasoning. All three retrieved five of six totals in the long document. R3 keeps 52 attention output matrices in Q6_K. It matched GSQ on these checks and was faster at generation. R2 decoded faster than both. At 130,880 input tokens and 192 output tokens R3 reached 29.04 tokens/s in a separate run. [Measurements and conditions](docs/perf-history.md#feravolt-windows-0121022-feravolt3--matched-muse-runs-and-the-128k-boundary-2026-12-28) · [Reproduce the tests](scripts/muse/README.md)

**Переход со старой нумерации.** Если у Вас версия без суффикса, например 0.12.1028, один раз запустите [установщик форка](https://github.com/feravolt/nekko-agent/releases/latest) поверх текущей версии. Дальше обновления приходят из этого репозитория. В `0.12.1022-feravolt.4` число `0.12.1022` соответствует тегу Неко, а `4` — номер сборки форка. [Подробнее](docs/feravolt.md#версии-и-обновления).

## From a photo to a film

Start in a regular chat. Attach a portrait, ask for a red scarf, then combine the original portrait with a second photo of flowers. Ask the last result to move. Each output stays in the conversation.

| Original | “Make the scarf red” | Second input | “Let her hold the vase” |
|:--:|:--:|:--:|:--:|
| ![Original](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/portrait.png) | ![Edited image](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/edit.png) | ![Sunflowers](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/flowers.png) | ![New scene](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/combine.png) |

[Watch the local MP4](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/animate.mp4) · [Test conditions and limitations](docs/feravolt.md) · [Measurements](docs/perf-history.md#feravolt-windows-0121022--portrait-and-4-pipeline-2026-12-26)

For small edits Muse estimates the area to redraw. The compositor restores the original pixels outside a feathered boundary. For a new scene the first image anchors the composition and up to three more inform the description. Large changes in pose, faces or lettering can still drift. [See a direct portrait composite](https://github.com/feravolt/nekko-agent/releases/download/v0.12.1022/background.png). The examples above use synthetic inputs. To keep a portrait and use the other image directly, ask “Человек с первого фото, фон со второго” or “Use the second photo as background”.

## Что добавлено в форке

В основе — [Nekko Agent](https://github.com/nekko-labs/nekko-agent) с чатом, рабочими папками, инструментами, MCP, навыками и подтверждением действий. Ниже перечислены изменения FeraVolt для Windows. Для запуска нужны [веса моделей](docs/aio-gpt.md). Их можно устанавливать по мере необходимости.

### Чат, агенты и память

| Возможность | Что изменилось |
|---|---|
| Русский интерфейс | Русский по умолчанию, переключение на английский. Переведены меню, подсказки, статусы, настройки, сводки и шаблоны запросов. В «Итогах» доступны сводки за день, неделю, месяц и год с русскими датами и свёрнутым запросом. В меню навыков работают пары команд вроде `/план` и `/plan`. |
| Правила | В **Настройки → Агенты → Ваши инструкции** можно изменить и восстановить [основные правила](crates/nekkod/src/local-assistant.txt), добавить свои пожелания, настроить [шаблон запроса](crates/nekkod/src/local-wrapper.txt) и посмотреть три размера системной инструкции. Навык Ponytail помогает ограничить правки задачей и проверить результат. |
| Чат | Вложения, режим, доступ, рой, модель, контекст и голос собраны в одной строке. Меню открываются за пределами поля ввода. Тема нового профиля — Nord. |
| Основная модель | В **Настройки → Основные → Новые чаты** доступны Muse и пять бесплатных моделей Kilo. Модель можно сменить и в текущем чате. У Kilo есть [профили генерации](apps/desktop/src/atomic/kilo-sampling.json). При первом запуске с установленной Muse она становится основной. Неко сохраняет ручной выбор при обновлении. Генератор изображений MOSS остаётся в каталоге сервера. |
| Рейтинг Kilo | Перед новой сборкой [скрипт](scripts/refresh-kilo.py) проверяет доступность моделей. Сначала идут модели с оценкой Artificial Analysis Intelligence Index, затем с результатом HLE. Модели без подтверждённых оценок исключены. [Текущий состав](apps/desktop/src/atomic/kilo-models.json) закреплён в Git. |
| Рой | После включения роя локальная Laya выбирает до трёх отмеченных участников. Чтобы задействовать всех отмеченных, отключите автовыбор. На один запрос можно выбрать до пяти ролей — аналитика, исполнителя, рецензента, исследователя и тестировщика. Локальная модель выполняет их по очереди на ПК, Kilo — параллельно в облаке. Можно выбрать участников, видеть ход работы, раскрыть ответы и остановить опрос. Основная модель может работать самостоятельно. |
| Память RSI | У ответа появляется короткая отметка «Вспомнила», «Запомнила» или «Уточнила». Нажмите её для просмотра. Управление заметками находится в разделе «Память». Из памяти участникам Kilo доступны лишь общие правила из фиксированного списка. Текст запроса получает провайдер. |
| Решения | [Laya R1](docs/aio-gpt.md#e5--laya) на процессоре классифицирует запросы на русском и английском через инструмент `decide` и API `/v1/decisions`. Подтверждение действий остаётся за пользователем. |

**Проверено на Xeon E5-1680 v3 и RX 6700 XT.** На короткой русской записи предварительно загруженный Whisper распознал фразу за 0,244 с. Kokoro подготовил первый звук целой тестовой реплики за 0,636 с после фоновой загрузки. [Условия, ограничения и замеры AVX2](docs/perf-history.md#local-voice-and-vision).

### Медиа и голос прямо в чате

| Возможность | Что изменилось |
|---|---|
| Работа с запросами | Запрос сразу попадает в историю, результат открывается в чате. [Навыки](skills) помогают уточнить описание кадра, движения и звука. Можно прикрепить исходник или продолжить работу с предыдущим результатом. |
| Фото | MOSS Qizhen V4 Q8, 8 шагов, 736 × 1104, Cache-DiT и пара LoRA для фотореализма. Поддерживаются генерация, правка по описанию, перенос деталей с нескольких фото и улучшение готового снимка. |
| Сохранение деталей | Для локальных правок Muse помогает выбрать область перерисовки. Вне границы маски возвращаются исходные пиксели. MODNet позволяет перенести человека на фон со второго снимка без перерисовки лица. При полной смене сцены сходство может снизиться. |
| Восстановление и увеличение | YuNet находит лица, GPEN обрабатывает до двух, SFace проверяет сходство. Затем идут GaterV3 Restore 1× и ClearReality 4×. Для новых фото в чате увеличение включено, его можно отменить словами «без увеличения». |
| Видео | Wan 2.2 TI2V 5B Turbo создаёт MP4 по тексту или фото. UMT5 XXL, LoRA DR34ML4Y, Cache-DiT, полный Wan VAE на входе, LightVAE Pro на выходе. Повышение разрешения с 480p до 720p, восстановление деталей и промежуточные кадры RIFE. До минуты по частям. |
| Звук | ACE-Step 1.5 Turbo Q8 создаёт музыку до пяти минут. Доступны инструментальные треки и песни, качество русского вокала меняется от запуска к запуску. SA3 Small SFX создаёт эффекты длительностью до 20 секунд. К видео можно добавить музыку, эффекты, речь и синхронизацию губ через Wav2Lip. |
| Голос | Whisper Large v3 Turbo Q8 распознаёт речь, выбранная модель отвечает, Kokoro RU v2 читает ответ. Есть диктовка, выбор голоса, прослушивание примера и чтение сообщений вслух. [Скрипт подключения](scripts/connect-voice-packs.ps1) переносит уже загруженные дополнительные пакеты Kokoro, Transcribe, FFmpeg и OpenVoice в папку моделей. |
| Библиотека | Сгенерированные снимки обычных локальных чатов видны в разделе «Изображения». Запись можно скрыть и вернуть. Для файлов на диске отдельно доступно перемещение в корзину Windows. |
| Один режим для всех медиа | В **Настройки → Основные → Медиа и голос** выберите «Только на ПК», «Авто» с отправкой в сеть при ошибке или «Только онлайн». По умолчанию обработка локальная. Режим охватывает диктовку, озвучку, эффекты, музыку, генерацию, правку и улучшение фото, а также видео. Для онлайн-обработки можно выбрать [публичные сервисы без регистрации](docs/feravolt.md#медиа-и-голос). Есть [варианты без ZeroGPU](docs/feravolt.md#сервисы-без-zerogpu) для инструментальной музыки, правки фото и движения камеры по снимку. Очереди и лимиты зависят от сервиса. |

### Движки, установка и доступ

| Возможность | Что изменилось |
|---|---|
| Текст и зрение | Новый профиль выбирает [Muse Glimmer 1.5 30B](docs/aio-gpt.md#muse-glimmer). При наличии [калибровки R3](scripts/muse/README.md) приоритет у неё. [Atomic Engine](patches/atomic-engine) использует контекст 128К, кэш Q8_0 и зрение на ЦП, без MTP и DFlash. На RX 6700 XT при заполнении всех 131 072 позиций R3 выдала 29,04 токена/с. На 96 русских заданиях у R3 и GSQ по 92 верных ответа, у R2 — 91. [Сравнение на одном движке](docs/perf-history.md). |
| Видеопамять | Atomic и [stable-diffusion.cpp](patches/stable-diffusion.cpp) входят в установщик. Тяжёлые задачи по очереди используют видеокарту, освобождая память при переключении. E5 и Laya могут запускаться вместе с приложением на процессоре. |
| Доступ | Можно установить пароль на запуск приложения и выпустить ключ API для конкретной локальной модели. Пароль не шифрует данные на диске. В установщике доступна установка Tailscale через WinGet для подключения с телефона. |
| Установка и обновления | Ссылки на модели в мастере и настройках, [проверка файлов](scripts/check-aio.py), обновления из [релизов форка](https://github.com/feravolt/nekko-agent/releases) с исходниками движков, сборками и контрольными суммами SHA-256. [Личное оформление](docs/feravolt.md#личная-сборка-windows) сохраняется при обновлении на этом ПК. |
| Сборка | Windows x64, Haswell AVX2, Rust O3 и полная LTO, C/C++ с ThinLTO, ROCm/HIP gfx1031. [Патчи трёх проектов](patches/README.md) отделены от исходных ревизий. Доступны [инструкция по сборке](docs/feravolt.md#сборка-и-проверка) и [замеры](docs/perf-history.md). |

**Конфиденциальность.** Облачная модель может получить историю чата, вложения и общие правила. Онлайн-сервисы медиа получают данные для выбранной задачи. Не добавляйте пароли и ключи в инструкции. Для работы без отправки данных выберите локальный чат и режим медиа «Только на ПК».

## What runs locally

Large GPU jobs share the Radeon. The model files live under `C:\AI\MODELS` and are installed separately. Use [the model catalogue](docs/aio-gpt.md) to set up each feature.

| When | Model | Job |
|---|---|---|
| On startup, when configured | Multilingual E5 Small R1 · CPU | Creates embeddings for relevant RSI notes. Keyword search remains available. |
| On startup, called on demand | Laya multilingual R1 · CPU | Classifies Russian and English input for the `decide` tool and `/v1/decisions`. Approval choices stay with the user. |
| Chat and vision | Muse Glimmer 1.5 30B, preferring R3 if installed. On an RX 6700 XT, R3 reached 29.04 tokens/s at the 128K boundary with CPU vision and no draft model. | Answers, runs tools, reads images, plans media prompts and reviews local memory. The local swarm reuses the selected worker. Kilo uses online providers. |
| Dictation and voice chat | Whisper Large v3 Turbo Q8 · whisper.cpp HIP | Transcribes microphone input on the CPU when GPU memory is tight. The selected chat model writes the answer. |
| Voice chat, read aloud and narration | Kokoro RU v2 · ONNX | Speaks Russian and English text locally. |
| Image generation and editing | MOSS Qizhen V4 8-step Q8, Qwen text encoder, Flux2 VAE | Makes pictures, edits a source frame and uses Muse for multi-image prompts. |
| Photo finishing | YuNet, GPEN BFR 512, SFace, GaterV3, ClearReality V1 | Checks up to two eligible faces, restores details and enlarges new chat photos 4×. Say “no upscale” or “без увеличения” for 1×. |
| Portrait backgrounds | MODNet FP32 · ONNX | Separates hair, clothes and skin. Attach a portrait and a background, then say “Объедини фото. Человек с первого, фон со второго”. This path skips diffusion. |
| Video | Wan 2.2 TI2V 5B Turbo, UMT5 XXL, DR34ML4Y, Wan VAE, LightVAE Pro | Animates the initial photo or starts from text. RIFE 4.6 interpolates frames, Wav2Lip animates speech when requested. |
| Music and sound | ACE-Step 1.5 Turbo Q8, Stable Audio 3 Small SFX | Creates songs, instrumentals and effects, separately or as a soundtrack. |

Generated photos appear under **Library → Images** in the current profile. The gallery references the original chats, skips private and remote conversations and keeps generated entries out of file sync. Click to preview and save a copy. The slash menu accepts both `/план` and `/plan` in Russian.

## Run it locally

1. **Install** the [latest release](https://github.com/feravolt/nekko-agent/releases/latest). The unsigned Windows installer includes both engines. Check the SHA-256 before running it. The historical `NekkoAgent` filenames are kept for existing updates.
2. **Choose your weights** in the [model guide](docs/aio-gpt.md). Place them under `C:\AI\MODELS`. Start with Muse R3 and the optional INT4 vision projector. Models and adapters are separate downloads. Some exact local conversions have checksums and source links only.
3. **Restart** and choose **Только локально** for offline work. A fresh profile prefers Muse R3 when installed. Existing model choices are kept. E5 and Laya start on the CPU when installed and enabled. Large GPU models load on demand and take turns.
4. **Try a prompt** in Russian or English. “Замени фон на фото”, “Оживи фото на 3 секунды”, “Напиши песню на русском”, “Generate a sound effect of rain on glass”. Use the microphone for speech or read an answer aloud.

Tested configuration is Windows x64, Haswell with AVX2, 64 GB RAM and Radeon RX 6700 XT 12 GB (gfx1031). Other GPUs and CPUs need their own builds and testing. The [upstream downloads](https://github.com/nekko-labs/nekko-agent/releases) cover other platforms.

## What this fork adds

Nekko provides the chat, workspace tools, approvals, skills, MCP, local server and optional cloud providers. These are the changes in the FeraVolt Windows profile.

| Area | FeraVolt additions |
|---|---|
| Agent | Russian defaults, editable [shared rules](crates/nekkod/src/local-assistant.txt), [E5 memory retrieval and Laya decisions](docs/aio-gpt.md#e5--laya) on CPU |
| Text and vision | [Atomic Engine](patches/atomic-engine) with Muse Glimmer R3, CPU vision and 128K context. AVX2 on Haswell, INT4 projector in RAM. |
| Photo | [stable-diffusion.cpp](patches/stable-diffusion.cpp) with MOSS Qizhen, Cache-DiT, paired portrait LoRAs, YuNet, GPEN, SFace, GaterV3 and 4× ClearReality |
| Video | Wan 2.2 TI2V 5B Turbo with DR34ML4Y, full VAE input, LightVAE Pro output, RIFE, 480p to 720p, optional audio and lip sync. Longer clips use segments, up to 60 seconds. |
| Audio | ACE-Step Turbo Q8 music up to five minutes, SA3 effects, Whisper input and Kokoro speech. Russian singing can still vary. |
| Collaboration | Local RSI memory, optional Kilo swarm with up to three automatically selected participants from five free routes (AA index first, HLE separately, subject to provider quotas), and automatic local [prompt guidance](skills) for photo, motion and sound |
| Desktop | Optional launch password, per-model API keys, local RU/EN speech controls, built-in Russian agent instructions, Ponytail and an optional Tailscale setup link |
| Build | Rust O3 and full LTO, Haswell C/C++ with ThinLTO, ROCm/HIP gfx1031 for Atomic and SD. [Measurements](docs/perf-history.md) separate speed improvements from quality tradeoffs. |

**Choose your chat model.** In Settings → General → New chats, pick Muse or any of five free Kilo models. The picker keeps the build-time order by Intelligence Index, then HLE. The swarm is optional. Chat and swarm share [model-specific sampling profiles](docs/feravolt.md#основная-модель). Settings → Agents → Your instructions lets you edit or reset the shared rules. Cloud providers can receive these rules and chat context and may use them for training.

**Media routing.** In Settings → General → Media and voice, opt in to public services for eight media tasks. One selector sets all eight tasks to local only (default), local with automatic online fallback, or online only. [Providers, quotas and tested limits](docs/feravolt.md#медиа-и-голос). Online mode sends prompts, speech or attached pictures to third parties. It does not switch back to local inference. [Alternatives without ZeroGPU](docs/feravolt.md#сервисы-без-zerogpu) include instrumental composition, photo editing, background replacement and camera moves on a still photo. Public servers still have queues and limits.

**Privacy and scope.** Full local operation is possible after setup. Cloud models, the online swarm and sync can transmit content when enabled. “Uncensored” refers to the selected local Muse fine-tune. Model behaviour varies. Approval prompts and sandbox restrictions remain in force. GPT describes the chat experience. No OpenAI weights are included. Check each model's licence before use or redistribution.

## Follow upstream

[Patch series and pinned bases](patches/README.md) · [Windows build](scripts/build-gfx1031.ps1) · [Engine sources and binaries](https://github.com/feravolt/nekko-agent/releases/latest) · [Verify your models](scripts/check-aio.py)

The [original project's instructions](https://github.com/nekko-labs/nekko-agent/blob/main/README.md) cover its cross-platform builds. Use this fork’s Windows instructions to reproduce the Radeon package.

## License

MIT (c) [Nekko Labs](https://nekkolabs.com). Contributions welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

The MIT license covers the code, not our names and marks. Nekko Agent, Nekko Labs, the cat logo, the app icon and Nekko the mascot are trademarks of Nekko Labs: you may use them to write about Nekko Agent (logos in the [brand and press kit](https://nekkoagent.com/docs/brand)), and a fork you share needs its own name and icon. See [TRADEMARKS.md](TRADEMARKS.md).
