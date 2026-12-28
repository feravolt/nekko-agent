# FeraVolt AIO · модели для Windows

Комплект FeraVolt для Windows x64, версия 0.12.1021. [Установщик и движки](https://github.com/feravolt/nekko-agent/releases/tag/v0.12.1021) рассчитаны на процессор с AVX2 и Radeon RX 6700 XT с 12 ГБ памяти. Устанавливайте только нужные группы. Движки входят в установщик. Веса скачиваются отдельно по Вашему выбору.

1. Создайте папку `C:\AI\MODELS`. Все пути ниже начинаются в ней.
2. Сверьте названия и папки с [перечнем 48 файлов и их SHA-256](aio-gpt.sha256). В каждой группе с поиском по маске оставьте один вариант модели. Для видео, звуков и музыки нужен [FFmpeg](https://ffmpeg.org/download.html) с libx264, AAC и libmp3lame в `C:\Windows\ffmpeg.exe`.
3. Перезапустите приложение. Проверьте нужную команду из [руководства](feravolt.md). Каталог доступен в мастере и в настройках моделей под заголовком «Движки».

Ссылки **на исходники** ведут к модели до локальной конвертации или к другой конфигурации весов. Простое переименование не меняет формат. Для полного совпадения нужны указанные файлы из готового комплекта. Отдельные авторы требуют авторизации, принятия условий или ограничивают коммерческое использование. Лицензия приложения не распространяется на веса.

## Muse Glimmer

Для новых чатов установите два файла в `text\Muse-Glimmer-1.5`. Первый содержит модель, второй позволяет ей читать изображения. Сохраните имена файлов. Неко найдёт папку при запуске. Выбранная ранее модель сохранится. Для смены откройте «Настройки → Основные → Новые чаты».

- [Muse Glimmer 1.5 30B · GSQ-RCO IQ2_S](https://huggingface.co/Abiray/Muse-Glimmer-1.5-30B-GSQ-RCO-Uncensored-abliterated-GGUF/resolve/3de5cb57d6fb522daac554b738b898a65dd9864f/Muse-Glimmer-1.5-30B-Uncensored-GSQ-RCO-IQ2_S.gguf)
- [Проектор INT4](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/resolve/916bf4e6737f6e99751310a7d4c569f21da516aa/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf)

Atomic сначала пробует прямое чтение (DIO). Если оно недоступно, движок открывает файл через mmap. Для ручного выбора задайте переменную `NEKKO_MUSE_LOAD_MODE` со значением `dio` или `mmap` перед запуском. Контекст растёт с 4096 до 131 072 токенов. Кэш Q8_0, один запрос за раз, зрение работает на ЦП. Черновая модель не нужна. Swift остаётся доступной, если установлены её файлы.

### Muse Glimmer 1.5 · RU RDNA2

Для [калибровки R3](../scripts/muse/README.md) используйте отдельное имя `Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2-R3.gguf`. Если в новом профиле доступны несколько вариантов Muse, Неко выбирает R3. Добавление R3 сохранит ранее выбранную модель. Для запуска используется Atomic.

Чтобы добавить свой вариант, [соберите R2 из BF16](../scripts/muse/README.md) и положите `Muse-Glimmer-1.5-30B-Uncensored-IQ2_S-RU-RDNA2.gguf` рядом с тем же проектором в `C:\AI\MODELS\text\Muse-Glimmer-1.5`. В чате выберите «Muse Glimmer 1.5 · RU RDNA2». Сохраните выбор в настройках модели по умолчанию, если хотите использовать его для новых чатов. Исходный GSQ и Swift можно оставить рядом. Новый профиль при наличии обоих вариантов Muse начинает с GSQ. Ни один GGUF не входит в установщик.

## Swift-Qwen4

Папка `text/Swift-Qwen4`. Нужны обе части одной версии. Проектор работает на ЦП.

- Swift Qwen4 35B A3B IQ3_S · [часть 1](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF/resolve/6e756eda6afacf513878395e435ba72364288f1d/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00001-of-00002.gguf) и [часть 2](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF/resolve/6e756eda6afacf513878395e435ba72364288f1d/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S-00002-of-00002.gguf).
- Зрение · [mmproj Q8](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/resolve/3491e7cd686ae33d406931faf76db98fc6cb9c06/mmproj-Qwen4-35B-A3B-Q8_0.gguf).
- Для двух проходов Loop T2 сохраните [оба файла адаптера](https://huggingface.co/sliderforthewin/Looped-Qwen4-35B-A3B/tree/main/mlx/default_t2) в подпапку `default_t2`. Рядом с GGUF требуется `draft-vocab-cyrillic.bin`. Это локально подготовленный словарь. Его хеш есть в списке, отдельная ссылка на скачивание пока отсутствует.
- Для экспериментов с HybridSpec и DFlash 2 [веса](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2/resolve/162f0a55c9d0649a91eaf7d4514df15f6c5c95c8/model.safetensors) и [конфигурация](https://huggingface.co/RadixArk/Qwen4-35B-A3B-Dflash2/resolve/162f0a55c9d0649a91eaf7d4514df15f6c5c95c8/config.json). Стандартный профиль MTP не требует отдельного пакета DFlash.

## E5 · Laya

Оба помощника работают на ЦП. При включённом автозапуске локального сервера Неко подготавливает их в фоне. Большие модели загружаются по запросу.

- В `embeddings/multilingual-e5-small` сохраните [веса E5 UINT8](https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/onnx/model_uint8.onnx) под именем `model_int8.onnx` и [tokenizer.json](https://huggingface.co/intfloat/multilingual-e5-small/resolve/614241f622f53c4eeff9890bdc4f31cfecc418b3/onnx/tokenizer.json). Размер вектора равен 384.
- Из [релиза Laya](https://github.com/nekko-labs/nekko-agent/releases/tag/decision-models-v1) скачайте пять файлов с префиксом `laya-multilingual.` в `decision/laya-multilingual`. Уберите префикс. Нужны `model_fp16.onnx`, `config.json`, `rl_agent_config.json`, `tokenizer_config.json` и `tokenizer.json`. См. [принятие решений](decision-models.md).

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
