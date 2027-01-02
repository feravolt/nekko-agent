# FeraVolt AIO · Патчи / Patches

[Русский](../README.ru.md) · [English](../README.md) · [Сборка / Build](../docs/feravolt.md#сборка-и-проверка) · [Результаты / Measurements](../docs/perf-history.md#muse-r16)

В ветке `main` 30 патчей. Порядок задают файлы `series`. Для повторения опубликованной сборки откройте её тег. В [версии 0.12.1031-feravolt.1](https://github.com/feravolt/nekko-agent/tree/v0.12.1031-feravolt.1/patches) действовала предыдущая нумерация.

The four series on `main` contain 30 patches. Use the order in each `series` file. For a published build, use the series from the matching tag. The inventory includes optional features and build tools.

| Компонент / Component | База / Base | Серия / Series |
|---|---|---|
| Nekko Agent | [b9257b90e](https://github.com/nekko-labs/nekko-agent/commit/b9257b90e74f4c532cb07ed2a07c093c2a09edb0) | [4](series) |
| Atomic Engine | [3742a223c](https://github.com/AtomicBot-ai/atomic-engine/commit/3742a223cf4f7c395b17acf443d020e41f303ba5) | [16](atomic-engine/series) |
| stable-diffusion.cpp | [cf692c31b](https://github.com/leejet/stable-diffusion.cpp/commit/cf692c31b0e1b3a4c2a537c61260ba2ed516c0b7) | [6](stable-diffusion.cpp/series) |
| TinyASR | [1aeee8386](https://github.com/dkaraush/tinyasr/commit/1aeee83863b9fd795a8b994965d379735dfdab67) | [4](tinyasr/series) |

[stdio.patch](../vendor/agent-browser/stdio.patch) уже есть в исходной Неко. Это отдельный адаптер браузера. The upstream browser adapter is outside the four fork series.

## Nekko Agent

| Патч / Patch | Что меняет | Scope |
|---|---|---|
| [01](0001-russian.patch) | Русский интерфейс, размеры элементов, перевод и проверки | Russian UI, layout and localization tests |
| [02](0002-local-runtimes.patch) | Движки, выбор моделей, медиа, голос, защита запуска и API | Engines, model selection, media, speech, startup and API access |
| [03](0003-swarm-rsi-kilo.patch) | Kilo, рой, память RSI и интеграция с чатом | Kilo peers, swarm, RSI and chat integration |
| [04](0004-build-and-docs.patch) | Сборка, калибровка, тесты, документация и выпуск | Build, calibration, tests, docs and release tooling |

## Atomic Engine

[Профиль Muse R3](../apps/desktop/atomic/launch.py) использует Q8_0 для глобального и скользящего внимания, проектор INT4 на ЦП и окно до 131 072 токенов. Для глобального внимания доступен Q4_0. Muse работает без черновой модели. TurboQuant, MTP и HybridSpec относятся к совместимым конфигурациям Qwen4.

Muse R3 defaults to Q8_0 KV, INT4 CPU vision and no draft. Choosing Q4_0 changes only the global cache. Qwen4 features have separate compatibility requirements.

| Патч / Patch | Что меняет | Scope |
|---|---|---|
| [01](atomic-engine/0001-qwen4-windows-hip.patch) | HIP для Windows, проверка ограничений IQ4_NL | Qwen4 on gfx1031 and IQ4_NL compatibility checks |
| [02](atomic-engine/0002-qwen4-hybridspec.patch) | HybridSpec, кэш IQ3_S и эксперты на AVX2 | Qwen4 HybridSpec, IQ3_S caching and CPU experts |
| [03](atomic-engine/0003-qwen4-turboquant.patch) | TurboQuant-MSE для KV и проверка восстановления | Qwen4 packed KV and restore checks |
| [04](atomic-engine/0004-haswell-thinlto.patch) | ThinLTO для Haswell и потоковой передачи | Host optimizations and streaming extension |
| [05](atomic-engine/0005-muse-glimmer.patch) | Движок Glimmer, отдельный токенизатор и сервер Muse | Glimmer worker and isolated [Strata runtime](https://github.com/Niko1221/Strata/commit/464a7bde8c67caf98a65a971fa8bc9856720941c) |
| [06](atomic-engine/0006-rdna2-quant.patch) | Загрузка таблиц квантования и расчёт проекций на RDNA2 | RDNA2 codebooks, projections and prompt formats |
| [07](atomic-engine/0007-windows-gguf.patch) | Загрузка GGUF через mmap, когда DIO недоступен | Windows direct read fallback |
| [08](atomic-engine/0008-muse-rdna2.patch) | Обработка IQ2_S, IQ3_S, внимания Q8 и выбор top-k | Quantized kernels, Q8 attention and top-k |
| [09](atomic-engine/0009-muse-vision.patch) | Проектор на физических ядрах Haswell, переиспользование упакованных данных | AVX2 vision preprocessing and input reuse |
| [10](atomic-engine/0010-muse-prefill.patch) | Адаптивный размер блоков при обработке запроса | Short and partial prefill tiles |
| [11](atomic-engine/0011-muse-projections.patch) | Группировка проекций, раздельное чтение внимания, разметка KV по 2 МиБ | R3 projections and elastic KV mappings adapted from [Strata #11175](https://github.com/Niko1221/Strata/pull/11175) |
| [12](atomic-engine/0012-muse-history.patch) | Общий временный буфер, повторное использование истории и парные проекции IQ2_S | R16 scratch sharing, prefix reuse and paired projections |
| [13](atomic-engine/0013-gfx1031-lds.patch) | Раскладка данных в общей памяти для полных блоков Muse на RX 6700 XT | Stagger LDS planes on gfx1031 at 128 tokens for IQ2_S, IQ3_S and Q6_K |
| [14](atomic-engine/0014-muse-compact-history.patch) | Повторное использование истории Muse при правках чата в режиме с блоками по 256 токенов | Retain more Muse history for edits in the 256-token profile |
| [15](atomic-engine/0015-muse-vision-avx2.patch) | Транспонирование панелей BF16 и F16 до расширения на AVX2 | AVX2 panel packing for Muse vision, inspired by [Strata #13238](https://github.com/Niko1221/Strata/pull/13238) |
| [16](atomic-engine/0016-muse-scheduling.patch) | Приоритет процесса Muse R3 при высокой нагрузке на ЦП | Above-normal priority for the automatic Muse R3 worker on Windows |

## stable-diffusion.cpp

| Патч / Patch | Что меняет | Scope |
|---|---|---|
| [01](stable-diffusion.cpp/0001-moss-cache-dit.patch) | Кэширование промежуточных блоков MOSS между Fn и Bn | MOSS Cache-DiT boundaries |
| [02](stable-diffusion.cpp/0002-server-large-images.patch) | Разбор крупных изображений без переполнения стека | Large image arguments in sd-server |
| [04](stable-diffusion.cpp/0004-resize.patch) | Масштабирование за два прохода | Two-pass resize and row filtering |
| [05](stable-diffusion.cpp/0005-break-boundaries.patch) | Разбор BREAK на границах слов | BREAK token boundaries |
| [07](stable-diffusion.cpp/0007-unicode-break.patch) | BREAK внутри слов на разных языках | Unicode word handling |
| [09](stable-diffusion.cpp/0009-t5-prompts.patch) | Обработка многострочных запросов T5 и UMT5 за один проход | UTF-8 prompt normalization |

## TinyASR

| Патч / Patch | Что меняет | Scope |
|---|---|---|
| [01](tinyasr/0001-cache-filter-bank-and-reuse-vad-scratch.patch) | Повторное использование банка фильтров и буферов детектора речи | Cached filter bank and VAD scratch reuse |
| [02](tinyasr/0002-share-silero-scores-for-finished-clips.patch) | Повторное использование оценок Silero в пределах одной записи | Shared speech scores per completed clip |
| [03](tinyasr/0003-parallel-vad-features.patch) | Параллельный расчёт признаков речи с сохранением порядка состояний Silero | Parallel VAD features with ordered recurrent state |
| [04](tinyasr/0004-cache-tdt-prefix-state.patch) | Повторное использование состояния декодера для одинакового текста внутри одной реплики | Bounded per-utterance TDT prefix cache, inspired by [TinyASR #217](https://github.com/dkaraush/tinyasr/pull/217) |

## Проверка / Verification

```powershell
python -B patches/export.py --check
node --test apps/desktop/scripts/russian-copy.node-test.mjs
```

- Run in a full checkout with the two patched engines under `vendor/`. The export check compares committed application changes with the four topic diffs and replays the engine series where a local engine checkout exists. It checks TinyASR file order. [The TinyASR build](../scripts/build-tinyasr.py) applies all three patches to the pinned source and verifies the resulting tree.
- For a new base, review upstream commits and open PRs, drop changes that landed upstream and replay the remaining engine patches with `git am --keep-cr`. Update the pins, tree checks and [archive names](../scripts/archive-gfx1031.py). Keep the required licences. Run the [CPU SD check](../scripts/test-sd-cpu.py), [Muse test](../scripts/test-muse.py) and [Windows checks](../docs/feravolt.md#сборка-и-проверка).
- Commit application edits first. Run `python -B patches/export.py --write`, inspect the regenerated files, commit them and run `--check`. Use `-Pinned` only in a clean checkout of an existing release tag. New builds refresh the Kilo roster.
