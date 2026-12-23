# Nekko Agent для RX 6700 XT

Сборка FeraVolt для Windows x64 рассчитана на Haswell с AVX2 и Radeon gfx1031. Стандартная установка содержит оба движка. Установщик и файлы обновления публикуются в [релизах форка](https://github.com/feravolt/nekko-agent/releases/latest). В меню «Модели» раскройте блок движков, чтобы изменить параметры и проверить обновления. Встроенные движки обновляются вместе с приложением. Отдельные ZIP можно распаковать рядом с nekkod.exe при ручной сборке. Сохраните папки .kpack.

## Локальный запуск

По умолчанию выбран Swift-Qwen4-35B-A3B-Uncensored-Heretic-GSQ-RCO-IQ3_S, если обе части GGUF находятся в C:\AI\MODELS\text\Swift-Qwen4 и ранее модель не выбрана. Рядом нужен draft-vocab-cyrillic.bin. Для Loop положите адаптер в default_t2 рядом с моделью или в %LOCALAPPDATA%\Nekko Agent\atomic\adapters\default_t2. Веса в релиз не входят. После смены параметров выгрузите модель и загрузите снова.

Профиль использует контекст до 131072, MTP с окном 3, Loop T2, Q8_0 KV, пакет 2048, 8 потоков и резерв 660 МиБ. Для HybridSpec и DFlash 2 нужны совместимые файлы драфтера. Экспериментальный tq4 реализует блочное квантизование MSE с вращением Адамара для HIP Qwen4. При восстановлении данные распаковываются. Это не означает расхода четыре бита на каждый элемент рабочего кэша GPU или поддержки всех методов TurboQuant.

Для MOSS-Qizhen-V4-8steps-Q8_0-ACTCAL.gguf используется каталог C:\AI\MODELS\images. В соседних text и vae ожидаются Qwen3.5-9B-Heretic2.1-MOSS-TE-Q8_0-ACTCAL.gguf и flux2-vae-FP32-original-2026-11-17.safetensors. Сохраните [токенизатор OpenMOSS](https://huggingface.co/OpenMOSS-Team/MOSS-Image-Base/tree/main/tokenizer) рядом с моделью либо в %LOCALAPPDATA%\Nekko Agent\diffusion\moss. Текстовый кодировщик работает на CPU, диффузия на GPU. Включена автоматическая проверка Flash Attention.

## Рой и память

В чате нажмите «Рой» у выбора модели. Выберите до трёх ролей. Swift обрабатывает их по очереди, Kilo Free параллельно. Для облака нужен чат с разрешённым сетевым доступом. Без выбора режима Рой выключен. Если локальный чат разрешает облачных участников, они получают текущий текст вопроса и общие правила. Вложения и историю Рой не отправляет. При прямом выборе Kilo основной моделью действует обычный контекст чата Неко. Провайдеры могут использовать данные для обучения.

Список Kilo перенесён из Atomic Chat по срезу Artificial Analysis от 21.12.2026 среди сопоставленных бесплатных моделей. Это Solar Mini 4.5, Beam 1.0 и Nemotron 3.5 Super VL. Доступность маршрутов меняется.

В «Рой → Память RSI» можно отключить локальный разбор ответов, удалить записи и сводки. Память сохраняется на этом компьютере без шифрования в профиле интерфейса. Не включается в приватных, импортированных, дочерних и удалённых чатах. Облако получает из RSI только коды заранее заданных правил, преобразованные в общие рекомендации. Ответы и рассуждения основной модели могут цитировать локальный контекст и сохраняются в истории. Не вводите секреты. Переведены основные элементы интерфейса, некоторые старые экраны и серверные сообщения остаются на английском.

## Сборка и проверка

Работайте в чистом дереве с PowerShell 7.4+, Git, Node 24, npm, Python 3.13 x64 и tar с zstd. Переменная NEKKO_BUILD_TOOLS указывает на корень переносимого комплекта Atomic. Нужны msvc/Contents/VC/Tools/MSVC/14.44.35207, sdk/c c Windows SDK 10.0.26100.0, rustup/toolchains/stable-x86_64-pc-windows-msvc и окружение hip с ROCm 10.2, пакетом gfx1031, CMake и Ninja. В проверенной сборке использован Rust 1.100.1. Внешние зависимости загружаются при сборке. Подпись Windows не настроена.

```powershell
pwsh -File scripts/build-gfx1031.ps1 -Tools $env:NEKKO_BUILD_TOOLS -Version 0.12.1011 -Pinned
python -B patches/export.py --check
node --test apps/desktop/scripts/russian-copy.test.mjs
npm.cmd exec -w @nekko-agent/desktop -- vitest run src/atomic/swarm.test.ts src/renderer/i18n.test.ts src/renderer/components/ChatPane.settings.test.ts src/renderer/components/engine/Engines.test.tsx src/renderer/components/ModePanel.test.tsx src/renderer/views/agentPanelView.test.ts
$model = (Get-ChildItem C:\AI\MODELS\text\Swift-Qwen4\*-00001-of-00002.gguf).FullName
python -B scripts/test-atomic.py $model
python -B scripts/test-atomic.py $model --draft hybrid --kv tq4 --no-loop
```

Для новой версии опустите -Pinned. При изменении базовых ревизий сначала проверьте upstream, обновите код, серию Atomic и контрольное дерево в скрипте. После коммитов изменённого кода запустите `python -B patches/export.py --write`, затем `--check`. Архивы создаются в target/artifacts, установщик в apps/desktop/release. Не публикуйте журнал сборки.

## Контроль скорости

Два запуска каждого движка в порядке прежний, новый, новый, прежний. В каждом прогрев на 48 токенов и три русских запроса из docs/bench-results/2026-12-20-rx6700xt-qwen4/prompts.json движка, до 96 токенов на ответ. MTP, Loop T2 и Q8_0 одинаковы, температура 0, seed 42. Суммарное число токенов после прогрева разделено на время генерации без обработки запроса. Прежний Atomic дал 55,58 токена/с, сборка форка 55,69. Последовательности токенов различались. На такой выборке устойчивый прирост не установлен.
