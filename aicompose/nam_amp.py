# SPDX-License-Identifier: GPL-3.0-or-later
"""Neural Amp Modeler (NAM): loads older .nam files (v0.5) into the official `neural-amp-modeler` package, plus an
independent numpy implementation that checks the order of the weights.

Check one model:  python -m aicompose.nam_amp <file.nam>
AICOMPOSE_NAM_DEVICE, or device in aicompose.toml = auto (default: CUDA if available), cpu or cuda.
"""
import json

import numpy as np

from .paths import setting


def load_nam_config(path):
    with open(path) as fh:
        d = json.load(fh)
    for L in d["config"]["layers"]:
        if "head_size" in L:  # v0.5 format -> the format expected by nam>=0.13
            L["head"] = {"out_channels": L.pop("head_size"), "kernel_size": 1, "bias": L.pop("head_bias")}
    return d


def device():
    import torch
    want = setting("device", "auto")[0].lower()
    if want == "cpu" or not torch.cuda.is_available():
        return "cpu"
    return "cuda"


def load_torch_model(path):
    from nam.models._from_nam import init_from_nam
    m = init_from_nam(load_nam_config(path))
    m.eval()
    return m.to(device())


def run_torch(model, x, chunk=48000 * 30):
    """Processes a mono signal in blocks that keep the history (receptive field)."""
    import torch
    rf = model.receptive_field
    dev = next(model.parameters()).device
    x = np.asarray(x, dtype=np.float32)
    out = np.zeros_like(x)
    pad = np.concatenate([np.zeros(rf - 1, np.float32), x])
    with torch.no_grad():
        for s in range(0, len(x), chunk):
            e = min(len(x), s + chunk)
            seg = torch.from_numpy(pad[s:e + rf - 1].copy()).to(dev)
            out[s:e] = model(seg, pad_start=False).cpu().numpy()
    return out


def run_numpy(path, x):
    """Independent implementation of the NAM v0.5 WaveNet (without gating), only for checking."""
    with open(path) as fh:
        d = json.load(fh)
    w = np.array(d["weights"], dtype=np.float64)
    pos = [0]

    def take(*shape):
        n = int(np.prod(shape))
        a = w[pos[0]:pos[0] + n].reshape(shape)
        pos[0] += n
        return a

    arrays = []
    for L in d["config"]["layers"]:
        C, K, ins, cs, hs = L["channels"], L["kernel_size"], L["input_size"], L["condition_size"], L["head_size"]
        arr = {"rechannel": take(C, ins, 1)[:, :, 0], "layers": []}
        for dil in L["dilations"]:
            arr["layers"].append(dict(d=dil, conv=take(C, C, K), conv_b=take(C), mix=take(C, cs, 1)[:, :, 0],
                                      w1=take(C, C, 1)[:, :, 0], b1=take(C)))
        arr["head"] = take(hs, C, 1)[:, :, 0]
        arr["head_b"] = take(hs) if L["head_bias"] else np.zeros(hs)
        arrays.append(arr)
    head_scale = w[pos[0]]
    assert pos[0] + 1 == len(w), (pos[0], len(w))

    c = np.asarray(x, np.float64)[None, :]
    y, head = c, None
    for arr in arrays:
        h = arr["rechannel"] @ y
        for lay in arr["layers"]:
            dd, K = lay["d"], lay["conv"].shape[2]
            T = h.shape[1] - (K - 1) * dd
            z = sum(lay["conv"][:, :, k] @ h[:, k * dd:k * dd + T] for k in range(K)) + lay["conv_b"][:, None]
            z = z + lay["mix"] @ c[:, -T:]
            post = np.tanh(z)
            h = h[:, -T:] + lay["w1"] @ post + lay["b1"][:, None]
            head = post if head is None else head[:, -T:] + post
        head = arr["head"] @ head + arr["head_b"][:, None]
        y = h
    return head_scale * head[0]


if __name__ == "__main__":
    import sys
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    p = sys.argv[1]
    rng = np.random.default_rng(1)
    t = np.arange(48000) / 48000
    x = (0.3 * np.sin(2 * np.pi * 110 * t) * np.exp(-2 * t) + 0.02 * rng.standard_normal(len(t))).astype(np.float32)
    m = load_torch_model(p)
    yt = run_torch(m, x, chunk=12000)  # small blocks also check that the blocks join correctly
    yn = run_numpy(p, x)
    n = len(yn)
    a, b = yt[-n:], yn
    print("max |torch-numpy| =", float(np.max(np.abs(a - b))), " max|y| =", float(np.max(np.abs(a))))
