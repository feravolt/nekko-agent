"""Run under the staged Python. No GPU, models, network or microphone required."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(sys.executable).resolve().parents[2] / 'diffusion'))
import studio
from studio import plan
from moss import np, Image


class StudioTests(unittest.TestCase):
    def test_quoted_speech_overrides_llm(self):
        p = plan(dict(kind='film', text='Он говорит «Доброе утро!» за кадром. Без музыки.',
                      plan=dict(lips=True, speech='hello', voice='dima', style='piano', speed=5)))
        self.assertEqual(('Доброе утро!', 'dima', 'ru', 1.35, False, ''),
                         (p['speech'], p['voice'], p['language'], p['speed'], p['lips'], p['style']))

    def test_silent_even_without_a_plan(self):
        for props in (None, dict(style='drums', speech='Hi', sfx='rain', lips=True)):
            p = plan(dict(kind='film', text='Без звука, без музыки, 2 секунды', plan=props))
            self.assertFalse(any(p[k] for k in ('style', 'speech', 'sfx', 'lips')))
            self.assertEqual(2, p['seconds'])

    def test_lyrics_and_bounds(self):
        p = plan(dict(kind='music', text='Песня на 200 секунд со словами «Мой дом»', plan={'lyrics': 'hello'}))
        self.assertEqual((200, 'ru', 'Мой дом'), (p['seconds'], p['language'], p['lyrics']))
        p = plan(dict(kind='music', text='Compose an instrumental song', plan={'lyrics': 'hello'}))
        self.assertEqual('', p['lyrics'])
        p = plan(dict(kind='sfx', text='Generate a sound, 0 seconds'))
        self.assertEqual(1, p['seconds'])

    def test_wan_prompt_never_becomes_dgl(self):
        malicious = 'hello")\n image::load("untrusted.png")'
        p = plan(dict(kind='film', text=malicious, plan=dict(seconds=2, portrait=True)))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(studio, 'emit'), \
                mock.patch.object(studio, 'model', return_value=Path('mock.bin')), mock.patch.object(studio, 'run') as run:
            self.assertEqual(25, studio.wan(p, Path(tmp), None))
            script = (Path(tmp) / 'wan.dgl').read_text(encoding='utf8')
            self.assertNotIn('untrusted', script)
            self.assertIn('prompt='+malicious, run.call_args.args[0])
            self.assertNotIn('--max-vram', run.call_args.args[0])
            self.assertIn('480, height = 832', script)
            self.assertIn('residual_diff_threshold = 0.04', script)
            self.assertIn('dit_to_vae_latents', script)

    def test_long_media(self):
        for words, seconds in [('пятиминутная песня', 300), ('a 5-minute song', 300), ('пять минут', 300), ('345 секунд', 300), ('1:03', 63),
                               ('4 минуты 7 секунд', 247), ('1.5 min', 90), ('полторы минуты', 90)]:
            self.assertEqual(studio.duration(words, 4, 'music'), seconds)
        for seconds in range(1, 61):
            parts = studio.segments(seconds)
            self.assertEqual(sum(parts), seconds)
            self.assertTrue(all(1 <= span <= 3 for span in parts))
        self.assertEqual(60, studio.duration('1 минуту 25 секунд', 4, 'film'))
        self.assertEqual(60, studio.duration('видео на минуту', 4, 'film'))
        self.assertEqual(4, studio.duration('видео 9:16', 4, 'film'))

    def test_russian_vocals(self):
        self.assertEqual(1, studio.lyric_match('[Verse] Ёлка в лесу', 'Елка в лесу!'))
        self.assertEqual(0, studio.lyric_match('Я вижу свет', 'Something else'))
        p = plan(dict(kind='music', text='Со словами «Ветер гонит облака»'))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(studio, 'ACE', Path(tmp)/'q8.gguf'), \
                mock.patch.object(studio, 'run') as run, mock.patch.object(studio, 'vocal_score', side_effect=[.2, 1]):
            studio.ACE.touch()
            _, path = studio.music(p, Path(tmp))
            self.assertEqual('music1.wav', path.name)
            self.assertEqual(2, run.call_count)
            self.assertIn('language=ru', run.call_args.args[0])
            self.assertIn('use_cot_caption=false', run.call_args.args[0])
            args = run.call_args.args[0]
            self.assertEqual('vulkan', args[args.index('--backend') + 1])
            for key in ('ace_step.mem_saver=', 'ace_step.vae_tile_frames=', 'ace_step.vae_tile_overlap_frames='):
                self.assertFalse(any(str(arg).startswith(key) for arg in args), key)

    def test_memory_retry_preserves_time_seed_and_anchors(self):
        calls = []
        def render(p, tmp, photo, voice, offset, out, previous):
            calls.append((offset, p['seconds'], p['seed'], photo, previous))
            if offset == 3 and p['seconds'] == 3:
                raise MemoryError()
            return 0, offset, offset + 1

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(studio, 'ff'), mock.patch.object(studio, 'emit'), mock.patch.object(studio, 'render_part', render):
            studio.movie(dict(seconds=9, seed=42, lips=False), Path(tmp), None, None, [])
            self.assertEqual([(0, 3, 42, None, None), (3, 3, 43, 0, 1), (3, 2, 43, 0, 1),
                              (5, 2, 44, 3, 4), (7, 2, 45, 5, 6)], calls)
            self.assertEqual(len((Path(tmp)/'parts.txt').read_text().splitlines()), 4)

    def test_memory_retry_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(studio, 'emit'), mock.patch.object(studio, 'render_part', side_effect=MemoryError) as render:
            with self.assertRaisesRegex(RuntimeError, 'видеопамять'):
                studio.movie(dict(seconds=3, seed=42, lips=False), Path(tmp), None, None, [])
            self.assertEqual([3, 2, 1], [call.args[0]['seconds'] for call in render.call_args_list])

    def test_only_failed_allocations_trigger_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            for error, expected in [('hipErrorOutOfMemory', MemoryError), ('invalid file', RuntimeError)]:
                with self.assertRaises(expected):
                    studio.run([sys.executable, '-I', '-B', '-c', f'import sys; sys.exit("{error}")'], Path(tmp), 'Wan')

    def test_clip_drift_guard(self):
        latent = np.random.default_rng(1).normal(size=(1, 48, 10, 30, 52)).astype('float32')
        source = latent.copy()
        cap = studio.limit_drift(latent, None)
        np.testing.assert_array_equal(source, latent)
        latent[:, :, -1] *= 1.8
        self.assertEqual(cap, studio.limit_drift(latent, cap))
        np.testing.assert_array_equal(source[:, :, :-1], latent[:, :, :-1])
        self.assertAlmostEqual(cap, float(latent[:, :, -1].std()), places=5)

    def test_large_clip_in_local_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            movie = work / 'test.mp4'
            library = work / 'studio-films'
            with movie.open('wb') as f:
                f.truncate(12 * 1024**2 + 1)
            with mock.patch.dict(studio.os.environ, NEKKO_FILMS_DIR=str(library)), \
                    mock.patch.object(studio, 'movie', return_value=(movie, '720p')):
                result = studio.create(dict(kind='film', text='Без звука'), work)
            self.assertRegex(result['data'], '^nekko-film:[0-9a-f]{64}$')
            archived = library / (result['data'].split(':')[1]+'.mp4')
            self.assertEqual(movie.stat().st_size, archived.stat().st_size)

    def test_strip_order_and_independent_temporal_cache(self):
        def render(_outputs, feed):
            block = feed['latent']
            first = block.flat[0]
            if 'cache0' in feed:
                self.assertEqual(feed['cache0'], first - 1)
            return [block.repeat(16, -2).repeat(16, -1), first]

        net = mock.Mock()
        net.run.side_effect = render
        for h, w in [(30, 52), (52, 30)]:
            latent = np.arange(h*w, dtype=np.float32).reshape(1, 1, 1, h, w)
            state = []
            for step in range(2):
                frame = latent + step
                result, state = studio.decode_strips(frame, net, state)
                np.testing.assert_array_equal(result, frame.repeat(16, -2).repeat(16, -1))
                self.assertEqual(len(state), 3)

    def test_decode_keeps_an_exact_unmodified_boundary_in_memory(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(studio, 'model'), \
             mock.patch.object(studio, 'session') as session, mock.patch.object(studio, 'emit'):
            work = Path(tmp)
            np.save(work/'raw.npy', np.zeros((1, 48, 2, 4, 4), dtype=np.float32))
            a = np.full((1, 3, 1, 4, 4), -1, np.float32)
            b = np.full((1, 3, 4, 4, 4), 1, np.float32)
            session.return_value.run.side_effect = [[a], [b], [-b]]
            frames, state = studio.decode(work, 5, None)
            again, _ = studio.decode(work, 5, state)
            self.assertIs(again[0], frames[-1])
            self.assertEqual(again[0].getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(again[1].getpixel((0, 0)), (0, 0, 0))
            self.assertFalse(list(work.glob('*.png')))

    def test_detail_reuses_visual_boundary_and_propagates_writer_failures(self):
        images = [Image.new('RGB', (12, 8)) for _ in range(2)]
        with tempfile.TemporaryDirectory() as tmp, mock.patch('moss.restore_faces', side_effect=lambda image, _: image) as faces, \
             mock.patch('moss.cached_network'), mock.patch.object(studio, 'emit'), \
             mock.patch.object(studio, 'video_filter', side_effect=lambda image, *_: image), \
             mock.patch.object(studio, 'save_frame', side_effect=OSError('full')):
            work = Path(tmp)
            with self.assertRaisesRegex(OSError, 'full'):
                studio.detail({'portrait': False}, work, None, images, 0, b'anchor')
            self.assertEqual(faces.call_count, 1)
            self.assertEqual((work/'detail'/'00000000.png').read_bytes(), b'anchor')

    def test_audio_features(self):
        tone = np.sin(np.arange(16000) * 2 * np.pi * 440 / 16000).astype('<f4')
        with mock.patch.object(studio, 'ff', return_value=tone.tobytes()):
            features = studio.mel(None, None)
        self.assertEqual((80, 81), features.shape)
        self.assertLessEqual(np.abs(features).max(), 4)
        self.assertGreater(features.std(), .01)


if __name__ == '__main__':
    unittest.main()
