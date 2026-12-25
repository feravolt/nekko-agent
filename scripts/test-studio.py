"""Run under the staged Python. No GPU, models, network or microphone required."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(sys.executable).resolve().parents[2] / 'diffusion'))
import studio
from studio import plan, np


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
        self.assertEqual((90, 'ru', 'Мой дом'), (p['seconds'], p['language'], p['lyrics']))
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
            self.assertIn('480, height = 832', script)
            self.assertIn('residual_diff_threshold = 0.04', script)
            self.assertIn('dit_to_vae_latents', script)

    def test_audio_features(self):
        tone = np.sin(np.arange(16000) * 2 * np.pi * 440 / 16000).astype('<f4')
        with mock.patch.object(studio, 'ff', return_value=tone.tobytes()):
            features = studio.mel(None, None)
        self.assertEqual((80, 81), features.shape)
        self.assertLessEqual(np.abs(features).max(), 4)
        self.assertGreater(features.std(), .01)


if __name__ == '__main__':
    unittest.main()
