"""Run with the packaged atomic/python/python.exe -I -B and a sibling diffusion directory."""
import gc
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

sys.path.insert(0, str(Path(sys.executable).resolve().parents[2] / 'diffusion'))
import moss
from moss import np
import studio

rng = np.random.default_rng(1729)


def measure(name, engine, feed):
    def run():
        start = perf_counter()
        outputs = engine.run(None, feed)
        elapsed = (perf_counter() - start) * 1000
        assert all(np.isfinite(x).all() for x in outputs)
        return elapsed

    run()
    print(name, engine.get_providers()[0], [v.shape for v in feed.values()],
          round(median(run() for _ in range(5)), 3), 'ms', flush=True)


def single(path, size):
    data = rng.random((1, 3, *size), dtype=np.float32)
    model = moss.Network(path, {'providers': {}})
    model(data[0].transpose(1, 2, 0))
    measure(path.stem.split('-')[0], model.session, {model.session.get_inputs()[0].name: data})


for path, size in [(moss.YUNET, 640), (moss.GPEN, 512), (moss.SFACE, 112),
                   (moss.GATER, 496), (moss.CLEAR, 432), (moss.MATTE, 512)]:
    single(path, (size, size))
    gc.collect()

measure('Wav2Lip', studio.session(studio.model('detailers/lipsync/wav2lip_gan_96*.onnx')),
        {'source': rng.random((1, 1, 80, 16), dtype=np.float32),
         'target': rng.random((1, 6, 96, 96), dtype=np.float32)})
decoder = studio.session(studio.model('vae/lightvae-pro-*/start.onnx'))
measure('LightVAE Pro start', decoder, {'latent': rng.random((1, 48, 1, 30, 24), dtype=np.float32)})
