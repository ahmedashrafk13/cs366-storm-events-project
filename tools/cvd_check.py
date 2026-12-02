"""Colour-vision-deficiency check for a categorical palette (Machado et al. 2009, severity 1.0)."""
import itertools, sys, json
import numpy as np
M = {"normal": np.eye(3),
     "deuteranopia": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
     "protanopia": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
     "tritanopia": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]])}
def lin(c): c = c / 255; return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def lab(rgb_lin):
    X = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ rgb_lin
    X = X / np.array([0.95047, 1.0, 1.08883]); f = np.where(X > 0.008856, np.cbrt(X), 7.787 * X + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])
def check(pal):
    out = {}
    for name, m in M.items():
        labs = {k: lab(np.clip(m @ lin(np.array([int(v[i:i + 2], 16) for i in (1, 3, 5)])), 0, 1)) for k, v in pal.items()}
        worst = min(((np.linalg.norm(labs[a] - labs[b]), a, b) for a, b in itertools.combinations(pal, 2)))
        out[name] = (round(float(worst[0]), 1), worst[1], worst[2])
    return out
if __name__ == "__main__":
    print(json.dumps(check(json.loads(sys.argv[1])), indent=1))
