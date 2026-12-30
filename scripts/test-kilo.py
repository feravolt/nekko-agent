"""Offline regression tests for the release roster. Never contact a model."""
import runpy
import unittest
from pathlib import Path

module = runpy.run_path(str(Path(__file__).with_name('refresh-kilo.py')))


def provider(i):
    return dict(id=f'vendor/m{i}:free', name=f'M{i}', pricing=dict(prompt='0', completion='0'),
                context_length=8192, architecture=dict(output_modalities=['text']))


class Roster(unittest.TestCase):
    def test_fees_and_ambiguous_names(self):
        row = provider(0)
        for fees in ({}, {'prompt': '0'}, {'prompt': '0', 'completion': 1},
                     dict(row['pricing'], request='0.02'), dict(row['pricing'], audio=None)):
            self.assertFalse(module['free'](dict(row, pricing=fees)))
        self.assertFalse(module['free'](dict(row, architecture={'output_modalities': ['image']})))
        model = dict(name='M0', slug='m0', reasoning=False, score=1, hle=None)
        self.assertEqual([], module['candidates']([row], [model, dict(model, slug='ambiguous')]))

    def test_unscored_excluded(self):
        model = dict(provider(0), id='prime-intellect/intellect-4:free', name='INTELLECT-4')
        hle = dict(name='M1', slug='m1', score=None, hle=.2)
        ranked = module['candidates']([model, provider(1)], [hle])
        self.assertEqual([(m['score'], m['hle']) for m in ranked], [(None, .2)])
        scored = dict(name='INTELLECT-4', slug='intellect-4', score=25, hle=None)
        self.assertEqual(module['candidates']([model, provider(1)], [hle, scored])[0]['score'], 25)

    def test_daily_cap_prefers_live_models_and_never_admits_an_unverified_model(self):
        ranked = [dict(id=str(i), slug=str(i)) for i in range(6)]
        def available(m):
            if m['id'] == '1':
                raise module['DailyQuota']
            return True
        select = module['select']
        self.assertEqual(select(ranked, available, ranked[:5]), [ranked[0], *ranked[2:]])
        self.assertEqual(select(ranked[:5], available, ranked[:5]), ranked[:5])
        with self.assertRaises(RuntimeError):
            select(ranked[:5], available, [])
        with self.assertRaises(RuntimeError):
            select(ranked[:5], lambda m: m['id'] != '1', ranked[:5])

    def test_availability_and_order(self):
        catalog = [provider(i) for i in range(8)]
        ranked = [dict(slug=f'm{i}', name=f'M{i}', score=i if i < 4 else None, hle=i/10) for i in range(8)]
        ordered = module['candidates'](catalog, ranked)
        roster = module['select'](ordered, lambda x: x['slug'] != 'm2')
        self.assertEqual(['m3', 'm1', 'm0', 'm7', 'm6'], [m['slug'] for m in roster])
        with self.assertRaises(RuntimeError):
            module['select'](ordered, lambda x: False)


if __name__ == '__main__':
    unittest.main()
