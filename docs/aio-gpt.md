# FeraVolt AIO · модели для Windows

Комплект FeraVolt для Windows x64. [Установщик и движки](https://github.com/feravolt/nekko-agent/releases/latest) рассчитаны на процессор с AVX2 и Radeon RX 6700 XT с 12 ГБ памяти. Устанавливайте только нужные группы. Движки входят в установщик. Веса скачиваются отдельно по Вашему выбору.

1. Создайте папку `C:\AI\MODELS`. Все пути ниже начинаются в ней.
2. Сверьте названия и папки с [перечнем 49 файлов и их SHA-256](aio-gpt.sha256). В каждой группе с поиском по маске оставьте один вариант модели. Для видео, звуков и музыки нужен [FFmpeg](https://ffmpeg.org/download.html) с libx264, AAC и libmp3lame в `C:\Windows\ffmpeg.exe`.
3. Перезапустите приложение. Проверьте нужную команду из [руководства](feravolt.md). Каталог доступен в мастере и в настройках моделей под заголовком «Движки».

Ссылки **на исходники** ведут к модели до локальной конвертации или к другой конфигурации весов. Простое переименование не меняет формат. Для полного совпадения нужны указанные файлы из готового комплекта. Отдельные авторы требуют авторизации, принятия условий или ограничивают коммерческое использование. Лицензия приложения не распространяется на веса.

## Калибровки R1 для RX 6700 XT

Лимит 8 ГиБ не применяется к Swift Qwen4 и Muse Glimmer. Для остальных моделей это целевой расход видеопамяти при последовательном запуске. Неко не резервирует память других приложений. При нехватке видеопамяти закройте другие программы с высокой нагрузкой на GPU.

[Профили и замеры](https://huggingface.co/FeraVolt/Nekko-RX6700XT-Calibration) · [Настройки медиа в JSON](https://huggingface.co/FeraVolt/Nekko-RX6700XT-Calibration/blob/89bf96281639ca174d3a0a16ad2bae1d55f3ec2c/rx6700xt.json). Настройки применяет код форка. JSON нужен для сверки. Калибровка весов касается R3, E5 и Laya. Для Swift и медиа используются исходные веса и настройки выполнения. Установщик .4 выпущен до появления профилей R1. В нём уже можно заменить E5 и Laya. Для остальных настроек нужны обновлённые файлы приложения.

## Muse Glimmer

Положите модель в `text\Muse-Glimmer-1.5`. Для чата достаточно первого файла. Для распознавания изображений добавьте в ту же папку проектор. Сохраните имена файлов.

- [Скачать Muse Glimmer 1.5 30B · FeraVolt R3 · GGUF, 12,20 ГиБ](https://huggingface.co/FeraVolt/Muse-Glimmer-1.5-30B-Uncensored-R3-RDNA2-GGUF/resolve/146307bba0be46487432812736ea77c9387ae1ff/Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2-R3.gguf?download=true)
- [Проектор INT4](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/resolve/916bf4e6737f6e99751310a7d4c569f21da516aa/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf)

[Карточка R3 на Hugging Face](https://huggingface.co/FeraVolt/Muse-Glimmer-1.5-30B-Uncensored-R3-RDNA2-GGUF) · [Как пересобрать из BF16](../scripts/muse/README.md) · [Сравнение R3, R2 и GSQ](perf-history.md#feravolt-windows-0121022-feravolt3--matched-muse-runs-and-the-128k-boundary-2026-12-28)

Контрольная сумма SHA-256 модели R3 — `75db1092cdb3903760ffafbef90bed16411c0f0fc0ce92e5517aa569d7f68906`. R3 — смешанная квантизация IQ2_S. Все 52 выходные матрицы внимания пересчитаны из исходных весов BF16 в Q6_K. Проектор распространяет автор исходной модели. Для Swift есть отдельный профиль экспертов. Веса E5 и Laya доступны в калибровке FeraVolt.

После перезапуска Неко выберет R3 для нового профиля. В существующем профиле откройте «Настройки → Основные → Новые чаты» и выберите «Muse Glimmer 1.5 · R3». Swift можно оставить рядом. Для R3 не нужны другие сборки Muse, исходники BF16 и черновая модель.

Atomic выбирает способ чтения автоматически. Для ручного выбора задайте `NEKKO_MUSE_LOAD_MODE` равной `dio` или `mmap`. Контекст растёт с 4096 до 131 072 токенов. Кеш Q8_0, один запрос за раз, зрение работает на ЦП.

## Swift-Qwen4

Папка `text/Swift-Qwen4`. Нужны обе части одной версии. Проектор работает на ЦП.

- [Профиль экспертов FeraVolt R1](https://huggingface.co/FeraVolt/Nekko-RX6700XT-Calibration/resolve/89bf96281639ca174d3a0a16ad2bae1d55f3ec2c/feravolt-ru-en-r1.prof) положите рядом с GGUF под именем `feravolt-ru-en-r1.prof`. Это статистика выбора экспертов на 12 синтетических запросах. Загрузчик R1 проверяет файл и создаёт рабочую копию в локальном кеше. Файл с исходными счётчиками остаётся неизменным. Не публикуйте рабочую копию.
- Swift Qwen4 35B A3B IQ3_S · [часть 1](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF/resolve/6e756eda6afacf513878395e435ba72364288f1d/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00001-of-00002.gguf) и [часть 2](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF/resolve/6e756eda6afacf513878395e435ba72364288f1d/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00002-of-00002.gguf).
- Зрение · [mmproj Q8](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/mmproj-Qwen4-35B-A3B-Q8_0.gguf).
- Для двух проходов Loop T2 сохраните [оба файла адаптера](https://huggingface.co/sliderforthewin/Looped-Qwen4-35B-A3B/tree/main/mlx/default_t2) в подпапку `default_t2`. Рядом с GGUF требуется `draft-vocab-cyrillic.bin`. Это локально подготовленный словарь. Его хеш есть в списке, отдельная ссылка на скачивание пока отсутствует.
- Для экспериментов с HybridSpec и DFlash 2 [веса](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2/resolve/162f0a55c9d0649a91eaf7d4514df15f6c5c95c8/model.safetensors) и [конфигурация](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2/resolve/162f0a55c9d0649a91eaf7d4514df15f6c5c95c8/config.json). Стандартный профиль MTP не требует отдельного пакета DFlash.

## E5 · Laya

Оба помощника работают на ЦП. При включённом автозапуске локального сервера Неко подготавливает их в фоне. Большие модели загружаются по запросу.

- В `embeddings/multilingual-e5-small` сохраните [калибровку E5 R1](https://huggingface.co/FeraVolt/Multilingual-E5-Small-RU-EN-Q8-ONNX/resolve/1618e0603313512f507fe0f045760286fb2952f1/model_int8.onnx) под именем `model_int8.onnx` и [tokenizer.json](https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx/tokenizer.json). Размер вектора равен 384.
- Сохраните [калибровку Laya R1](https://huggingface.co/FeraVolt/Laya-Multilingual-RU-EN-Q8-ONNX/resolve/3aa3ed0eba48fd0e3882f537293371998fec914b/model_fp16.onnx) в `decision/laya-multilingual` под именем `model_fp16.onnx`. Из [релиза Laya](https://github.com/nekko-labs/nekko-agent/releases/tag/decision-models-v1) скачайте четыре файла с префиксом `laya-multilingual.` в `decision/laya-multilingual`. Уберите префикс. Нужны `config.json`, `rl_agent_config.json`, `tokenizer_config.json` и `tokenizer.json`. См. [принятие решений](decision-models.md).

В R1 квантизована таблица токенов. Для частых токенов оставлены точные значения. Остальные слои E5 используют FP32, Laya — FP16. Названия файлов сохранены для совместимости. Закройте Неко перед заменой весов и запустите снова. Для пересборки возьмите оригинальные файлы в отдельной папке, включая [E5 UINT8](https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model_uint8.onnx) для сравнения и FP16 из релиза Laya. В папку результатов положите [E5 FP32](https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model.onnx) под именем `e5-source.onnx`. Запустите `python -B scripts/calibrate-helpers.py RESULTS ORIGINALS e5 laya` с NumPy, ONNX, ONNX Runtime и Tokenizers. Для повторного запуска нужна чистая папка результатов.

## MOSS

Для точной замены фона скачайте [MODNet FP32 для ONNX](https://huggingface.co/Xenova/modnet/resolve/fa2fa546052fba4c08921230a26cc69a333fca12/onnx/model.onnx) (Apache-2.0). Сохраните как `detailers/matting/modnet.onnx`. Приложите портрет, затем пейзаж. Напишите «Объедини фото. Человек с первого, фон со второго». Этот режим обходит диффузию, оставляет лицо и одежду с исходного снимка и подгоняет второй снимок под размеры первого. Если маску построить нельзя, приложение сообщит об этом.

Поместите [tokenizer.json](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT/resolve/main/tokenizer/tokenizer.json) в `images` рядом с GGUF. Сверьте хеш с манифестом.

Для портретов и фотографий есть необязательная пара LoRA. Возьмите [Realism Enhancer v1](https://civitai.com/models/3023438?modelVersionId=3433342) и [Ultra Real MOSS V3](https://civitai.com/models/2462105?modelVersionId=3478360). Сохраните файлы в `loras` под точными именами из [манифеста](aio-gpt.sha256). Карточки найдены по SHA-256. [Afterlight v1](https://civitai.com/models/3016917?modelVersionId=3424873) оставлен для сравнения, автоматически не включается. Проверьте условия использования каждой модели.

| Папка | Что искать | Источник |
| --- | --- | --- |
| `images` | MOSS Qizhen V4 8steps Q8_0 ACTCAL | [Оригинал V4 8steps](https://civitai.com/models/3013588?modelVersionId=3491407) |
| `text` | Qwen3.5 9B Heretic 2.1 MOSS TE Q8_0 ACTCAL | [Семейство MOSS](https://huggingface.co/OpenMOSS-Team/MOSS-Image-SFT) |
| `vae` | Flux2 VAE FP32 | [Исходник MOSS VAE](https://huggingface.co/realrebelai/MOSS-Image_GGUFs/tree/main) |
| `detailers/faces` | Три ONNX для поиска лиц, проверки сходства и восстановления | [YuNet 2023mar](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet), [SFace 2021dec](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface), [GPEN BFR 512](https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/gpen_bfr_512.onnx) |
| `detailers/restoration` | 1× GaterV3 Restore FP32 ONNX | [Phhofm](https://github.com/Phhofm/models/releases/tag/1xgaterv3_r_restore), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `upscalers` | ClearReality V1 Normal FP32 ONNX | [Kim2091](https://huggingface.co/Kim2091/ClearRealityV1) |

Обе версии ACTCAL и локальные экспорты ONNX сверяйте по хешам. Публичные ссылки на идентичные варианты ACTCAL не подтверждены. Для улучшения готовых фото требуются три последние строки.

## Wan 2.2

Для финальной обработки нужны также модели лиц, GaterV3 и ClearReality из раздела MOSS.

- `video` · [Wan 2.2 TI2V 5B Turbo GGUF](https://huggingface.co/hum-ma/Wan2.2-TI2V-5B-Turbo-GGUF/tree/main). В комплекте используется местная смешанная квантизация GSQ-RCO.
- `text` · [UMT5 XXL GGUF](https://huggingface.co/city96/umt5-xxl-encoder-gguf/tree/main). Смешанная квантизация из перечня отличается.
- `loras` · [DR34ML4Y TI2V 5B V1](https://civitai.com/models/1811313?modelVersionId=2099309), вес 1,0.
- `vae` · [Wan 2.2 VAE](https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/resolve/5df3a4a3ed0628002308022198249dbbbd045d09/split_files/vae/wan2.2_vae.safetensors) для входного изображения.
- `vae/lightvae-pro-stream-FP32-ONNX-original-2026-11-17` · [LightVAE Pro](https://huggingface.co/lightx2v/LightVAE/tree/4925ea978147b9de492d7a5fd4f9c6d1854ca1cc). Нужен локальный потоковый экспорт с файлами `start.onnx`, `step.onnx` и общей `weights.bin`. Исходная контрольная точка сама по себе не запускается.
- `detailers/interpolation` · [RIFE v4.6](https://github.com/nihui/rife-ncnn-vulkan/releases/tag/20221029). Сохраните файлы flownet.param и flownet.bin вместе в подпапке из перечня.
- `detailers/lipsync` · [Wav2Lip GAN 96](https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/wav2lip_gan_96.onnx) для синхронизации речи. Проверьте [ограничения автора](https://github.com/Rudrabha/Wav2Lip) до использования.

## ACE-Step 1.5 Turbo

- Для музыки до 5 минут и русского вокала достаточно [ACE-Step 1.5 Turbo Q8_0 для audio.cpp](https://huggingface.co/audio-cpp/audio.cpp-gguf/resolve/b0cc520b36ebcf0434a97184224a670677379895/ACE-Step1.5-GGUF/turbo/ace-step-1.5-turbo-q8_0.gguf). Положите файл в `music/ace-step-1.5/turbo`. Для автоматической проверки слов установите Whisper.

## Kokoro · Whisper · SA3

- Распознавание и проверка русского пения · [Whisper large v3 turbo Q8_0](https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q8_0.bin) в `audio/stt`.
- Чтение вслух и речь в видео · [исходные веса Kokoro RU](https://huggingface.co/zaakirio/kokoro-ru/tree/d649c57b239b18c4c384378127cbf01dba039bc1) в `audio/tts/kokoro-ru-v2`. Для голоса нужен также совместимый локальный комплект Python, голоса, конфигурация и проверяемый gateway.py. Он не распространяется вместе с весами. Не запускайте произвольные скрипты из архива модели.
- Эффекты · в `audio/sfx` нужны [SA3 Small SFX DiT](https://huggingface.co/thepatch/stable-audio-3-small-sfx-GGUF/resolve/fcbd756cde8f9cc4d0213433d868063593d6ca22/stable-audio-3-small-sfx-dit-0.5B-v1.0-Q8_0.gguf), [SAME](https://huggingface.co/thepatch/stable-audio-3-small-sfx-GGUF/resolve/fcbd756cde8f9cc4d0213433d868063593d6ca22/stable-audio-3-small-sfx-same-s-v1.0-Q8_0.gguf), [conditioner](https://huggingface.co/thepatch/stable-audio-3-small-sfx-GGUF/resolve/fcbd756cde8f9cc4d0213433d868063593d6ca22/stable-audio-3-small-sfx-conditioner-v1.0-F32.gguf), [T5Gemma encoder](https://huggingface.co/thepatch/t5gemma-b-b-ul2-GGUF/resolve/26caadf5cb1b6523370caff61f6a32337f46625e/t5gemma-b-b-ul2-encoder-0.3B-v1.0-F16.gguf) и [vocab](https://huggingface.co/thepatch/t5gemma-b-b-ul2-GGUF/resolve/26caadf5cb1b6523370caff61f6a32337f46625e/t5gemma-b-b-ul2-v1.0-vocab.gguf). Для DiT и SAME приведены исходники Q8 до локальной GSQ-RCO.

## Проверка комплекта

Из исходников этой версии с Python 3.11 или новее запустите `python -B scripts/check-aio.py`. Добавьте `--sha256` для проверки содержимого. Программа читает только перечисленные файлы на этом ПК. Пропуски необязательных моделей допустимы для частичной установки. Проверка не устанавливает программы и не проверяет окружение Kokoro.
