"""Deep analysis of a (YouTube) Short, so Claude can study a reference video frame by frame.

Usage:
    python3 tools/analyze_short.py <video.mp4 | YouTube URL> <out_dir> [--cookies cookies.txt] [--every 0.5]

What it produces in <out_dir>:
    report.md            all numbers below, in one readable page
    meta.json            oEmbed title/channel (+ yt-dlp info when the download works)
    stills/              YouTube's own stills (thumbnail + frames at 25/50/75 %), always fetched for a URL
    video.mp4            the downloaded video (URL mode, when YouTube allows it)
    sheets/sheet_XX.png  contact sheets: every frame at --every seconds, timestamped, cuts marked red
    shots/shot_XX.png    the first, middle and last frame of every shot, full size
    hook.png             the first 3 seconds, 10 frames per second (the hook)
    seam.png             last frame next to first frame (does it loop?)
    transcript.json      Whisper words with start/end times
    ocr.json             on-screen text per shot (tesseract)

Analysis: resolution/fps/duration, cuts (ffmpeg scene score) and shot lengths, cuts per second, words per minute,
pauses, the hook line, on-screen text, loudness (EBU R128), silences, motion energy per second, colour palette per
shot, and the loop seam (pixel diff + whether the last words run into the first).

A YouTube URL works only as far as YouTube lets a server in: the title, channel and stills always; the video itself
only with a cookies.txt from a logged-in browser (yt-dlp --cookies) and when the network allows *.googlevideo.com.
Otherwise download the Short on your phone/computer and upload the mp4.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFont

WHISPER_PY = os.environ.get("WHISPER_PY", "")      # a python that has faster_whisper (default: this one)


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def fetch(url, path):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = r.read()
        open(path, "wb").write(data)
        return True
    except Exception:
        return False


def video_id(url):
    m = re.search(r"(?:shorts/|v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


# ---------------------------------------------------------------- URL mode
def from_url(url, out, cookies=None):
    vid = video_id(url)
    meta = {"url": url, "id": vid}
    try:
        req = urllib.request.Request(f"https://www.youtube.com/oembed?url=https://www.youtube.com/shorts/{vid}&format=json",
                                     headers={"User-Agent": "Mozilla/5.0"})
        meta["oembed"] = json.load(urllib.request.urlopen(req, timeout=20))
    except Exception as e:
        meta["oembed_error"] = str(e)
    st = os.path.join(out, "stills")
    os.makedirs(st, exist_ok=True)
    got = []
    for name in ("oardefault", "maxresdefault", "hq1", "hq2", "hq3"):
        if fetch(f"https://i.ytimg.com/vi/{vid}/{name}.jpg", os.path.join(st, f"{name}.jpg")):
            got.append(name)
    meta["stills"] = got
    cmd = ["yt-dlp", "--no-warnings", "-f", "bv*[height<=1920]+ba/b", "--merge-output-format", "mp4",
           "-o", os.path.join(out, "video.%(ext)s"), "--write-info-json", url]
    if cookies:
        cmd[1:1] = ["--cookies", cookies]
    r = sh(cmd)
    path = os.path.join(out, "video.mp4")
    if os.path.exists(path):
        info = os.path.join(out, "video.info.json")
        if os.path.exists(info):
            d = json.load(open(info))
            meta["info"] = {k: d.get(k) for k in ("title", "channel", "upload_date", "duration", "view_count",
                                                  "like_count", "comment_count", "description", "tags")}
    else:
        path = None
        meta["download_error"] = (r.stderr or r.stdout).strip().splitlines()[-1:] if (r.stderr or r.stdout) else ["?"]
    json.dump(meta, open(os.path.join(out, "meta.json"), "w"), indent=1)
    return path, meta


# ---------------------------------------------------------------- video analysis
def probe(path):
    d = json.loads(sh(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = (int(x) for x in v["r_frame_rate"].split("/"))
    return {"width": v["width"], "height": v["height"], "fps": num / den, "duration": float(d["format"]["duration"]),
            "has_audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def frames_at(path, times, w=None):
    """Grab frames at the given times (s) as PIL images (accurate seek)."""
    out = []
    for t in times:
        vf = f"scale={w}:-2" if w else "null"
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", vf,
                            "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        try:
            from io import BytesIO
            out.append(Image.open(BytesIO(r.stdout)).convert("RGB"))
        except Exception:
            out.append(None)
    return out


def cuts(path, thr=0.20):
    r = sh(["ffmpeg", "-v", "info", "-i", path, "-vf", f"select='gt(scene,{thr})',showinfo", "-an", "-f", "null", "-"])
    return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]


def motion_per_second(path, info):
    """Mean absolute difference between consecutive small frames, averaged per second (0-255)."""
    w, h = 90, 160
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    fps = info["fps"]
    secs = int(np.ceil(len(d) / fps))
    return [round(float(d[int(s * fps):int((s + 1) * fps)].mean()), 1) for s in range(secs) if int(s * fps) < len(d)]


def palette(img, k=5):
    q = img.resize((120, 213)).quantize(colors=k, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: 3 * k]
    counts = sorted(q.getcolors(), reverse=True)
    return ["#%02x%02x%02x" % tuple(pal[3 * i: 3 * i + 3]) for _, i in counts]


def loudness(path):
    r = sh(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"])
    s = r.stderr
    g = lambda pat: (re.findall(pat, s) or [None])[-1]
    sil = sh(["ffmpeg", "-nostats", "-i", path, "-af", "silencedetect=n=-40dB:d=0.25", "-f", "null", "-"]).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", sil)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", sil)]
    return {"integrated_lufs": g(r"I:\s+(-?[0-9.]+) LUFS"), "lra": g(r"LRA:\s+([0-9.]+) LU"),
            "true_peak_dbfs": g(r"Peak:\s+(-?[0-9.]+) dBFS"), "silences": list(zip(starts, ends))}


def transcribe(path, out):
    js = os.path.join(out, "transcript.json")
    code = f"""
import json,sys
from faster_whisper import WhisperModel
m=WhisperModel('small',device='cpu',compute_type='int8')
seg,info=m.transcribe({path!r},word_timestamps=True)
w=[[x.start,x.end,x.word.strip()] for s in seg for x in s.words]
json.dump({{'language':info.language,'words':w}},open({js!r},'w'),indent=0)
"""
    py = WHISPER_PY or sys.executable
    r = subprocess.run([py, "-c", code], capture_output=True, text=True)
    if not os.path.exists(js):
        return {"error": (r.stderr or "").strip().splitlines()[-1:] or ["whisper not available"]}
    return json.load(open(js))


def ocr(img):
    try:
        p = "/tmp/_ocr.png"
        g = img.convert("L")
        g = g.resize((g.width * 2, g.height * 2))
        g.save(p)
        r = sh(["tesseract", p, "-", "--psm", "11"])
        txt = " ".join(w for w in r.stdout.split() if len(re.sub(r"\W", "", w)) >= 2)
        return txt
    except Exception:
        return ""


def label(img, text, color=(255, 255, 255)):
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    except Exception:
        f = ImageFont.load_default()
    d.rectangle([0, 0, img.width, 28], fill=(0, 0, 0))
    d.text((4, 2), text, fill=color, font=f)
    return img


def sheets(path, info, cut_t, out, every):
    os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
    times = list(np.arange(0, info["duration"] - 0.01, every))
    tw = 216
    imgs = frames_at(path, times, tw)
    cols, rows = 8, 5
    per = cols * rows
    th = imgs[0].height if imgs and imgs[0] else 384
    names = []
    for s in range(0, len(times), per):
        sheet = Image.new("RGB", (cols * tw, rows * th), (30, 30, 30))
        for k, (t, im) in enumerate(zip(times[s:s + per], imgs[s:s + per])):
            if im is None:
                continue
            is_cut = any(t - every < c <= t for c in cut_t)
            label(im, f"{t:5.2f}s" + (" CUT" if is_cut else ""), (255, 80, 80) if is_cut else (255, 255, 255))
            sheet.paste(im, ((k % cols) * tw, (k // cols) * th))
        n = os.path.join(out, "sheets", f"sheet_{s // per:02d}.png")
        sheet.save(n)
        names.append(n)
    return names


def main():
    a = sys.argv[1:]
    src, out = a[0], a[1]
    cookies = a[a.index("--cookies") + 1] if "--cookies" in a else None
    every = float(a[a.index("--every") + 1]) if "--every" in a else 0.5
    os.makedirs(out, exist_ok=True)
    meta = {}
    path = src
    if re.match(r"https?://", src):
        path, meta = from_url(src, out, cookies)
    rep = ["# Short analysis", ""]
    oe = meta.get("oembed", {})
    if oe:
        rep += [f"**Title:** {oe.get('title')}  ", f"**Channel:** {oe.get('author_name')} ({oe.get('author_url')})", ""]
    if meta.get("info"):
        rep += ["## YouTube info", "```", json.dumps(meta["info"], indent=1, ensure_ascii=False)[:3000], "```", ""]
    if meta.get("stills"):
        rep += [f"Stills fetched: {', '.join(meta['stills'])} (hq1/hq2/hq3 = frames at about 25/50/75 %)", ""]
    if not path:
        rep += ["**The video itself could not be downloaded:** " + " ".join(meta.get("download_error", [])), "",
                "Upload the mp4 (or pass --cookies with a cookies.txt from a logged-in browser) for the full analysis."]
        open(os.path.join(out, "report.md"), "w").write("\n".join(rep) + "\n")
        print("\n".join(rep))
        return

    info = probe(path)
    rep += ["## Format", f"{info['width']}x{info['height']}, {info['fps']:.2f} fps, {info['duration']:.2f} s", ""]

    # cuts and shots
    ct = cuts(path)
    bounds = [0.0] + ct + [info["duration"]]
    shots = [(bounds[k], bounds[k + 1]) for k in range(len(bounds) - 1) if bounds[k + 1] - bounds[k] > 0.05]
    lens = [b - a_ for a_, b in shots]
    rep += ["## Editing", f"{len(shots)} shots, {len(ct)} cuts = {len(ct) / info['duration']:.2f} cuts/s; "
            f"shot length mean {np.mean(lens):.2f} s, median {np.median(lens):.2f} s, longest {max(lens):.2f} s", ""]
    rep += ["| # | start | end | length | on-screen text (OCR) | palette |", "|---|---|---|---|---|---|"]
    os.makedirs(os.path.join(out, "shots"), exist_ok=True)
    ocr_all = []
    for k, (s0, s1) in enumerate(shots):
        mid = (s0 + s1) / 2
        ims = frames_at(path, [s0 + 0.04, mid, max(s0 + 0.04, s1 - 0.06)])
        ims = [i for i in ims if i is not None]
        if not ims:
            continue
        strip = Image.new("RGB", (sum(i.width for i in ims), ims[0].height))
        x = 0
        for i in ims:
            strip.paste(i, (x, 0))
            x += i.width
        strip.save(os.path.join(out, "shots", f"shot_{k:02d}.png"))
        txt = ocr(ims[1] if len(ims) > 1 else ims[0])
        ocr_all.append({"shot": k, "start": round(s0, 2), "text": txt})
        rep.append(f"| {k} | {s0:.2f} | {s1:.2f} | {s1 - s0:.2f} | {txt[:80]} | {' '.join(palette(ims[1 if len(ims) > 1 else 0]))} |")
    json.dump(ocr_all, open(os.path.join(out, "ocr.json"), "w"), indent=1)
    rep.append("")

    # hook strip: first 3 s at 10 fps
    ht = list(np.arange(0, min(3.0, info["duration"]), 0.1))
    hi = [i for i in frames_at(path, ht, 216) if i is not None]
    if hi:
        cols = 10
        hs = Image.new("RGB", (cols * hi[0].width, ((len(hi) + cols - 1) // cols) * hi[0].height))
        for k, (t, im) in enumerate(zip(ht, hi)):
            hs.paste(label(im, f"{t:.1f}s"), ((k % cols) * im.width, (k // cols) * im.height))
        hs.save(os.path.join(out, "hook.png"))

    # seam
    f0, f1 = frames_at(path, [0.0, max(0.0, info["duration"] - 1.0 / info["fps"] - 0.01)])
    if f0 and f1:
        f1 = f1.resize(f0.size)
        diff = float(np.abs(np.asarray(f0, np.float32) - np.asarray(f1, np.float32)).mean())
        s = Image.new("RGB", (f0.width * 2, f0.height))
        s.paste(f1, (0, 0))
        s.paste(f0, (f0.width, 0))
        s.save(os.path.join(out, "seam.png"))
        rep += ["## Loop", f"Pixel difference last frame vs first frame: {diff:.1f} (0 = identical; < ~8 = seamless)", ""]

    # motion
    mo = motion_per_second(path, info)
    rep += ["## Motion energy per second (mean frame difference, 0-255)", " ".join(f"{s}s:{v}" for s, v in enumerate(mo)), ""]

    # audio
    if info["has_audio"]:
        ld = loudness(path)
        rep += ["## Audio", f"Integrated {ld['integrated_lufs']} LUFS, LRA {ld['lra']} LU, true peak {ld['true_peak_dbfs']} dBFS",
                "Silences (< -40 dB, > 0.25 s): " + (", ".join(f"{a_:.2f}-{b:.2f}" for a_, b in ld["silences"]) or "none"), ""]
        tr = transcribe(path, out)
        if "words" in tr and tr["words"]:
            w = tr["words"]
            spoken = w[-1][1] - w[0][0]
            gaps = [(b[0] - a_[1], a_[1]) for a_, b in zip(w, w[1:])]
            long_gaps = [f"{t:.2f}s ({g:.2f})" for g, t in gaps if g > 0.35]
            text = " ".join(x[2] for x in w)
            first = " ".join(x[2] for x in w if x[0] < 3.0)
            rep += ["## Voice", f"Language {tr.get('language')}; {len(w)} words in {spoken:.1f} s = "
                    f"**{60 * len(w) / max(spoken, 0.1):.0f} words/min**; first word at {w[0][0]:.2f} s",
                    f"Hook (first 3 s): \"{first}\"",
                    "Pauses > 0.35 s: " + (", ".join(long_gaps) or "none"),
                    f"Last words: \"{' '.join(x[2] for x in w[-8:])}\" | first words: \"{' '.join(x[2] for x in w[:8])}\"",
                    "", "Transcript:", "", "> " + text, ""]
        else:
            rep += ["## Voice", f"No transcript ({tr.get('error')})", ""]
    sh_ = sheets(path, info, ct, out, every)
    rep += ["## Files", f"{len(sh_)} contact sheets in sheets/, {len(shots)} shot strips in shots/, hook.png, seam.png", ""]
    open(os.path.join(out, "report.md"), "w").write("\n".join(rep) + "\n")
    print("\n".join(rep))


if __name__ == "__main__":
    main()
