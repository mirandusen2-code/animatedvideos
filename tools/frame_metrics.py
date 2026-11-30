"""Per-frame metrics of a video, picture and sound, for frame-by-frame analysis.

Usage: python3 tools/frame_metrics.py <video.mp4> <out_dir>
Writes <out_dir>/frames.csv (one row per video frame) and <out_dir>/audio_events.csv, plus a summary in
<out_dir>/metrics.md: cut list, the rhythm of hits (median interval and how it drifts), loudness per band over time,
and which picture events have a sound hit within 2 frames.
"""
import json
import os
import subprocess
import sys

import numpy as np


def main():
    path, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    d = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", path],
                                  capture_output=True, text=True).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    fps = num / den
    w, h = 64, 36 if v["width"] > v["height"] else 64
    if v["width"] <= v["height"]:
        w, h = 36, 64
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h}", "-pix_fmt", "rgb24",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32) / 255.0
    n = len(a)
    lum = a.mean(axis=(1, 2, 3))
    mx, mn = a.max(-1), a.min(-1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0).mean(axis=(1, 2))
    motion = np.concatenate([[0], np.abs(np.diff(a, axis=0)).mean(axis=(1, 2, 3))])
    hist = np.stack([np.histogram(f.mean(-1), 16, (0, 1))[0] for f in a]).astype(float) / (w * h)
    scene = np.concatenate([[0], 0.5 * np.abs(np.diff(hist, axis=0)).sum(1)])
    mr, mg, mb = (a[..., k].mean(axis=(1, 2)) for k in range(3))
    hue = (np.degrees(np.arctan2(np.sqrt(3) * (mg - mb), 2 * mr - mg - mb)) + 360) % 360

    # audio: 48 kHz mono, one analysis window per video frame
    sr = 48000
    au = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                                      capture_output=True).stdout, np.float32)
    hop = int(round(sr / fps))
    na = min(n, len(au) // hop)
    win = np.hanning(hop * 2)
    bands = {"sub": (20, 80), "bass": (80, 300), "mid": (300, 3000), "high": (3000, 16000)}
    freqs = np.fft.rfftfreq(hop * 2, 1 / sr)
    rms = np.zeros(n)
    cent = np.zeros(n)
    bandE = {k: np.zeros(n) for k in bands}
    flux = np.zeros(n)
    prev = None
    for i in range(na):
        seg = au[i * hop: i * hop + hop * 2]
        if len(seg) < hop * 2:
            seg = np.pad(seg, (0, hop * 2 - len(seg)))
        rms[i] = np.sqrt(np.mean(seg[:hop] ** 2))
        sp = np.abs(np.fft.rfft(seg * win))
        tot = sp.sum() + 1e-9
        cent[i] = (sp * freqs).sum() / tot
        for k, (lo, hi) in bands.items():
            bandE[k][i] = np.sqrt((sp[(freqs >= lo) & (freqs < hi)] ** 2).sum())
        lsp = np.log1p(sp)
        if prev is not None:
            flux[i] = np.maximum(0, lsp - prev).sum()
        prev = lsp
    db = 20 * np.log10(rms + 1e-9)
    # onsets: spectral flux peaks above a moving threshold
    k = int(fps * 0.5)
    pad = np.pad(flux, k, mode="edge")
    thr = np.array([np.median(pad[i:i + 2 * k + 1]) for i in range(n)]) * 1.6 + 1e-6
    ons = [i for i in range(1, n - 1) if flux[i] > thr[i] and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]
           and flux[i] > np.percentile(flux, 80)]
    # cuts: big scene-change score
    cuts = [i for i in range(1, n) if scene[i] > 0.35 and scene[i] >= scene[i - 1]]

    with open(os.path.join(out, "frames.csv"), "w") as f:
        f.write("frame,time,lum,sat,hue,motion,scene,audio_db,centroid_hz," + ",".join(bands) + ",onset,cut\n")
        so, sc = set(ons), set(cuts)
        for i in range(n):
            f.write(f"{i},{i / fps:.3f},{lum[i]:.3f},{sat[i]:.3f},{hue[i]:.0f},{motion[i]:.4f},{scene[i]:.3f},"
                    f"{db[i]:.1f},{cent[i]:.0f}," + ",".join(f"{bandE[b][i]:.2f}" for b in bands) +
                    f",{int(i in so)},{int(i in sc)}\n")
    with open(os.path.join(out, "audio_events.csv"), "w") as f:
        f.write("frame,time,flux,audio_db,centroid_hz\n")
        for i in ons:
            f.write(f"{i},{i / fps:.3f},{flux[i]:.1f},{db[i]:.1f},{cent[i]:.0f}\n")

    # motion peaks (e.g. the knife coming down) and their sync with sound hits
    mpk = [i for i in range(1, n - 1) if motion[i] > np.percentile(motion, 97) and motion[i] >= motion[i - 1]
           and motion[i] >= motion[i + 1]]
    near = sum(1 for i in mpk if any(abs(i - j) <= 2 for j in ons))
    rep = ["# Frame metrics", f"{n} frames at {fps:.2f} fps ({n / fps:.1f} s); audio {len(au) / sr:.1f} s", ""]
    rep += [f"## Cuts ({len(cuts)})", ", ".join(f"{c / fps:.2f}" for c in cuts) or "none", ""]
    if len(ons) > 2:
        iv = np.diff(ons) / fps
        rep += [f"## Sound hits ({len(ons)})", f"median interval {np.median(iv):.2f} s; per minute: " +
                " ".join(f"{m}m:{sum(1 for o in ons if m * 60 <= o / fps < (m + 1) * 60)}" for m in range(int(n / fps / 60) + 1)), ""]
    rep += [f"## Picture/sound sync", f"{len(mpk)} motion peaks, {near} with a sound hit within 2 frames", ""]
    rep += ["## Per 10 s: brightness, saturation, hue, motion, loudness dB, centroid Hz, band levels (sub/bass/mid/high)"]
    step = int(fps * 10)
    for s in range(0, n, step):
        sl = slice(s, min(n, s + step))
        rep.append(f"{s / fps:6.0f}s  lum {lum[sl].mean():.2f} sat {sat[sl].mean():.2f} hue {np.median(hue[sl]):3.0f} "
                   f"mot {motion[sl].mean():.3f} | {db[sl].mean():6.1f} dB cent {np.median(cent[sl]):5.0f} | " +
                   "/".join(f"{bandE[b][sl].mean():.0f}" for b in bands) +
                   f" | hits {sum(1 for o in ons if sl.start <= o < sl.stop)}")
    open(os.path.join(out, "metrics.md"), "w").write("\n".join(rep) + "\n")
    print("\n".join(rep[:40]))


if __name__ == "__main__":
    main()
