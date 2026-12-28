"""Private stdin/stdout worker for the Windows x64 whisper.cpp 1.9.6 runtime."""
import array
import ctypes as c
import hashlib
import json
import struct
import sys
from pathlib import Path

# by-value C structs from whisper.h at 96ec4d9823e9d0211944172da35f9f29134af990
I, F, B, P = c.c_int, c.c_float, c.c_bool, c.c_void_p


class Context(c.Structure):
    _fields_ = [
        ('use_gpu', B), ('flash_attn', B), ('gpu_device', I), ('dtw', B), ('preset', I),
        ('dtw_n_top', I), ('n_heads', c.c_size_t), ('heads', P), ('dtw_mem_size', c.c_size_t),
    ]


class Params(c.Structure):
    _fields_ = [
        ('strategy', I), ('n_threads', I), ('n_max_text_ctx', I), ('offset_ms', I), ('duration_ms', I),
        ('translate', B), ('no_context', B), ('no_timestamps', B), ('single_segment', B),
        ('print_special', B), ('print_progress', B), ('print_realtime', B), ('print_timestamps', B),
        ('token_timestamps', B), ('thold_pt', F), ('thold_ptsum', F), ('max_len', I),
        ('split_on_word', B), ('max_tokens', I), ('debug_mode', B), ('audio_ctx', I),
        ('tdrz_enable', B), ('suppress_regex', P), ('initial_prompt', P), ('carry_initial_prompt', B),
        ('prompt_tokens', P), ('prompt_n_tokens', I), ('language', c.c_char_p), ('detect_language', B),
        ('suppress_blank', B), ('suppress_nst', B), ('temperature', F), ('max_initial_ts', F),
        ('length_penalty', F), ('temperature_inc', F), ('entropy_thold', F), ('logprob_thold', F),
        ('no_speech_thold', F), ('best_of', I), ('beam_size', I), ('patience', F),
        ('callback_pairs', P * 10), ('grammar_rules', P), ('n_grammar_rules', c.c_size_t),
        ('i_start_rule', c.c_size_t), ('grammar_penalty', F), ('vad', B), ('vad_model_path', P),
        ('vad_params', I * 6),
    ]


HERE = Path(__file__).resolve().parent
DLLS = {
    'whisper.dll': '8292f1e4134e2983d341d3d4a5cc666807793bc8e1136eee0756ffd23ac54006',
    'ggml-base-whisper.dll': 'c93203d665cc1dff6d8a30887780f714dbad488dff35e77bb69d7580c6507bc3',
    'ggml-cpu-whisper.dll': '06fc010ea462f92024dc15e60d83566be7b9349033009d26e0b5764934df25b6',
    'ggml-vulkan-whisper.dll': 'c580e2310b6bd5b5e76b07830abf2347014cda6008f6d51ee74ca20119955239',
    'ggml-whisper.dll': '33ba7c112cc450dcc8a10678bc155f8acc8988938522c43986ef27f20fdad34e',
}
MODEL = Path('C:/AI/MODELS/audio/stt/ggml-large-v3-turbo-q8_0.bin')


def bind(folder):
    # Only load the pinned x64 ABI packaged with this worker.
    for name, digest in DLLS.items():
        with (folder / name).open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                raise ValueError('Whisper runtime mismatch')
    if c.sizeof(Context) != 48 or c.sizeof(Params) != 304:
        raise ValueError('Unexpected whisper.cpp ABI')
    lib = c.CDLL(str(folder / 'whisper.dll'))

    def api(name, result, *args):
        fn = getattr(lib, 'whisper_' + name)
        fn.argtypes, fn.restype = args, result
        return fn

    if api('version', c.c_char_p)() != b'1.9.6-dev':
        raise RuntimeError('Unexpected whisper.cpp version')
    api('context_default_params', Context)
    api('full_default_params', Params, I)
    api('init_from_file_with_params', P, c.c_char_p, Context)
    api('full', I, P, Params, c.POINTER(F), I)
    api('full_n_segments', I, P)
    api('full_get_segment_text', c.c_char_p, P, I)
    api('free', None, P)
    return lib


def recognize(lib, ctx, pcm, audio_ctx, threads=8, beam=5, language=b'auto'):
    data = array.array('h', pcm)
    floats = array.array('f', (x / 32768 for x in data))
    samples = (F * len(data)).from_buffer(floats)
    params = lib.whisper_full_default_params(1 if beam > 1 else 0)
    params.n_threads = threads
    params.language = language
    params.no_context = True
    params.print_progress = params.print_timestamps = params.print_realtime = False
    params.audio_ctx = audio_ctx
    if language != b'auto':  # synthetic warm-up only
        params.max_tokens = 1
        params.temperature_inc = 0
    params.beam_size = beam
    params.best_of = min(beam, 5)
    if lib.whisper_full(ctx, params, samples, len(data)):
        raise RuntimeError('Whisper inference failed')
    return ' '.join(lib.whisper_full_get_segment_text(ctx, i).decode('utf-8').strip()
                    for i in range(lib.whisper_full_n_segments(ctx))).strip()


def window(samples):
    # Whisper has 50 encoder frames/s. Leave at least 1.5 seconds of padding.
    required = (samples + 319) // 320 + 75
    return next((width for width in (320, 512, 768, 1024) if width >= required), 0)


def main():
    sys.path.insert(0, str(HERE.parent / 'atomic'))
    from launch import dedicated_mib
    used = dedicated_mib()
    lib = bind(HERE / 'whisper-vulkan')
    config = lib.whisper_context_default_params()
    config.use_gpu = '--cpu' not in sys.argv and (used is None or used < 9728)
    config.flash_attn = True
    ctx = lib.whisper_init_from_file_with_params(bytes(MODEL), config)
    if not ctx:
        raise RuntimeError('Cannot initialize Whisper')
    try:
        # Prime the encoder before the first utterance. No microphone access.
        minimum = 320 if config.use_gpu else 448
        recognize(lib, ctx, bytes(16000), minimum, beam=1, language=b'ru')
        print(json.dumps({'ready': True, 'gpu': config.use_gpu}), flush=True)
        while header := sys.stdin.buffer.read(4):
            size, = struct.unpack('<I', header)
            if size < 2 or size > 4_000_000 or size % 2:
                raise ValueError('Bad PCM frame')
            pcm = sys.stdin.buffer.read(size)
            if len(pcm) != size:
                return
            frames = window(size // 2)
            result = recognize(lib, ctx, pcm, max(minimum, frames) if frames else 0)
            print(json.dumps({'text': result}), flush=True)
    finally:
        lib.whisper_free(ctx)


if __name__ == '__main__':
    main()
