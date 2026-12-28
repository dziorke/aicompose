# SPDX-License-Identifier: GPL-3.0-or-later
"""Processing and mixing: NAM amplifiers, cabinet impulse responses, EQ, compression, reverbs, automation and
mastering. Everything runs at 48 kHz, float32; stereo arrays have the shape (2, n)."""
import os

import numpy as np
from pedalboard import (Chorus, Compressor, Delay, Distortion, Gain, HighpassFilter, HighShelfFilter,  # noqa: F401
                        Limiter, LowpassFilter, LowShelfFilter, Pedalboard, PeakFilter, Reverb)
from scipy.signal import butter, fftconvolve, sosfilt

from . import nam_amp
from .engines import LIBS, SR, load
from .paths import missing, setting

NAM_DIR = os.path.join(LIBS, "NAM_models")
IR_DIR = os.path.join(LIBS, "kalthallen", "KalthallenCabsIR", "Kalthallen IRs")
RHYTHM_AMP = "Helga B 6505+ Red ch - MXR Drive.nam"
LEAD_AMP = "Helga B 5150 BlockLetter - Boosted.nam"
_models = {}

# Mix variants for comparison (AICOMPOSE_MIX_VARIANT or mix_variant in aicompose.toml): "1" brighter (higher low-pass filters on guitars, reverb and
# strings, master without a treble cut and with +2 dB from 9 kHz), "2" less squashed (master 3 dB quieter, lighter
# bus compression, the limiter hardly works), "3" both (default), "0" the plain mix.
VARIANT = setting("mix_variant", "3")[0]
BRIGHT, DYNAMIC = VARIANT in ("1", "3"), VARIANT in ("2", "3")


def lp(f, f_bright):
    """Low-pass filter whose frequency depends on the mix variant: f, or f_bright in the bright ones."""
    return LowpassFilter(f_bright if BRIGHT else f)


def pb(chain, x):
    """Runs a pedalboard chain on a mono (n,) or stereo (2, n) signal."""
    board = Pedalboard(chain)
    if x.ndim == 1:
        return board(x[None, :].astype(np.float32), SR)[0]
    return board(x.astype(np.float32), SR)


def db(x):
    """Decibels -> linear gain."""
    return 10 ** (x / 20)


def amp(x, model, in_gain_db=0.0):
    """Neural amplifier; model = file name in NAM_models/."""
    if model not in _models:
        if not os.path.isfile(os.path.join(NAM_DIR, model)):
            raise missing(os.path.join(NAM_DIR, model), "This is a guitar amplifier model.")
        _models[model] = nam_amp.load_torch_model(os.path.join(NAM_DIR, model))
    return nam_amp.run_torch(_models[model], x * db(in_gain_db))


def cab(x, ir_names, mix=None):
    """Convolution with a cabinet impulse response; several responses (e.g. SM57 + MD421) can be blended."""
    mix = mix or [1.0 / len(ir_names)] * len(ir_names)
    ir = None
    for name, w in zip(ir_names, mix):
        if not os.path.isfile(os.path.join(IR_DIR, name)):
            raise missing(os.path.join(IR_DIR, name), "This is a guitar cabinet response.")
        h = load(os.path.join(IR_DIR, name))
        h = h / (np.sqrt(np.sum(h ** 2)) + 1e-9)
        ir = h * w if ir is None else _padd(ir, h * w)
    y = fftconvolve(x, ir)[: len(x)]
    return y.astype(np.float32)


def _padd(a, b):
    n = max(len(a), len(b))
    out = np.zeros(n, np.float32)
    out[: len(a)] += a
    out[: len(b)] += b
    return out


def norm_peak(x, target=0.35, pct=99.95):
    """Scales a signal so that its peak (without the rarest ones) is target."""
    ref = np.percentile(np.abs(x), pct) + 1e-9
    return x * (target / ref)


def pan(x, p):
    """Constant-power pan of a mono signal, p in [-1, 1]."""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)])


def put(buf, t, y, pan=0.0, g=1.0):
    """Adds the mono sound y to the stereo buffer at time t (seconds)."""
    s = int(t * SR)
    if s >= buf.shape[1]:
        return
    e = min(buf.shape[1], s + len(y))
    a = (pan + 1) * np.pi / 4
    buf[0, s:e] += g * np.cos(a) * y[: e - s]
    buf[1, s:e] += g * np.sin(a) * y[: e - s]


def fit(x, n):
    """Cuts or zero-pads the last axis to n samples."""
    x = np.asarray(x, np.float32)
    if x.shape[-1] >= n:
        return x[..., :n]
    pad = [(0, 0)] * (x.ndim - 1) + [(0, n - x.shape[-1])]
    return np.pad(x, pad)


def active_level(x):
    """RMS of only those 100 ms frames in which the instrument plays (> -26 dB below its loudest frame), so an
    instrument that plays through part of a section does not get too much gain."""
    x = np.atleast_2d(np.asarray(x))
    m = x.shape[-1] // 4800
    if m < 1:
        return 1e-9
    p = np.mean(x[..., : m * 4800].reshape(x.shape[0], m, 4800) ** 2, axis=(0, 2))
    act = p > p.max() * 0.0025
    return float(np.sqrt(np.mean(p[act]))) + 1e-9 if act.any() else 1e-9


def balance_lr(x):
    """Equal RMS in both channels."""
    bl = np.sqrt(np.mean(x[0] ** 2)) / (np.sqrt(np.mean(x[1] ** 2)) + 1e-12)
    if np.isfinite(bl) and bl > 0:
        return x * np.array([[1 / np.sqrt(bl)], [np.sqrt(bl)]], np.float32)
    return x


def envelope_gain(n, points, ramp=0.4):
    """points: list of (time_s, gain_db); linear transitions of length ramp. Returns an array (n,)."""
    g = np.zeros(n, np.float32)
    pts = sorted(points)
    cur = pts[0][1]
    g[:] = cur
    for t, val in pts:
        s = int(t * SR)
        r = int(ramp * SR)
        if s >= n:
            break
        seg = np.linspace(cur, val, max(1, r), dtype=np.float32)
        e = min(n, s + len(seg))
        g[s:e] = seg[: e - s]
        g[e:] = val
        cur = val
    return db(g).astype(np.float32)


def pump(times, n, depth=0.6, rec=0.18):
    """Sidechain gain curve: drops by depth at each time (seconds) and recovers within rec seconds."""
    g = np.ones(n, np.float32)
    R = int(rec * SR)
    curve = 1 - depth * np.exp(-np.arange(R) / (0.05 * SR))
    for t in times:
        s = int(t * SR)
        e = min(n, s + R)
        g[s:e] = np.minimum(g[s:e], curve[: e - s])
    return g


def sweep_lp(x, t0, t1, cuts=(200, 500, 1200, 3500, 20000)):
    """A low-pass filter that opens between t0 and t1 (seconds)."""
    vers = [pb([LowpassFilter(c)], x) if c < 20000 else x for c in cuts]
    n = x.shape[-1]
    pos = np.zeros(n, np.float32)
    s, e = int(t0 * SR), int(t1 * SR)
    pos[e:] = len(cuts) - 1
    pos[s:e] = np.linspace(0, len(cuts) - 1, e - s)
    out = np.zeros_like(x)
    for i, v in enumerate(vers):
        out += np.clip(1 - np.abs(pos - i), 0, 1) * v
    return out


def gate_by_hits(x, hit_times, hold=0.35, release=0.12):
    """Gate driven by the score: opens a tom microphone only around the actual hits (reduces bleed)."""
    env = np.zeros(len(x), np.float32)
    for t in hit_times:
        s = int((t - 0.002) * SR)
        h = int(hold * SR)
        r = int(release * SR)
        e = min(len(x), s + h)
        env[max(0, s):e] = 1.0
        rr = min(len(x), e + r) - e
        if rr > 0:
            env[e:e + rr] = np.maximum(env[e:e + rr], np.linspace(1, 0, rr))
    floor = db(-18)
    return x * (floor + (1 - floor) * env)


# ------------------------------------------------------------------ instrument chains
def rhythm_guitar(di, ir):
    """DI guitar -> NAM amplifier -> a blend of two cabinet responses (60/40)."""
    x = norm_peak(di, 0.30)
    x = pb([HighpassFilter(95), PeakFilter(1400, 2.0, 0.7)], x)  # push the mids before the amplifier
    y = amp(x, RHYTHM_AMP)
    y = cab(y, ir, [0.6, 0.4])
    y = pb([HighpassFilter(85), PeakFilter(420, -2.5, 1.0), PeakFilter(3200, -1.5, 1.5),
            lp(10500, 14000), PeakFilter(110, 1.0, 0.9)], y)
    return y


def lead_guitar(di, model=LEAD_AMP):
    """DI guitar -> NAM lead amplifier -> cabinet -> EQ and compression."""
    x = norm_peak(di, 0.22)
    x = pb([HighpassFilter(130), PeakFilter(900, 2.5, 0.8)], x)
    y = amp(x, model)
    y = cab(y, ["013b-MD421-V30-4x12.wav", "002b-SM57-V30-4x12.wav"], [0.5, 0.5])
    y = pb([HighpassFilter(150), PeakFilter(1700, 2.5, 0.9), PeakFilter(350, -2.0, 1.0), PeakFilter(5500, -3.0, 1.2),
            lp(7500, 11000),
            Compressor(threshold_db=-18, ratio=2.5, attack_ms=8, release_ms=120)], y)
    return y


def clean_guitar(di):
    """Clean channel without NAM; returns stereo."""
    x = norm_peak(di, 0.25)
    x = np.tanh(2.0 * x) / 2.0  # light tube-like saturation
    y = cab(x, ["016b-MD421-G12T75-4x12.wav"])
    y = pb([HighpassFilter(110), PeakFilter(2500, 2.0, 1.0), lp(8000, 11000),
            Compressor(threshold_db=-20, ratio=3, attack_ms=10, release_ms=150)], y)
    st = pb([Chorus(rate_hz=0.6, depth=0.18, centre_delay_ms=8, feedback=0.0, mix=0.35)], np.stack([y, y]))
    return st


def bass_chain(di):
    """DI bass -> clean low part and distorted upper part -> EQ and compression."""
    x = norm_peak(di, 0.5)
    low = pb([LowpassFilter(170), Compressor(threshold_db=-20, ratio=4, attack_ms=15, release_ms=150)], x)
    grit = pb([HighpassFilter(300), Distortion(drive_db=22), LowpassFilter(3800), PeakFilter(1000, 3.0, 1.0)], x)
    y = low + db(-4.5) * grit / (np.percentile(np.abs(grit), 99.9) + 1e-9) * np.percentile(np.abs(low), 99.9)
    y = pb([HighpassFilter(40), HighpassFilter(40), PeakFilter(250, -3.0, 1.0), PeakFilter(800, 3.0, 1.0),
            Compressor(threshold_db=-16, ratio=4, attack_ms=10, release_ms=120)], y)
    return y


def drums_chain(mics, tom_hits):
    """mics: dict name -> mono (from DrumEngine); tom_hits: {1..4: hit times in s}.
    Returns a dict of stereo parts: kick, snare, toms, hihat, ride, oh, amb."""
    def M(name):
        return mics[name].astype(np.float32)

    # polarity of the bottom snare microphone relative to the top one
    st, sb = M("Snare_top"), M("Snare_bottom")
    if np.dot(st[: SR * 30], sb[: SR * 30]) < 0:
        sb = -sb
    kick = M("KdrumL") + M("KdrumR")
    kick = pb([HighpassFilter(32), PeakFilter(62, 4.0, 1.0), PeakFilter(380, -6.0, 1.2),
               PeakFilter(4200, 6.0, 1.0), Compressor(threshold_db=-14, ratio=4, attack_ms=3, release_ms=60)], kick)
    snare = st + db(-9) * pb([HighpassFilter(250)], sb)
    snare = pb([HighpassFilter(90), PeakFilter(200, 2.5, 1.2), PeakFilter(900, -2.0, 1.2),
                PeakFilter(5000, 3.5, 1.0), Compressor(threshold_db=-16, ratio=3.5, attack_ms=5, release_ms=90)],
               snare)
    toms = []
    for i, p in zip(range(1, 5), (-0.45, -0.15, 0.15, 0.5)):
        t = gate_by_hits(M(f"Tom{i}"), tom_hits.get(i, []))
        t = pb([HighpassFilter(55), PeakFilter(420, -4, 1.0), PeakFilter(4000, 3, 1.0)], t)
        toms.append(pan(t, p))
    hh = pb([HighpassFilter(350), PeakFilter(8000, 1.5, 1.0)], M("Hihat"))
    ride = [pb([HighpassFilter(300)], M("RideL")), pb([HighpassFilter(300)], M("RideR"))]
    oh = np.stack([M("OHL"), M("OHR")])
    oh = pb([HighpassFilter(260), PeakFilter(3000, -2.0, 1.2), HighShelfFilter(10000, 1.5)], oh)
    amb = np.stack([M("AmbL"), M("AmbR")])
    amb = pb([HighpassFilter(90), Compressor(threshold_db=-28, ratio=8, attack_ms=10, release_ms=200),
              lp(9000, 12000)], amb)

    def lvl(x):
        return np.sqrt(np.mean(np.asarray(x) ** 2)) + 1e-9

    # relative levels (RMS calibration to the top snare)
    ref = lvl(snare)
    parts = {
        "kick": pan(kick * (1.15 * ref / lvl(kick)), 0.0),
        "snare": pan(snare, 0.0),
        "toms": sum(toms) * db(-2),
        "hihat": pan(hh * (0.32 * ref / lvl(hh)), -0.3),
        "ride": pan(ride[0] * (0.25 * ref / lvl(ride[0])), -0.5) + pan(ride[1] * (0.3 * ref / lvl(ride[1])), 0.45),
        "oh": oh * (0.55 * ref / lvl(oh)),
        "amb": amb * (0.28 * ref / lvl(amb)),
    }
    return parts


def parallel_drums(x, level_db=-9.0):
    """Adds a heavily compressed copy of the drum bus."""
    return x + pb([Compressor(threshold_db=-28, ratio=8, attack_ms=2, release_ms=100), HighpassFilter(50)],
                  x) * db(level_db)


def duck_band(x, key, lo=900, hi=4500, depth_db=-4.5, attack=0.03, release=0.25):
    """Dynamic EQ: the band [lo, hi] of x (stereo) is lowered by depth_db while the key signal (lead) plays."""
    sos = butter(2, [lo, hi], btype="band", fs=SR, output="sos")
    band = sosfilt(sos, x, axis=-1).astype(np.float32)
    k = np.abs(key.mean(axis=0) if key.ndim == 2 else key)
    hop = 480
    n = len(k) // hop
    env = np.sqrt(np.mean(k[: n * hop].reshape(n, hop) ** 2, axis=1))
    thr = 0.05 * (np.percentile(env, 99) + 1e-9)
    act = (env > thr).astype(np.float32)
    # smoothing: fast attack, slow release
    sm = np.zeros_like(act)
    a_up, a_dn = np.exp(-hop / (attack * SR)), np.exp(-hop / (release * SR))
    c = 0.0
    for i, v in enumerate(act):
        c = (a_up * c + (1 - a_up) * v) if v > c else (a_dn * c + (1 - a_dn) * v)
        sm[i] = c
    g = np.repeat(sm, hop)
    g = np.pad(g, (0, max(0, x.shape[-1] - len(g))))[: x.shape[-1]]
    cut = (db(depth_db) - 1.0) * g
    return x + band * cut


def strings_bus(st):
    """EQ for a string section."""
    return pb([HighpassFilter(140), PeakFilter(400, -3.0, 1.0), PeakFilter(2500, -1.5, 1.0), lp(12000, 16000)], st)


def reverb(x, room=0.82, damp=0.45, predelay_ms=25, width=1.0):
    """Returns only the wet signal; add it to the dry one yourself: x + 0.3 * reverb(x)."""
    chain = [Delay(delay_seconds=predelay_ms / 1000, feedback=0.0, mix=1.0),
             Reverb(room_size=room, damping=damp, wet_level=1.0, dry_level=0.0, width=width),
             HighpassFilter(200), lp(9000, 13000)]
    return pb(chain, x)


def true_peak_env(x, os_factor=4):
    """The highest value around every sample, with oversampling."""
    from scipy.signal import resample_poly
    up = np.abs(resample_poly(x, os_factor, 1, axis=1)).max(axis=0)
    n = x.shape[1]
    return up[: n * os_factor].reshape(n, os_factor).max(axis=1)


def limiter(x, ceiling_db=-1.0, window_ms=50.0):
    """True-peak limiter (4x oversampling) with lookahead. Gain = moving average (window R) of the minimum required
    gain in a window of R+2, so it never exceeds the required gain; attack and release are about R/2."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    ceil = db(ceiling_db)
    req = np.minimum(1.0, ceil / (true_peak_env(x) + 1e-12))
    R = int(window_ms * SR / 1000) | 1
    g = uniform_filter1d(minimum_filter1d(req, size=R + 2, mode="nearest"), size=R, mode="nearest")
    g = np.minimum(g, 1.0)
    return x * g[None, :].astype(np.float32), 20 * np.log10(g + 1e-12)


def master_tilt(tilt=None):
    """The filters at the end of the master for the chosen mix variant."""
    tilt = tilt if tilt is not None else [HighShelfFilter(11000, 1.0)]
    if BRIGHT:  # no treble cut in the master, a light boost instead
        tilt = [f for f in tilt if not (isinstance(f, HighShelfFilter) and f.gain_db < 0)] + [HighShelfFilter(9000, 2.0)]
    return tilt


def master(x, target_lufs=-10.5, tilt=None):
    """Bus compression, tilt EQ (a list of pedalboard filters), loudness, limiter. Returns (audio, statistics).
    In the variants "2" and "3" the result is about 3 dB quieter than target_lufs."""
    import pyloudnorm as pyln
    chain = [HighpassFilter(28), Compressor(threshold_db=-16, ratio=1.25 if DYNAMIC else 1.7, attack_ms=30, release_ms=220)]
    if DYNAMIC:
        target_lufs -= 3.0
    chain += master_tilt(tilt)
    x = pb(chain, x)
    meter = pyln.Meter(SR)
    lufs = meter.integrated_loudness(x.T)
    x = x * db(target_lufs - lufs)
    y, gr = limiter(x, -1.0)
    # safety: if a residual true peak exceeds -1 dBTP, lower everything
    tp = 20 * np.log10(true_peak_env(y).max() + 1e-12)
    if tp > -1.0:
        y = y * db(-1.0 - tp - 0.05)
    stats = {"lufs_pre": lufs, "gr_mean_db": float(np.mean(gr)), "gr_max_db": float(np.min(gr)),
             "gr_p95_db": float(np.percentile(gr, 5))}
    return y, stats
