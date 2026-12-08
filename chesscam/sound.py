from __future__ import annotations
from array import array
import math
from pathlib import Path
import random
import sys
import wave

try:
    import winsound as _winsound
except ImportError:
    _winsound = None

SAMPLE_RATE = 44100
VARIANTS = {
    'move': ('move_1.wav', 'move_2.wav', 'move_3.wav'),
    'capture': ('capture_1.wav', 'capture_2.wav', 'capture_3.wav'),
    'drop': ('drop_1.wav', 'drop_2.wav', 'drop_3.wav'),
}


def _impact(length: int, rng: random.Random, weight: float = 1.0) -> list[float]:
    base = rng.uniform(180, 225) / weight
    modes = [(base, .6, .028), (base * 2.72, .25, .018),
             (base * 5.1, .14, .011), (base * 8.6, .07, .007)]
    phases = [rng.uniform(-.45, .45) for _ in modes]
    filtered = 0.0
    result = []
    for index in range(length):
        t = index / SAMPLE_RATE
        noise = rng.uniform(-1, 1)
        filtered += .28 * (noise - filtered)
        body = sum(gain * math.sin(math.tau * freq * t + phase)
                   * math.exp(-t / decay)
                   for (freq, gain, decay), phase in zip(modes, phases))
        attack = .30 * noise * math.exp(-t / .0035)
        felt = .19 * filtered * math.exp(-t / .022)
        result.append((1 - math.exp(-t / .00045)) * (body + attack + felt))
    return result


def synthesize(kind: str, variant: int) -> array:
    if kind not in VARIANTS or variant not in range(3):
        raise ValueError('Unknown sound kind or variant')
    rng = random.Random(4100 + list(VARIANTS).index(kind) * 100 + variant)
    duration = {'move': .18, 'capture': .24, 'drop': .30}[kind]
    length = int(SAMPLE_RATE * duration)
    samples = [0.] * length
    if kind == 'move':
        contacts = [(0., 1.0, 1.0)]
    elif kind == 'capture':
        contacts = [(0., 1.0, 1.16), (rng.uniform(.021, .032), .28, .95)]
    else:
        contacts = [(0., .95, .86), (.055 + rng.uniform(-.006, .006), .40, .9),
                    (.107 + rng.uniform(-.006, .006), .14, .94)]
    for offset, gain, weight in contacts:
        start = int(offset * SAMPLE_RATE)
        for index, value in enumerate(_impact(length - start, rng, weight), start):
            samples[index] += value * gain
    peak = max(abs(value) for value in samples)
    level = {'move': .49, 'capture': .59, 'drop': .53}[kind] * rng.uniform(.94, 1.0)
    pcm = array('h')
    for index, value in enumerate(samples):
        fade = min(1., (length - 1 - index) / (SAMPLE_RATE * .012))
        pcm.append(round(32767 * value / peak * level * max(0., fade)))
    return pcm


def generate_assets(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for kind, filenames in VARIANTS.items():
        for variant, filename in enumerate(filenames):
            pcm = synthesize(kind, variant)
            if sys.byteorder != 'little':
                pcm.byteswap()
            with wave.open(str(directory / filename), 'wb') as destination:
                destination.setnchannels(1)
                destination.setsampwidth(2)
                destination.setframerate(SAMPLE_RATE)
                destination.writeframes(pcm.tobytes())


class MoveSounds:
    def __init__(self, root: Path):
        self.directory = Path(root)
        self._previous = {}
        self._random = random.Random()
        for names in VARIANTS.values():
            for filename in names:
                if not (self.directory / filename).is_file():
                    raise FileNotFoundError(f'Missing sound asset: {self.directory / filename}')

    def play(self, kind: str = 'move', enabled: bool = True) -> bool:
        if kind not in VARIANTS:
            raise ValueError(f'Unknown move sound: {kind}')
        if not enabled or _winsound is None:
            return False
        choices = [name for name in VARIANTS[kind] if name != self._previous.get(kind)]
        filename = self._random.choice(choices)
        path = self.directory / filename
        if not path.is_file():
            raise FileNotFoundError(f'Missing sound asset: {path}')
        flags = _winsound.SND_FILENAME | _winsound.SND_ASYNC | _winsound.SND_NODEFAULT
        try:
            _winsound.PlaySound(str(path), flags)
        except RuntimeError:
            return False
        self._previous[kind] = filename
        return True


if __name__ == '__main__':
    generate_assets(Path(__file__).resolve().parents[1] / 'assets' / 'sounds')
