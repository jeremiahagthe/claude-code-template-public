#!/usr/bin/env python3
"""Run every ffmpeg/ffprobe command the video skills document, on generated test clips.

Usage: python3 scripts/smoke-video-skills.py [--keep] [--list]
  --keep   keep the work folder (its path is printed) to look at the outputs
  --list   print the command table and exit

Covers the SKILL.md and reference .md files of skills/video-edit, video-ad, video-finalize and
video-analyze, plus video-edit's parse_silence.py, remap_timestamps.py and zoom_plan.py on synthetic
input. Every row of STEPS names the doc line it mirrors and holds that doc text verbatim. The doc's
shell placeholders ($INPUT_FILE, ${LUFS}, $OUT ...) are set as environment variables; the few other
placeholders (…, {W}, CX) are replaced by the row's listed substitutions. Before anything runs:
  - drift: every row's text must still be in its doc at that line
  - coverage: every ffmpeg/ffprobe command and fenced filter graph in those docs must have a row
Each row then asserts a real outcome: decoded video length against decoded audio length (within one
frame), streams, codecs, sizes, yuv420p H.264, pixels against an independent reference, loudness,
tags, chapters.
CONTROL rows run a variant the docs warn against and pass only when the checks catch it, which proves
the checks can fail. SKIP rows are out of scope: faster-whisper, mediapipe, the OpenAI API, uv and
Remotion.

Needs ffmpeg and ffprobe with libx264, libvpx-vp9 and libass on PATH. Standard library only; runs the
commands under zsh (bash if zsh is missing). Exit 1 on any failure. Run it after editing a video skill.
"""
import argparse
import array
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SKILLS = os.path.join(REPO, "skills")
SCOPE = ("video-edit", "video-ad", "video-finalize", "video-analyze")
CFG_PATH = os.path.join(SKILLS, "video-config.json")
CFG = json.load(open(CFG_PATH, encoding="utf-8"))
LUFS, TP, LRA = (CFG["audio_mastering"][k] for k in ("target_lufs", "true_peak", "lra"))
FPS = 30
FRAME = 1 / FPS
SHELL = shutil.which("zsh") or shutil.which("bash")
TODAY = datetime.date.today().isoformat()

# The generated main clip (12 s, 1920x1080, 30 fps): picture cuts at 4 s and 7 s, a 440 Hz tone
# with silent gaps at 3.0-5.0 s and 8.0-9.2 s, a `comment` tag. The portrait clip is 1080x1920.
CLIP_S = 12.0
GAPS = [(3.0, 5.0), (8.0, 9.2)]
SCENE_CUTS = [4.0, 7.0]
PAD = float(CFG["silence_removal"]["natural_pause_s"])
KEPT = [(0.0, GAPS[0][0] + PAD), (GAPS[0][1] - PAD, GAPS[1][0] + PAD), (GAPS[1][1] - PAD, CLIP_S)]
KEPT_S = sum(e - s for s, e in KEPT)
FACE = (0.625, 0.35)            # synthetic face centre, landscape
FACE_PORTRAIT = (0.5, 0.3)      # portrait: crop clamps at the top edge
TITLE, DESCRIPTION, BASE_TAG = "Smoke Title", "Smoke description", "smoke-base"


# ---------------------------------------------------------------------------------------------
# helpers: run, probe, decode, compare
# ---------------------------------------------------------------------------------------------

class CheckFailed(AssertionError):
    pass


def need(cond, msg):
    if not cond:
        raise CheckFailed(msg)


def run(argv, cwd=None):
    """Run argv (no shell), return stdout bytes; raise with the stderr tail on failure."""
    p = subprocess.run(argv, cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        tail = p.stderr.decode(errors="replace").strip().splitlines()[-8:]
        raise CheckFailed(f"{' '.join(argv[:6])}… exited {p.returncode}: " + " | ".join(tail))
    return p.stdout


def info(path):
    need(os.path.isfile(path) and os.path.getsize(path) > 0, f"{path}: missing or empty")
    return json.loads(run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                           "-show_streams", "-show_chapters", path]))


def streams(path, kind):
    return [s for s in info(path)["streams"] if s["codec_type"] == kind]


def tags(path):
    return {k.lower(): v for k, v in info(path)["format"].get("tags", {}).items()}


_decoded = {}


def decoded(path):
    """Decoded length of each stream: video frames counted, audio samples counted. Container
    durations hide the bugs this test exists for (extra audio with crushed timestamps)."""
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _decoded:
        i = info(path)
        v = [s for s in i["streams"] if s["codec_type"] == "video"]
        a = [s for s in i["streams"] if s["codec_type"] == "audio"]
        d = {"v_frames": 0, "v_s": None, "a_s": None}
        if v:
            n = run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                     "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path])
            num, den = v[0]["r_frame_rate"].split("/")
            d["v_frames"] = int(n.decode().strip().strip(","))
            d["v_s"] = d["v_frames"] * int(den) / int(num)
        if a:
            pcm = run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-f", "s16le", "-"])
            d["a_s"] = len(pcm) / 2 / int(a[0]["sample_rate"])
        _decoded[key] = d
    return _decoded[key]


def sync(path, expect_s=None, tol=FRAME):
    """Decoded audio and video lengths agree within one frame (and match expect_s if given)."""
    d = decoded(path)
    need(d["v_s"] is not None and d["a_s"] is not None, f"{os.path.basename(path)}: needs video and audio")
    need(abs(d["v_s"] - d["a_s"]) <= tol + 1e-3,
         f"{os.path.basename(path)}: decoded video {d['v_s']:.3f} s vs audio {d['a_s']:.3f} s "
         f"(more than one frame apart)")
    if expect_s is not None:
        need(abs(d["v_s"] - expect_s) <= tol + 1e-3,
             f"{os.path.basename(path)}: {d['v_s']:.3f} s of video, expected {expect_s:.3f} s")
    return f"{d['v_s']:.3f} s video / {d['a_s']:.3f} s audio"


def frame(path, t=None, crop=None, size=(160, 90), fmt="gray", vf_pre=None):
    """One frame as raw bytes, scaled to size. t is snapped a quarter frame early so a time on a
    frame boundary gets that frame."""
    vf = ",".join(x for x in (vf_pre, f"crop={crop}" if crop else None, f"scale={size[0]}:{size[1]}") if x)
    ss = ["-ss", f"{max(0.0, t - FRAME / 4):.4f}"] if t is not None else []
    out = run(["ffmpeg", "-v", "error", *ss, "-i", path, "-frames:v", "1", "-vf", vf,
               "-f", "rawvideo", "-pix_fmt", fmt, "-"])
    need(len(out) == size[0] * size[1] * (3 if fmt == "rgb24" else 1),
         f"{os.path.basename(path)}: no frame at {t} s")
    return out


def mad(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def rgb_mean(raw):
    return tuple(sum(raw[i::3]) / (len(raw) / 3) for i in range(3))


def best_time(img, src, expect_t, size=(160, 90), spread=(0.5, 2.5)):
    """Which source time does img show? Compares against the source at expect_t, one and two frames
    either side, and further off; returns (best time, its mad)."""
    cands = {round(expect_t + k * FRAME, 4) for k in (-2, -1, 0, 1, 2)}
    cands |= {round(expect_t + s, 4) for d in spread for s in (-d, d)}
    end = decoded(src)["v_s"]
    scores = {t: mad(img, frame(src, t, size=size)) for t in sorted(cands) if 0 <= t <= end - FRAME}
    t = min(scores, key=scores.get)
    return t, scores[t]


def shows(img, src, expect_t, what, size=(160, 90), tol_frames=1):
    t, m = best_time(img, src, expect_t, size)
    need(abs(t - expect_t) <= tol_frames * FRAME + 1e-3 and m < 4,
         f"{what}: shows source {t:.3f} s (mad {m:.2f}), expected {expect_t:.3f} s")


def pcm(path, start, dur):
    raw = run(["ffmpeg", "-v", "error", "-ss", f"{start}", "-t", f"{dur}", "-i", path, "-map", "0:a:0",
               "-ac", "1", "-f", "s16le", "-"])
    return array.array("h", raw)


def level(samples):
    return sum(abs(x) for x in samples) / max(1, len(samples))


def loudness(path):
    """Measured loudness (the instrument, separate from the commands under test)."""
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
                          f"loudnorm=I={LUFS}:TP={TP}:LRA={LRA}:print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True, stdin=subprocess.DEVNULL).stderr
    return loudnorm_json(err, path)


def loudnorm_json(text, what):
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", text, re.S)
    need(m, f"{what}: no loudnorm JSON block")
    return {k: float(v) for k, v in json.loads(m[-1]).items() if k != "normalization_type"}


def on_target(j, what):
    need(abs(j["input_i"] - LUFS) <= 0.5 and j["input_tp"] <= TP,
         f"{what}: {j['input_i']} LUFS / {j['input_tp']} dBTP, target {LUFS} ± 0.5 LUFS and TP ≤ {TP}")
    return f"{j['input_i']} LUFS, {j['input_tp']} dBTP"


def stream_md5(path, sel):
    out = run(["ffmpeg", "-v", "error", "-i", path, "-map", f"0:{sel}:0", "-c", "copy", "-f", "md5", "-"])
    return out.decode().strip()


def faststart(path):
    """True when the moov atom comes before mdat (what -movflags +faststart promises)."""
    order = []
    with open(path, "rb") as f:
        while True:
            head = f.read(8)
            if len(head) < 8:
                break
            size, kind = int.from_bytes(head[:4], "big"), head[4:].decode("latin-1")
            if size == 1:
                size = int.from_bytes(f.read(8), "big") - 8
            order.append(kind)
            if size == 0:
                break
            f.seek(size - 8, 1)
    return "moov" in order and "mdat" in order and order.index("moov") < order.index("mdat")


def is_420(path):
    """H.264 for players: yuv420p. RGB filters (colorbalance, curves) otherwise make libx264 write
    4:4:4, which QuickTime, phones and many players can't play."""
    v = streams(path, "video")[0]
    need(v["codec_name"] != "h264" or v["pix_fmt"] == "yuv420p",
         f"{os.path.basename(path)}: {v['pix_fmt']} H.264 ({v.get('profile')}); players need yuv420p")


def video_ok(path, w, h, vcodec="h264", acodec="aac", ar=None, data_max=0):
    i = info(path)
    kinds = [s["codec_type"] for s in i["streams"]]
    v = [s for s in i["streams"] if s["codec_type"] == "video"]
    a = [s for s in i["streams"] if s["codec_type"] == "audio"]
    need(len(v) == 1 and len(a) == 1 and kinds.count("data") <= data_max and
         len(kinds) == 2 + kinds.count("data"), f"{os.path.basename(path)}: streams {kinds}")
    need((v[0]["width"], v[0]["height"]) == (w, h),
         f"{os.path.basename(path)}: {v[0]['width']}x{v[0]['height']}, expected {w}x{h}")
    need(v[0]["codec_name"] == vcodec and a[0]["codec_name"] == acodec,
         f"{os.path.basename(path)}: codecs {v[0]['codec_name']}/{a[0]['codec_name']}")
    if ar:
        need(int(a[0]["sample_rate"]) == ar, f"{os.path.basename(path)}: audio at {a[0]['sample_rate']} Hz")
    is_420(path)


def crop_box(W, H, cw, ch, cx, cy):
    """The crop the docs' clamp formula gives: min(max(c*size - crop/2, 0), size - crop), even."""
    x = min(max(cx * W - cw / 2, 0), W - cw)
    y = min(max(cy * H - ch / 2, 0), H - ch)
    ev = lambda n: int(n) - int(n) % 2
    return f"{ev(cw)}:{ev(ch)}:{ev(x)}:{ev(y)}"


def thumb_size(w, h):
    return (96, round(96 * h / w / 2) * 2)


# ---------------------------------------------------------------------------------------------
# context and steps
# ---------------------------------------------------------------------------------------------

class Ctx:
    def __init__(self, root):
        self.root, self.vals, self.texts = root, {}, {}

    def dir(self, key):
        d = os.path.join(self.root, key)
        os.makedirs(d, exist_ok=True)
        return d

    def p(self, key, rel):
        path = os.path.join(self.dir(key), rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path


class Result:
    def __init__(self, cwd, code, out, err, cmd):
        self.cwd, self.code, self.out, self.err, self.cmd = cwd, code, out, err, cmd

    def p(self, rel):
        return os.path.join(self.cwd, rel)


class Step:
    """kind: run (doc command), control (known-bad variant that must be caught: expect 'exit' or
    'check'), skip (out of scope), text (doc text used by other rows, drift-checked only), file
    (doc file content written to `dest`), python (doc Python run in-process), fixture (test input)."""

    def __init__(self, id, doc=None, text=None, kind="run", where=None, env=None, subs=(), wrap=None,
                 check=None, needs=(), why=None, fn=None, expect=None, quote=None, dest=None):
        self.id, self.kind, self.where, self.env, self.subs = id, kind, where, env or {}, list(subs)
        self.docs = [doc] if isinstance(doc, str) else list(doc or [])
        self.text, self.wrap, self.check, self.needs, self.why = text, wrap, check, list(needs), why
        self.fn, self.expect, self.quote, self.dest = fn, expect, quote, dest

    def skill_dir(self):
        return os.path.join(REPO, os.path.dirname(self.docs[0].split(":")[0])) if self.docs else SKILLS


def one_line(text):
    return " ".join(text.split())


# ---------------------------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------------------------

def ff_gen(args, out):
    run(["ffmpeg", "-v", "error", "-y", *args, out])


def fx_sources(ctx):
    src = ctx.dir("src")
    tone = "0.08*sin(2*PI*440*t)*(lt(t,{0})+gte(t,{1})*lt(t,{2})+gte(t,{3}))".format(
        GAPS[0][0], GAPS[0][1], GAPS[1][0], GAPS[1][1])
    a, b = SCENE_CUTS
    ff_gen(["-filter_complex",
            f"testsrc2=s=1920x1080:r={FPS}:d={a}[s0];testsrc2=s=1920x1080:r={FPS}:d={b - a},negate[s1];"
            f"testsrc=s=1920x1080:r={FPS}:d={CLIP_S - b}[s2];[s0][s1][s2]concat=n=3:v=1:a=0,format=yuv420p[v];"
            f"aevalsrc='{tone}|{tone}':s=48000:d={CLIP_S}[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-metadata", "comment=smoke-source"], f"{src}/clip.mp4")
    ff_gen(["-filter_complex", f"testsrc2=s=1080x1920:r={FPS}:d=6,format=yuv420p[v];"
            "aevalsrc='0.08*sin(2*PI*330*t)|0.08*sin(2*PI*330*t)':s=48000:d=6[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k"], f"{src}/portrait.mp4")
    ff_gen(["-f", "lavfi", "-i", f"smptehdbars=s=1440x1080:r={FPS}:d=6", "-pix_fmt", "yuv420p",
            "-c:v", "libx264", "-preset", "veryfast"], f"{src}/broll.mp4")
    # grey ramp, black to white left to right: testsrc2 is mostly saturated colour, which colorbalance's
    # shadow weights leave alone, so the colour reference row needs real shadows to act on
    ff_gen(["-filter_complex", f"nullsrc=s=640x360:r={FPS}:d=2,geq=lum='X/W*255':cb=128:cr=128,format=yuv420p[v];"
            "sine=f=440:r=48000:d=2[a]", "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "10",
            "-c:a", "aac"], f"{src}/ramp.mp4")
    # preconditions: the instruments see what the commands must change
    j = loudness(f"{src}/clip.mp4")
    need(j["input_i"] < LUFS - 5, f"clip.mp4 measures {j['input_i']} LUFS; it must start far from target")
    sil = subprocess.run(["ffmpeg", "-i", f"{src}/clip.mp4", "-af", "silencedetect=noise=-30dB:d=0.5",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    need(len(re.findall("silence_start", sil)) == len(GAPS), "clip.mp4: silent gaps not detectable")
    return f"clip {CLIP_S:g} s (gaps {GAPS}), portrait 6 s, broll, grey ramp; clip at {j['input_i']} LUFS"


def transcript(segs, lang="en", duration=None):
    out = []
    for s, e, text in segs:
        words, step = text.split(), (e - s) / len(text.split())
        out.append({"start": s, "end": e, "text": text, "words": [
            {"word": w, "start": round(s + i * step, 3), "end": round(s + (i + 1) * step, 3), "probability": 0.9}
            for i, w in enumerate(words)]})
    return {"language": lang, "language_probability": 0.99, "duration": duration or segs[-1][1], "segments": out}


def face_data(w, h, dur, centre):
    fw, fh = 0.15, 0.3
    face = {"x": centre[0] - fw / 2, "y": centre[1] - fh / 2, "w": fw, "h": fh, "confidence": 0.95}
    frames = [{"frame": int(t * FPS), "time": round(t, 3), "face": face} for t in [i * 0.25 for i in range(int(dur * 4))]]
    return {"width": w, "height": h, "fps": FPS, "reference_face": face, "frames": frames}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def fx_edit_transcript(ctx):
    # source timeline; Step 3's remap moves it onto the cut timeline
    write_json(ctx.p("edit", "video-work/transcript.json"), transcript(
        [(0.5, 2.8, "Welcome to the demo."), (5.2, 7.5, "This part is important."),
         (9.3, 11.5, "The result is amazing!")], duration=CLIP_S))
    return "transcript.json on the source timeline (stands in for transcribe.py)"


def fx_edit_faces(ctx):
    write_json(ctx.p("edit", "video-work/face_data.json"), face_data(1920, 1080, KEPT_S, FACE))
    return f"face_data.json, face centre {FACE} (stands in for detect_faces.py)"


def fx_portrait(ctx):
    shutil.copy(ctx.p("src", "portrait.mp4"), ctx.p("portrait", "video-work/silence_removed.mp4"))
    write_json(ctx.p("portrait", "video-work/transcript.json"), transcript(
        [(0.2, 2.0, "Hello there."), (2.0, 4.0, "Remember this one."), (4.0, 6.0, "Best tip ever!")]))
    write_json(ctx.p("portrait", "video-work/face_data.json"), face_data(1080, 1920, 6, FACE_PORTRAIT))
    return "portrait clip as silence_removed.mp4, transcript, face_data"


def fx_ad_ass(ctx):
    style, highlight = ctx.texts["ad/ass-style"].strip(), ctx.texts["ad/ass-highlight"]
    line = highlight.replace("word", "important")
    ass = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding", style, "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,0:00:00.00,0:00:10.00,Caption,,0,0,0,,This is {line} now", ""])
    with open(ctx.p("ad", f"{AD_OUT}/captions/reels_30s_hook-pain.ass"), "w", encoding="utf-8") as f:
        f.write(ass)
    return "ASS file from dr-marketing.md's Style line and highlight format"


def alpha_webm(out, w, h, dur, box, color):
    x, y, bw, bh = box
    ff_gen(["-f", "lavfi", "-i", f"color=c=black@0.0:s={w}x{h}:r={FPS}:d={dur},format=yuva420p,"
            f"drawbox=x={x}:y={y}:w={bw}:h={bh}:color={color}@1.0:t=fill:replace=1",
            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-deadline", "realtime", "-cpu-used", "8",
            "-auto-alt-ref", "0"], out)
    need(streams(out, "video")[0].get("tags", {}).get("alpha_mode") == "1", f"{out}: no alpha")


FIN_OVERLAYS = [("001_box_2.0s.webm", 2.0, 2.0, "red"), ("002_box_5.5s.webm", 5.5, 1.5, "green")]
OV_BOX = (220, 190, 200, 100)       # in the 640x480 overlay; scale guard puts it at x 735-1185, y 427-652
BOX_REGION = "300:150:810:465"      # inside the box in 1920x1080 output
CLEAR_REGION = "200:200:290:50"     # transparent part of the overlay itself (not the pad)


def fx_fin(ctx):
    # the finalize base: video-edit's output, plus a global tag that -map_metadata 0 must keep
    run(["ffmpeg", "-v", "error", "-y", "-i", ctx.p("edit", "video-work/edited.mp4"), "-c", "copy",
         "-metadata", f"comment={BASE_TAG}", ctx.p("fin", "video-work/edited.mp4")])
    os.makedirs(ctx.p("fin", "video-work/overlays"), exist_ok=True)
    for name, _, dur, color in FIN_OVERLAYS:
        alpha_webm(ctx.p("fin", f"video-work/overlays/{name}"), 640, 480, dur, OV_BOX, color)
    return "edited.mp4 (+comment tag), 2 VP9-alpha overlays standing in for Remotion renders"


EX_OVERLAYS = [("001_counter_12.5s.webm", 12.5, 5.5, "red"), ("002_flowchart_45.2s.webm", 45.2, 8.0, "green"),
               ("003_quote_120.0s.webm", 120.0, 4.0, "blue")]


def fx_example(ctx):
    ff_gen(["-filter_complex", f"smptehdbars=s=1920x1080:r={FPS}:d=125[bg];testsrc2=s=320x180:r={FPS}:d=125[fg];"
            "[bg][fg]overlay=x=1500:y=40,format=yuv420p[v];sine=f=440:r=48000:d=125,volume=0.3[a]",
            "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac"],
           ctx.p("example", "video-work/edited.mp4"))
    os.makedirs(ctx.p("example", "video-work/overlays"), exist_ok=True)
    for name, _, dur, color in EX_OVERLAYS:
        alpha_webm(ctx.p("example", f"video-work/overlays/{name}"), 960, 540, dur, (380, 220, 200, 100), color)
    return "125 s base and the three overlays the doc's example names"


def fx_ramp(ctx):
    os.makedirs(ctx.p("ramp", "video-work"), exist_ok=True)
    return "work folder for SKILL.md's colour step on the grey ramp"


def fx_quiet(ctx):
    run(["ffmpeg", "-v", "error", "-y", "-i", ctx.p("fin", "video-work/assembled.mp4"), "-c:v", "copy",
         "-af", "volume=-6dB", "-c:a", "aac", "-b:a", "192k", ctx.p("fin", "video-work/quiet.mp4")])
    return "assembled.mp4 6 dB quieter, so the correction pass has work to do"


# ---------------------------------------------------------------------------------------------
# checks (each returns a short note for the PASS line)
# ---------------------------------------------------------------------------------------------

def chk_version(tool):
    def c(r, ctx):
        need(r.out.startswith(f"{tool} version"), f"unexpected output: {r.out[:60]!r}")
        return r.out.split("\n")[0][:40]
    return c


def chk_dirs(*rels):
    def c(r, ctx):
        for rel in rels:
            need(os.path.isdir(r.p(rel)), f"{rel} not created")
        return f"{len(rels)} folder(s)"
    return c


def chk_probe_clip(store):
    def c(r, ctx):
        j = json.loads(r.out)
        need(j.get("streams"), "no streams in the JSON on stdout")
        v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
        need(v["codec_name"] == "h264", f"video codec {v['codec_name']}")
        if store:
            ctx.vals["DURATION"], ctx.vals["FPS"] = j["format"]["duration"], v["r_frame_rate"]
        return f"{v['width']}x{v['height']} {v['r_frame_rate']} fps, {float(j['format']['duration']):.2f} s"
    return c


def chk_probe_file(rel, w, h):
    def c(r, ctx):
        j = json.load(open(r.p(rel)))
        v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
        need((v["width"], v["height"]) == (w, h), f"{rel}: {v['width']}x{v['height']}")
        return f"{rel} {w}x{h}"
    return c


def chk_wav(rel, dur):
    def c(r, ctx):
        a = streams(r.p(rel), "audio")[0]
        need((a["codec_name"], int(a["sample_rate"]), a["channels"]) == ("pcm_s16le", 16000, 1),
             f"{rel}: {a['codec_name']} {a['sample_rate']} Hz {a['channels']} ch")
        got = decoded(r.p(rel))["a_s"]
        need(abs(got - dur) < 0.05, f"{rel}: {got:.3f} s of audio, expected {dur} s")
        return f"pcm_s16le 16 kHz mono, {got:.2f} s"
    return c


def silences(text):
    st = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", text)]
    en = [float(x) for x in re.findall(r"silence_end:\s*(-?[\d.]+)", text)]
    return list(zip(st, en))


def chk_silencedetect(r, ctx):
    got = silences(r.out)
    need(len(got) == len(GAPS) and all(abs(a - x) < 0.05 and abs(b - y) < 0.05 for (a, b), (x, y) in zip(got, GAPS)),
         f"silences {got}, expected {GAPS}")
    return f"{len(got)} silences at {[round(a, 2) for a, _ in got]}"


def chk_parse_silence(r, ctx):
    stats = json.loads(r.out.strip().splitlines()[-1])
    need(stats["total_silences"] == len(GAPS) and stats["total_segments"] == len(KEPT),
         f"parse_silence printed {stats}")
    need(abs(stats["removed_duration"] - (CLIP_S - KEPT_S)) < 0.02, f"removed {stats['removed_duration']} s")
    segmap = json.load(open(r.p("video-work/segment_map.json")))
    need(all(abs(s["start"] - a) < 0.01 and abs(s["end"] - b) < 0.01 for s, (a, b) in zip(segmap, KEPT)),
         f"segment_map {segmap}, expected {KEPT}")
    listing = open(r.p("video-work/segments.txt")).read()
    need(listing.count(f"file '{ctx.p('src', 'clip.mp4')}'") == len(KEPT), "segments.txt does not name the input")
    return f"{len(KEPT)} segments kept, {stats['removed_duration']} s removed"


def chk_concat(rel):
    def c(r, ctx):
        out, src = r.p(rel), ctx.p("src", "clip.mp4")
        video_ok(out, 1920, 1080)
        note = sync(out, expect_s=KEPT_S)
        # each cut keeps PAD of silence on both sides: 2 x PAD of silence per cut, nothing more
        got = silences(subprocess.run(["ffmpeg", "-i", out, "-af", "silencedetect=noise=-30dB:d=0.1",
                                       "-f", "null", "-"], capture_output=True, text=True).stderr)
        cuts = [KEPT[0][1] - KEPT[0][0], KEPT[0][1] - KEPT[0][0] + KEPT[1][1] - KEPT[1][0]]
        need(len(got) == len(cuts) and all(abs((b - a) - 2 * PAD) < 0.05 and abs((a + b) / 2 - t) < 0.05
                                           for (a, b), t in zip(got, cuts)),
             f"silence in output {[(round(a, 2), round(b, 2)) for a, b in got]}, expected {2 * PAD:.2f} s at {cuts}")
        # picture after each cut is the source moment the segment map says
        for (s0, e0), t_out in ((KEPT[1], cuts[0]), (KEPT[2], cuts[1])):
            shows(frame(out, t_out + 0.5), src, s0 + 0.5, f"{rel} at {t_out + 0.5:.2f} s")
        need(faststart(out), f"{rel}: moov after mdat despite +faststart")
        return note + f", {len(cuts)} cuts of {2 * PAD:.2f} s silence"
    return c


def chk_remap(r, ctx):
    t = json.load(open(r.p("video-work/transcript.json")))
    want = [(0.5, 2.8), (3.5, 5.8), (6.7, 8.9)]
    got = [(s["start"], s["end"]) for s in t["segments"]]
    need(len(got) == 3 and all(abs(a - x) < 0.01 and abs(b - y) < 0.01 for (a, b), (x, y) in zip(got, want)),
         f"remapped segments {got}, expected {want}")
    need(abs(t["duration"] - KEPT_S) < 0.01, f"duration {t['duration']}, expected {KEPT_S}")
    return f"segments now {got}"


def template_regex(tpl, values):
    parts = re.split(r"(\{[^{}]+\})", tpl)
    return "".join(re.escape(values[p]) if p in values else "[^']+" if p.startswith("{") else re.escape(p)
                   for p in parts)


def chk_zoom_plan(labels, starts, w, h, centre):
    def c(r, ctx):
        stats = json.loads(r.out.strip().splitlines()[-1])
        plan = json.load(open(r.p("video-work/zoom_plan.json")))
        need([e["label"] for e in plan] == labels, f"plan labels {[e['label'] for e in plan]}, expected {labels}")
        need(all(abs(e["start"] - s) < 0.01 for e, s in zip(plan, starts)), f"plan starts {[e['start'] for e in plan]}")
        need(all(abs(e["cx"] - centre[0]) < 0.01 and abs(e["cy"] - centre[1]) < 0.01 for e in plan), "plan not face-centred")
        need(stats["zoom_changes"] == len(labels) - 1, f"zoom_changes {stats['zoom_changes']}")
        vf = open(r.p("video-work/zoom_filter.txt")).read()
        tpl = ctx.texts["edit/zoom-filter-shape"].strip()
        rx = template_regex(tpl, {"{FPS}": ctx.vals.get("FPS", f"{FPS}/1"), "{W}": str(w), "{H}": str(h)})
        need(re.fullmatch(rx, vf), f"zoom_filter.txt does not have the documented shape: {vf[:90]}…")
        ctx.vals[f"plan@{r.cwd}"] = plan
        return f"{len(plan)} entries {labels}, filter matches ffmpeg-chains.md"
    return c


def zoom_ref(src, t, w, h, z, centre):
    """Independent reference for zoom level z at t: a fixed numeric crop of the source."""
    size = thumb_size(w, h)
    if z == 1.0:
        return frame(src, t, size=size)
    return frame(src, t, crop=crop_box(w, h, w / z, h / z, *centre), size=size)


def chk_zoom_apply(w, h, centre, levels=None):
    def c(r, ctx):
        out, src = r.p("video-work/zoomed.mp4"), r.p("video-work/silence_removed.mp4")
        video_ok(out, w, h)
        need(decoded(out)["v_frames"] == decoded(src)["v_frames"],
             f"{decoded(out)['v_frames']} frames, source has {decoded(src)['v_frames']}")
        need(stream_md5(out, "a") == stream_md5(src, "a"), "audio not stream-copied")
        note = sync(out)
        plan = levels or ctx.vals[f"plan@{r.cwd}"]
        zooms = sorted({e["zoom"] for e in plan})
        size = thumb_size(w, h)
        last = decoded(src)["v_s"] - FRAME
        for e in plan:
            # just after the 2-frame ease, the middle, and just before the next change: a level that
            # starts early or ends late shows up at the edges of the neighbouring section
            s0, e0 = e["start"], min(e["end"], last)
            for t in sorted({round((s0 + 3 * FRAME) * FPS) / FPS, round((s0 + e0) / 2 * FPS) / FPS,
                             round((e0 - 2 * FRAME) * FPS) / FPS}):
                img = frame(out, t, size=size)
                scores = {z: mad(img, zoom_ref(src, t, w, h, z, centre)) for z in zooms}
                best = min(scores, key=scores.get)
                need(best == e["zoom"] and scores[best] < 6,
                     f"at {t:.2f} s the picture matches zoom {best} (mad {scores}), plan says {e['zoom']}")
        return note + f", zoom {[e['zoom'] for e in plan]} only inside the planned sections"
    return c


def chk_static_zoom(r, ctx):
    out, src = r.p("video-work/static_zoom.mp4"), r.p("video-work/silence_removed.mp4")
    is_420(out)
    size = thumb_size(1920, 1080)
    img = frame(out, 1.0, size=size)
    ref = frame(src, 1.0, crop=crop_box(1920, 1080, 1920 / 1.3, 1080 / 1.3, *FACE), size=size)
    plain = frame(src, 1.0, size=size)
    need(mad(img, ref) < 3 and mad(img, plain) > 2 * mad(img, ref),
         f"static zoom does not match the clamped 1.3x crop (mad {mad(img, ref):.2f} vs plain {mad(img, plain):.2f})")
    return f"1.3x crop at the clamped face position (mad {mad(img, ref):.2f})"


def chk_crop_timevarying(r, ctx):
    # what the bad variant claims: no zoom for t < 5 s
    out, src = r.p("video-work/crop_tv.mp4"), r.p("video-work/silence_removed.mp4")
    size = thumb_size(1920, 1080)
    img, plain = frame(out, 1.0, size=size), frame(src, 1.0, size=size)
    need(mad(img, plain) < 3, f"time-varying crop zoomed at 1.0 s (mad {mad(img, plain):.2f} vs the unzoomed source)")
    return "unzoomed at 1.0 s"


def same_av(out, src, w, h):
    video_ok(out, w, h)
    need(decoded(out)["v_frames"] == decoded(src)["v_frames"], "frame count changed")
    need(stream_md5(out, "a") == stream_md5(src, "a"), "audio not stream-copied")
    return sync(out)


def luma(raw):
    return sum(raw) / len(raw)


def chk_color(out_rel, in_rel):
    """On the pipeline clip: the picture changed and got brighter (the brightness lift)."""
    def c(r, ctx):
        out, src = r.p(out_rel), r.p(in_rel)
        note = same_av(out, src, 1920, 1080)
        a, b = frame(out, 2.0), frame(src, 2.0)
        need(luma(a) - luma(b) > 3, f"no brightness lift: mean luma {luma(b):.1f} -> {luma(a):.1f}")
        return note + f", mean luma {luma(b):.1f} -> {luma(a):.1f}"
    return c


def chk_color_ramp(out_rel):
    """On the grey ramp: shadows turn warm (R above B), mid-grey gets lighter, as the doc's table says."""
    def c(r, ctx):
        out, src = r.p(out_rel), ctx.p("src", "ramp.mp4")
        note = same_av(out, src, 640, 360)
        bins = lambda p: [tuple(x) for x in zip(*[iter(frame(p, 1.0, size=(10, 1), fmt="rgb24",
                                                         vf_pre="scale=10:1:flags=area"))] * 3)]
        a, b = bins(out), bins(src)
        warm = [(o[0] - o[2]) - (i[0] - i[2]) for o, i in zip(a[:2], b[:2])]
        need(min(warm) >= 4, f"shadows not warmer: R-B change {warm} in the two darkest grey bins")
        need(a[4][1] - b[4][1] >= 5, f"mid-grey not lifted: {b[4]} -> {a[4]}")
        return note + f", shadows R-B +{min(warm)}, mid-grey {b[4][1]} -> {a[4][1]}"
    return c


def chk_pass1(key):
    def c(r, ctx):
        j = loudnorm_json(open(r.p("video-work/loudnorm_pass1.txt")).read(), "loudnorm_pass1.txt")
        need(j["input_i"] < LUFS - 3, f"input measures {j['input_i']} LUFS: too close to target to prove pass 2")
        ctx.vals[key] = j
        return f"measured {j['input_i']} LUFS, {j['input_tp']} dBTP"
    return c


def pass2_env(key):
    def env(ctx):
        j = ctx.vals[key]
        return {"input_i": str(j["input_i"]), "input_tp": str(j["input_tp"]), "input_lra": str(j["input_lra"]),
                "input_thresh": str(j["input_thresh"]), "target_offset": str(j["target_offset"])}
    return env


def chk_deesser_error(r, ctx):
    log = open(r.p("video-work/loudnorm_bad.txt")).read()
    need(re.search(r"option 'm' to filter 'deesser'|\"m\" option value \"s\"", log),
         "failed, but not on the deesser option: " + " | ".join(log.strip().splitlines()[-3:]))
    return "rejects deesser m=s"


def chk_extract(r, ctx):
    j = json.loads(r.out)
    want = ctx.vals["pass1@edit"]
    need(all(abs(float(j[k]) - want[k]) < 1e-6 for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")),
         f"extracted {j}, pass 1 wrote {want}")
    return "same values as pass 1"


def chk_pass2(in_rel, w, h):
    def c(r, ctx):
        out, src = r.p("video-work/edited.mp4"), r.p(in_rel)
        video_ok(out, w, h, ar=48000)
        need(stream_md5(out, "v") == stream_md5(src, "v"), "video not stream-copied")
        note = sync(out)
        return note + ", " + on_target(loudness(out), "edited.mp4")
    return c


def chk_loud_stdout(r, ctx):
    return on_target(loudnorm_json(r.out, "stdout"), "stdout JSON")


def chk_oneliners(r, ctx):
    lines = r.out.strip().splitlines()
    j = json.loads("\n".join(lines[:-3]))
    need(j.get("streams"), "first one-liner printed no streams")
    need(abs(float(lines[-3]) - CLIP_S) < 0.01 and lines[-2].strip(",") == "1920,1080" and lines[-1] == f"{FPS}/1",
         f"one-liners printed {lines[-3:]}")
    return " / ".join(lines[-3:])


def jpgs(folder, prefix):
    return sorted(f for f in os.listdir(folder) if f.startswith(prefix) and f.endswith(".jpg"))


def chk_interval(folder_rel):
    return lambda r, ctx: _chk_interval(r.p(folder_rel), ctx)


def _chk_interval(folder, ctx):
    src = ctx.p("src", "clip.mp4")
    files = jpgs(folder, "interval_")
    want = [k * 5.0 for k in range(100) if k * 5.0 < CLIP_S - FRAME]
    need(len(files) == len(want), f"{len(files)} interval frames, expected {len(want)}")
    for n, f in enumerate(files, 1):
        need(f == f"interval_{n:04d}.jpg", f"frame numbering broken at {f}")
        # SKILL.md: interval_NNNN.jpg = (N − 1) × interval seconds (within a frame)
        shows(frame(os.path.join(folder, f)), src, (n - 1) * 5.0, f, tol_frames=1)
    return f"{len(files)} frames at {[(n - 1) * 5 for n in range(1, len(files) + 1)]} s"


def chk_scenes(folder_rel, times_rel):
    def c(r, ctx):
        folder, src = r.p(folder_rel), ctx.p("src", "clip.mp4")
        files = jpgs(folder, "scene_")
        times = [float(m) for m in re.findall(r"pts_time:\s*([\d.]+)", open(r.p(times_rel)).read())]
        need(len(times) == len(SCENE_CUTS) and all(abs(a - b) <= FRAME + 1e-3 for a, b in zip(times, SCENE_CUTS)),
             f"scene times {times}, expected {SCENE_CUTS}")
        need(files == [f"scene_{n:04d}.jpg" for n in range(1, len(times) + 1)],
             f"scene files {files} do not match the {len(times)} lines of the times file")
        for f, t in zip(files, times):
            shows(frame(os.path.join(folder, f)), src, t, f)
        return f"{len(files)} scene frames at {times} s"
    return c


def chk_targeted(ts):
    def c(r, ctx):
        folder, src = r.p("video-analysis/frames"), ctx.p("src", "clip.mp4")
        for t in range(max(ts - 3, 0), ts + 4):
            f = os.path.join(folder, f"target_{t}s.jpg")
            need(os.path.isfile(f), f"target_{t}s.jpg missing")
            shows(frame(f), src, float(t), f"target_{t}s.jpg")
        return f"target_{max(ts - 3, 0)}s … target_{ts + 3}s match the source"
    return c


AD_OUT = "./video-work/ads-20261213-143000"
AD_CUT = f"{AD_OUT}/base/30s_hook-pain.mp4"
AD_SEGS = [(0.5, 2.0), (4.2, 6.0)]


def chk_ad_base(rel):
    def c(r, ctx):
        out, src = r.p(rel), ctx.p("edit", "video-work/edited.mp4")
        video_ok(out, 1920, 1080, ar=48000)
        note = sync(out, expect_s=sum(e - s for s, e in AD_SEGS))
        first = AD_SEGS[0][1] - AD_SEGS[0][0]
        shows(frame(out, 0.5), src, AD_SEGS[0][0] + 0.5, f"{rel} at 0.5 s")
        shows(frame(out, first + 0.5), src, AD_SEGS[1][0] + 0.5, f"{rel} at {first + 0.5} s")
        steady = level(pcm(out, 0.5, 0.2))
        need(steady > 500, "no audio level to test the fades against")
        for t, what in ((0.0, "start"), (first - 0.01, "splice")):
            need(level(pcm(out, t, 0.02)) < 0.5 * steady, f"no fade at the {what} ({t:.2f} s)")
        return note + ", 2-frame fades at the start and the splice"
    return c


def chk_libass(r, ctx):
    need(re.search(r"^\s*\S+\s+ass\s+V->V", r.out, re.M), "this ffmpeg has no ass filter (libass)")
    return "ass filter present"


def ref_crop(src, t, src_w, src_h, ratio, cx, out_w, out_h):
    cw = src_h * ratio
    return frame(src, t, crop=crop_box(src_w, src_h, cw, src_h, cx, 0.5), size=thumb_size(out_w, out_h))


CAPTION_BOX = "640:100:220:1505"   # ASS Alignment 2 + MarginV 320 at 1080x1920: the line ends at y 1600
NO_CAPTION = "1080:1100:0:0"


def chk_platform(r, ctx):
    out, cut = r.p(f"{AD_OUT}/reels/30s_hook-pain.mp4"), r.p(AD_CUT)
    video_ok(out, 1080, 1920, ar=48000)
    note = sync(out, expect_s=decoded(cut)["v_s"])
    need(faststart(out), "moov after mdat despite +faststart")
    reframed = f"crop={crop_box(1920, 1080, 1080 * 9 / 16, 1080, 0.62, 0.5)},scale=1080:1920"
    top, top_ref = (frame(out, 1.0, crop=NO_CAPTION, size=(54, 55)),
                    frame(cut, 1.0, vf_pre=reframed, crop=NO_CAPTION, size=(54, 55)))
    need(mad(top, top_ref) < 4, f"crop is not at CX 0.62 (mad {mad(top, top_ref):.2f} above the captions)")
    cap, cap_ref = (frame(out, 1.0, crop=CAPTION_BOX, size=(128, 20), fmt="rgb24"),
                    frame(cut, 1.0, vf_pre=reframed, crop=CAPTION_BOX, size=(128, 20), fmt="rgb24"))
    need(mad(cap, cap_ref) > 20, f"no caption burned in at the bottom third (mad {mad(cap, cap_ref):.2f})")

    def orange(raw):   # brand.primary #E8620E, the power word's colour
        return sum(1 for i in range(0, len(raw), 3) if raw[i] > 170 and 50 < raw[i + 1] < 150 and raw[i + 2] < 90)
    need(orange(cap) >= orange(cap_ref) + 20, f"power word not in brand orange ({orange(cap)} vs {orange(cap_ref)} px)")
    return note + f", crop at CX 0.62, caption burned in with {orange(cap)} orange px"


def chk_reframe(rel, src_key, src_w, src_h, out_w, out_h, ratio=None):
    def c(r, ctx):
        out, src = r.p(rel), (r.p(AD_CUT) if src_key == "cut" else ctx.p("src", "portrait.mp4"))
        video_ok(out, out_w, out_h, ar=48000)
        note = sync(out, expect_s=decoded(src)["v_s"])
        need(faststart(out), "moov after mdat despite +faststart")
        size = thumb_size(out_w, out_h)
        img = frame(out, 1.0, size=size)
        if ratio:
            ref = ref_crop(src, 1.0, src_w, src_h, ratio, 0.62, out_w, out_h)
        else:  # scale to fit + pad: build the reference the long way round
            sw = round(out_h * src_w / src_h / 2) * 2 if src_w / src_h < out_w / out_h else out_w
            sh = out_h if sw != out_w else round(out_w * src_h / src_w / 2) * 2
            ref = frame(src, 1.0, vf_pre=f"scale={sw}:{sh},pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2", size=size)
        need(mad(img, ref) < 4, f"picture does not match the expected framing (mad {mad(img, ref):.2f})")
        return note + f", {out_w}x{out_h} framing matches"
    return c


def chk_fin_probe(r, ctx):
    j = json.loads(r.out)
    v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
    ctx.vals["W"], ctx.vals["H"] = v["width"], v["height"]
    return f"base {v['width']}x{v['height']}"


def chk_overlay_duration(r, ctx):
    need(abs(float(r.out.strip()) - FIN_OVERLAYS[0][2]) < 0.05, f"duration {r.out.strip()}, expected {FIN_OVERLAYS[0][2]}")
    return f"{r.out.strip()} s"


def overlays_of(ctx, key):
    """Step 1's inventory: NNN_type_STARTs.webm, START from the name, duration from ffprobe."""
    out = []
    for name in sorted(os.listdir(ctx.p(key, "video-work/overlays"))):
        m = re.fullmatch(r"\d{3}_[a-z]+_([\d.]+)s\.webm", name)
        need(m, f"overlay name {name} does not follow NNN_type_STARTs.webm")
        dur = float(info(ctx.p(key, f"video-work/overlays/{name}"))["format"]["duration"])
        out.append({"name": name, "start_time": float(m.group(1)), "duration": dur})
    return out


def chain_from_pattern(ctx, key):
    """SKILL.md Step 3's two-line pattern, instantiated per overlay in timeline order."""
    l1, l2 = [x.strip().rstrip(";") for x in ctx.texts["fin/pattern"].strip().split("\n")]
    W, H, lines = str(ctx.vals["W"]), str(ctx.vals["H"]), []
    ovs = overlays_of(ctx, key)
    for k, o in enumerate(ovs, 1):
        start, end = str(o["start_time"]), str(o["start_time"] + o["duration"])
        prev = "0:v" if k == 1 else f"tmp{k - 1}"
        out = f"tmp{k}" if k < len(ovs) else "final_video"
        for line in (l1, l2):
            lines.append(line.replace("[K:v]", f"[{k}:v]").replace("[ovK]", f"[ov{k}]").replace("[tmpK]", f"[{out}]")
                         .replace("{prev}", prev).replace("{START}", start).replace("{END}", end)
                         .replace("{W}", W).replace("{H}", H))
    return ";\n".join(lines)


def py_pseudocode(step, ctx):
    ovs = overlays_of(ctx, "fin")
    ns = {"overlays": ovs, "W": ctx.vals["W"], "H": ctx.vals["H"]}
    exec(step.text, ns)
    want = chain_from_pattern(ctx, "fin")
    need(ns["filter_complex"] == want, f"pseudocode builds\n{ns['filter_complex']}\nSKILL.md's pattern gives\n{want}")
    return f"pseudocode chain == SKILL.md pattern ({len(ovs)} overlays)"


def py_copies_agree(step, ctx):
    """overlay-assembly.md repeats SKILL.md's overlay pattern and shows pieces of it; they must agree,
    or a reader copying the reference gets a chain the skill never runs."""
    t, flat = ctx.texts, lambda x: "".join(x.split())
    pattern = flat(t["fin/pattern"])
    need(flat(t["fin/pattern-copy"]).replace("{START_K}", "{START}").replace("{END_K}", "{END}") == pattern,
         "overlay-assembly.md's 'Pattern for N Overlays' differs from SKILL.md Step 3's pattern")
    body = lambda x: re.sub(r"^\[[^\]]+\]|\[[^\]]+\];?$", "", flat(x))
    need(body(t["fin/fragment-scale"]) in pattern, "the 'Overlay Scale' fragment is not part of the overlay pattern")
    need(body(t["fin/fragment-eof"]) in pattern, "the 'eof_action Usage' fragment is not part of the overlay pattern")
    broll = flat(STEP["fin/broll"].text)
    need(body(t["fin/fragment-broll-scale"]) in broll, "the 'B-roll Scale' fragment is not part of the B-roll pattern")
    return "reference copy and 3 fragments match the runnable patterns"


def color_rgb(name):
    return {"red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255)}[name]


def box_shows(path, t, color, what):
    r, g, b = rgb_mean(frame(path, t, crop=BOX_REGION, size=(30, 15), fmt="rgb24"))
    want = color_rgb(color)
    need(all(abs(x - y) < 40 for x, y in zip((r, g, b), want)),
         f"{what}: box region is ({r:.0f},{g:.0f},{b:.0f}) at {t} s, expected {color} {want}")


def control_encode(base):
    """The base through the documented encoder settings with nothing composited. Outside the overlay
    windows the assembled frames match it exactly (measured mad <= 0.03; the smallest overlay on screen
    gives 2.2), so a threshold of 0.5 catches anything composited outside its window."""
    out = base[:-4] + "_control.mp4"
    if not os.path.isfile(out):
        run(["ffmpeg", "-v", "error", "-y", "-i", base, "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             "-pix_fmt", "yuv420p", out])
    return out


def outside(windows, length, margin=0.5):
    """One time in each stretch no window covers: before the first, between each pair, after the last."""
    edges, ts, prev = sorted(windows), [], 0.0
    for s, e in edges + [(length, length)]:
        lo, hi = (prev + margin if prev else 0.0), s - margin
        if hi > lo:
            ts.append(round((lo + hi) / 2 * FPS) / FPS)
        prev = max(prev, e)
    return ts


def chk_assembled(rel, base_rel, overlays, clear_region, broll=None):
    def c(r, ctx):
        out, base = r.p(rel), r.p(base_rel)
        W, H = ctx.vals.get("W", 1920), ctx.vals.get("H", 1080)
        video_ok(out, W, H)
        need(decoded(out)["v_frames"] == decoded(base)["v_frames"],
             f"{decoded(out)['v_frames']} frames, base has {decoded(base)['v_frames']}")
        need(stream_md5(out, "a") == stream_md5(base, "a"), "audio not stream-copied from the base")
        note = sync(out)
        ctrl = control_encode(base)
        for name, start, dur, color in overlays:
            t = start + dur / 2
            box_shows(out, t, color, name)
            a, b = frame(out, t, crop=clear_region, size=(40, 40)), frame(ctrl, t, crop=clear_region, size=(40, 40))
            need(mad(a, b) < 0.5, f"{name}: transparent area does not show the video at {t} s (mad {mad(a, b):.2f} vs control)")
        windows = [(s, s + d) for _, s, d, _ in overlays] + ([broll[:2]] if broll else [])
        free = outside(windows, decoded(base)["v_s"])
        for t in free:
            d = mad(frame(out, t), frame(ctrl, t))
            need(d < 0.5, f"picture changed outside every overlay window ({t} s, mad {d:.2f} vs control)")
        if broll:
            bs, be, bsrc = broll
            t = (bs + be) / 2
            ref = frame(ctx.p("src", "broll.mp4"), t - bs, vf_pre=f"scale={W}:-2,crop={W}:{H}")
            a = frame(out, t)
            need(mad(a, ref) < 4 and mad(a, frame(ctrl, t)) > 10,
                 f"B-roll not shown at {t} s (mad to broll {mad(a, ref):.2f}, to control {mad(a, frame(ctrl, t)):.2f})")
        return note + (f", {len(overlays)} overlay(s){' + B-roll' if broll else ''} only in their windows "
                       f"(control matched at {len(free)} times)")
    return c


def chk_check_frame(r, ctx):
    shows(frame(r.p("video-work/check_001.jpg")), r.p("video-work/assembled.mp4"), 3.0, "check_001.jpg")
    return "check_001.jpg is the 3.0 s frame"


def chk_broll(r, ctx):
    out, base = r.p("video-work/broll_test.mp4"), r.p("video-work/edited.mp4")
    video_ok(out, 1920, 1080)
    need(decoded(out)["v_frames"] == decoded(base)["v_frames"], "B-roll changed the frame count")
    need(stream_md5(out, "a") == stream_md5(base, "a"), "audio not stream-copied")
    note = sync(out)
    ctrl = control_encode(base)
    ref = frame(ctx.p("src", "broll.mp4"), 1.5, vf_pre="scale=1920:-2,crop=1920:1080")
    mid, fade = frame(out, 5.5), frame(out, 4.25)
    need(mad(mid, ref) < 4, f"B-roll not full-frame at 5.5 s (mad {mad(mid, ref):.2f})")
    for t in outside([(4.0, 7.0)], decoded(base)["v_s"]):
        d = mad(frame(out, t), frame(ctrl, t))
        need(d < 0.5, f"picture changed outside the B-roll window ({t} s, mad {d:.2f} vs control)")
    need(mad(fade, ref) > 5 and mad(fade, frame(ctrl, 4.25)) > 5, "no fade: 4.25 s is not a mix of base and B-roll")
    return note + ", B-roll only in 4.0-7.0 s, alpha fades at its edges"


def chk_quiet_measure(r, ctx):
    j = loudnorm_json(r.out, "stdout")
    need(abs(j["input_i"] - LUFS) > 3, f"quiet.mp4 measures {j['input_i']}: the correction test needs an off-target input")
    ctx.vals["quiet"] = j
    return f"off target as intended: {j['input_i']} LUFS"


def quiet_env(ctx):
    j = ctx.vals["quiet"]
    return {"I_IN": str(j["input_i"]), "TP_IN": str(j["input_tp"]), "LRA_IN": str(j["input_lra"]),
            "THR_IN": str(j["input_thresh"]), "OFFSET": str(j["target_offset"])}


def chk_loud_fix(r, ctx):
    out, src = r.p("video-work/loudness_fixed.mp4"), r.p("video-work/quiet.mp4")
    video_ok(out, 1920, 1080, ar=48000)
    need(stream_md5(out, "v") == stream_md5(src, "v"), "video not stream-copied")
    return sync(out) + ", " + on_target(loudness(out), "loudness_fixed.mp4")


def chk_final(rel, chapters):
    def c(r, ctx):
        out, src = r.p(rel), r.p("video-work/assembled.mp4")
        video_ok(out, 1920, 1080, data_max=1 if chapters else 0)
        need(stream_md5(out, "v") == stream_md5(src, "v") and stream_md5(out, "a") == stream_md5(src, "a"),
             "streams not copied unchanged")
        note = sync(out, expect_s=decoded(src)["v_s"])
        t = tags(out)
        for k, v in (("title", TITLE), ("description", DESCRIPTION), ("date", TODAY), ("comment", BASE_TAG)):
            need(t.get(k) == v, f"tag {k} = {t.get(k)!r}, expected {v!r} (tags: {sorted(t)})")
        ch = info(out)["chapters"]
        if chapters:
            got = [(round(float(c["start_time"]), 2), c["tags"].get("title")) for c in ch]
            need(got == chapters, f"chapters {got}, expected {chapters}")
        else:
            need(not ch, f"{len(ch)} chapters in a file written without them")
        need(faststart(out), "moov after mdat despite +faststart")
        return note + f", tags kept, {len(ch)} chapters"
    return c


FIN_CHAPTERS = [(0.0, "Introduction"), (4.0, "Main Topic")]


def chk_final_probe(r, ctx):
    j = json.loads(r.out)
    t = {k.lower(): v for k, v in j["format"].get("tags", {}).items()}
    need(t.get("title") == TITLE and t.get("description") == DESCRIPTION and t.get("date") == TODAY, f"tags {t}")
    need(len(j.get("chapters", [])) == len(FIN_CHAPTERS), f"{len(j.get('chapters', []))} chapters")
    return f"title, description, date, {len(j['chapters'])} chapters"


def chk_json_streams(r, ctx):
    need(json.loads(r.out).get("streams"), "no streams in JSON")
    return "JSON with streams"


def chk_two_formats(r, ctx):
    docs = [json.loads(x) for x in re.findall(r"^\{.*?^\}", r.out, re.M | re.S)]
    need(len(docs) == 2 and all("format" in d for d in docs), "expected two JSON format blocks")
    d = [float(x["format"]["duration"]) for x in docs]
    return f"durations {d[0]:.2f} / {d[1]:.2f} s"


def chk_grep(word):
    def c(r, ctx):
        need(word in r.out, f"{word} not listed")
        return f"{word} listed"
    return c


def chk_example(r, ctx):
    ctx.vals["W"], ctx.vals["H"] = 1920, 1080
    return chk_assembled("video-work/assembled.mp4", "video-work/edited.mp4", EX_OVERLAYS, "200:200:40:300",
                         broll=(80.0, 84.0, "broll"))(r, ctx)


# ---------------------------------------------------------------------------------------------
# the table: one row per documented command, in run order
# ---------------------------------------------------------------------------------------------

E, EC = "skills/video-edit/SKILL.md", "skills/video-edit/ffmpeg-chains.md"
AN = "skills/video-analyze/SKILL.md"
AD, DM, DC = "skills/video-ad/SKILL.md", "skills/video-ad/dr-marketing.md", "skills/video-ad/cut-structures.md"
FI, FA = "skills/video-finalize/SKILL.md", "skills/video-finalize/overlay-assembly.md"

LOUD_PASS1 = r"""ffmpeg -hide_banner -i "$CURRENT_VIDEO" -af "${CHAIN}loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2> ./video-work/loudnorm_pass1.txt"""
LOUD_PASS2 = r"""ffmpeg -i "$CURRENT_VIDEO" -af "${CHAIN}loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${input_i}:measured_tp=${input_tp}:measured_lra=${input_lra}:measured_thresh=${input_thresh}:offset=${target_offset}:linear=true" \
  -c:v copy -c:a aac -b:a 192k -ar 48000 -movflags +faststart ./video-work/edited.mp4"""
LOUD_VERIFY = r"""ffmpeg -hide_banner -i ./video-work/edited.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p'"""
ZOOM_PLAN = r""""$PY" "${CLAUDE_SKILL_DIR}/scripts/zoom_plan.py" "$CFG" "$CONTENT_TYPE" "$FPS""" '"'
COLOR = r"""ffmpeg -i "$CURRENT_VIDEO" \
  -vf "colorbalance=rs=0.05:bs=-0.05,curves=master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart ./video-work/color_corrected.mp4"""
ZOOM_APPLY = r"""ffmpeg -i ./video-work/silence_removed.mp4 -vf "$(cat ./video-work/zoom_filter.txt)" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart ./video-work/zoomed.mp4"""
FINAL = r"""ffmpeg -y -i ./video-work/assembled.mp4 -i ./video-work/chapters.ffmeta \
  -map 0 -map_metadata 0 -map_chapters 1 -c copy \
  -metadata title="…" -metadata description="…" -metadata date="YYYY-MM-DD" \
  -movflags +faststart ./video-work/final.mp4"""
FINAL_SUBS = [('title="…"', f'title="{TITLE}"'), ('description="…"', f'description="{DESCRIPTION}"'),
              ('date="YYYY-MM-DD"', f'date="{TODAY}"')]
REFRAME = 'ffmpeg -v error -y -i "{src}" -vf "{text}" {encode} "{out}"'
CHAIN_ENV = lambda ctx: {"CHAIN": ctx.texts["edit/chain"].strip()}
SRC_CLIP = lambda ctx: {"INPUT_FILE": ctx.p("src", "clip.mp4")}
VENV = "faster-whisper/mediapipe/OpenCV need the video venv: out of scope"

STEPS = [
    Step("fixture/sources", kind="fixture", fn=fx_sources),

    # ---- video-edit ------------------------------------------------------------------------
    Step("edit/version-ffmpeg", f"{E}:40", "ffmpeg -version", where="edit", check=chk_version("ffmpeg")),
    Step("edit/version-ffprobe", f"{E}:40", "ffprobe -version", where="edit", check=chk_version("ffprobe")),
    Step("edit/venv", f"{E}:45", kind="skip", quote='uv venv --python', why="uv venv + pip installs: " + VENV),
    Step("edit/mkdir", f"{E}:67", "mkdir -p ./video-work", where="edit", check=chk_dirs("video-work")),
    Step("edit/probe", f"{E}:73", r"""ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE""" '"',
         where="edit", env=SRC_CLIP, check=chk_probe_clip(store=True)),
    Step("edit/detect-content", f"{E}:79", kind="skip", quote='scripts/detect_content.py', why="detect_content.py: " + VENV),
    Step("edit/transcribe", f"{E}:97", kind="skip", quote='scripts/transcribe.py', why="transcribe.py: " + VENV + "; a synthetic transcript stands in"),
    Step("edit/api-audio", f"{E}:103", r"""ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-work/audio.wav""",
         where="edit", env=SRC_CLIP, check=chk_wav("video-work/audio.wav", CLIP_S)),
    Step("edit/api-curl", f"{E}:104", kind="skip", quote='curl -s https://api.openai.com/v1/audio/transcriptions', why="OpenAI Whisper API: network and billed"),
    Step("edit/silencedetect-ref", f"{EC}:20",
         r"""ffmpeg -i "$INPUT" -af "silencedetect=noise=-30dB:d=0.5" -f null - 2>&1 | grep "silence_""" '"',
         where="edit", env=lambda ctx: {"INPUT": ctx.p("src", "clip.mp4")}, check=chk_silencedetect),
    Step("edit/silence-parse", f"{E}:118", r"""ffmpeg -i "$INPUT_FILE" -af "silencedetect=noise=${SILENCE_THRESHOLD}dB:d=${MIN_GAP}" -f null - 2>&1 \
  | grep "silence_" \
  | "$PY" "${CLAUDE_SKILL_DIR}/scripts/parse_silence.py" "$PAUSE_PAD" "$DURATION" "$INPUT_FILE""" '"',
         where="edit", needs=["edit/probe"], check=chk_parse_silence,
         env=lambda ctx: {**SRC_CLIP(ctx), "SILENCE_THRESHOLD": str(CFG["silence_removal"]["threshold_db"]),
                          "MIN_GAP": str(CFG["silence_removal"]["min_gap_s"]), "PAUSE_PAD": str(PAD),
                          "DURATION": ctx.vals["DURATION"]}),
    Step("edit/concat", [f"{E}:127", f"{EC}:53"], r"""ffmpeg -f concat -safe 0 -segment_time_metadata 1 -i ./video-work/segments.txt \
  -vf "select=concatdec_select" -af "aselect=concatdec_select,aresample=async=1" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart \
  ./video-work/silence_removed.mp4""", where="edit", needs=["edit/silence-parse"],
         check=chk_concat("video-work/silence_removed.mp4")),
    Step("edit/concat-without-select", f"{EC}:63", kind="control", expect="check", quote="the demuxer does not cut exactly",
         text=r"""ffmpeg -f concat -safe 0 -i ./video-work/segments.txt \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart ./video-work/concat_plain.mp4""",
         where="edit", needs=["edit/silence-parse"], check=chk_concat("video-work/concat_plain.mp4")),
    Step("edit/fx-transcript", kind="fixture", fn=fx_edit_transcript),
    Step("edit/remap", f"{E}:131", r""""$PY" "${CLAUDE_SKILL_DIR}/scripts/remap_timestamps.py"   # transcript.json → post-cut timeline""",
         where="edit", needs=["edit/silence-parse", "edit/fx-transcript"], check=chk_remap),
    Step("edit/detect-faces", f"{E}:142", kind="skip", quote='scripts/detect_faces.py', why="detect_faces.py: " + VENV + "; synthetic face_data.json stands in"),
    Step("edit/fx-faces", kind="fixture", fn=fx_edit_faces),
    Step("edit/zoom-filter-shape", f"{EC}:76", kind="text",
         text="fps={FPS},zoompan=z='{zoom(it)}':x='({cx(it)})*iw-iw/zoom/2':y='({cy(it)})*ih-ih/zoom/2':d=1:s={W}x{H}:fps={FPS}"),
    Step("edit/zoom-plan", f"{E}:150", ZOOM_PLAN, where="edit", needs=["edit/remap", "edit/fx-faces"],
         env=lambda ctx: {"CONTENT_TYPE": "talking_head", "FPS": ctx.vals["FPS"]},
         check=chk_zoom_plan(["normal", "punched_in", "tight"], [0.0, 3.5, 6.7], 1920, 1080, FACE)),
    Step("edit/zoom-static", f"{EC}:95",
         r"""crop=iw/1.3:ih/1.3:min(max(cx*iw-iw/1.3/2\,0)\,iw-iw/1.3):min(max(cy*ih-ih/1.3/2\,0)\,ih-ih/1.3),scale={W}:{H}""",
         subs=[("cx*iw", f"{FACE[0]}*iw"), ("cy*ih", f"{FACE[1]}*ih"), ("{W}", "1920"), ("{H}", "1080")],
         wrap='ffmpeg -v error -y -i ./video-work/silence_removed.mp4 -vf "{text}" -c:v libx264 -preset ultrafast -pix_fmt yuv420p -an ./video-work/static_zoom.mp4',
         where="edit", needs=["edit/concat"], check=chk_static_zoom),
    Step("edit/zoom-apply", f"{E}:156", ZOOM_APPLY, where="edit", needs=["edit/zoom-plan", "edit/concat"],
         check=chk_zoom_apply(1920, 1080, FACE)),
    Step("edit/crop-time-expression", f"{EC}:88", kind="control", expect="check", quote="crop evaluates `w`/`h` only at configuration",
         text=r"""ffmpeg -v error -y -i ./video-work/silence_removed.mp4 -vf "crop=w='if(between(t,0,5),iw,iw/1.3)':h='if(between(t,0,5),ih,ih/1.3)',scale=1920:1080" -c:v libx264 -preset ultrafast -pix_fmt yuv420p -an ./video-work/crop_tv.mp4""",
         where="edit", needs=["edit/concat"], check=chk_crop_timevarying),
    Step("edit/color", f"{E}:165", COLOR,
         where="edit", env={"CURRENT_VIDEO": "./video-work/zoomed.mp4"}, needs=["edit/zoom-apply"],
         check=chk_color("video-work/color_corrected.mp4", "video-work/zoomed.mp4")),
    Step("edit/color-without-yuv420p", f"{E}:170", kind="control", expect="check", quote="libx264 writes 4:4:4 H.264",
         text=COLOR.replace(" -pix_fmt yuv420p", "").replace("color_corrected.mp4", "color_444.mp4"),
         where="edit", env={"CURRENT_VIDEO": "./video-work/zoomed.mp4"}, needs=["edit/zoom-apply"],
         check=chk_color("video-work/color_444.mp4", "video-work/zoomed.mp4")),
    Step("ramp/fx", kind="fixture", fn=fx_ramp),
    Step("ramp/color", f"{E}:165", COLOR, where="ramp", needs=["ramp/fx"],
         env=lambda ctx: {"CURRENT_VIDEO": ctx.p("src", "ramp.mp4")}, check=chk_color_ramp("video-work/color_corrected.mp4")),
    Step("edit/color-ref", f"{EC}:103", r"""ffmpeg -i "$INPUT" \
  -vf "colorbalance=rs=0.05:bs=-0.05,curves=master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05" \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart "$OUTPUT""" '"',
         where="edit", env=lambda ctx: {"INPUT": ctx.p("src", "ramp.mp4"), "OUTPUT": "./video-work/color_ref.mp4"},
         needs=["edit/mkdir"], check=chk_color_ramp("video-work/color_ref.mp4")),
    Step("edit/chain", [f"{E}:179", f"{EC}:126"], kind="text",
         text="highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,deesser=i=0.4,acompressor=threshold=0.089:ratio=3:attack=5:release=50,"),
    Step("edit/loud-pass1", f"{E}:184", LOUD_PASS1, where="edit", needs=["edit/color"],
         env=lambda ctx: {**CHAIN_ENV(ctx), "CURRENT_VIDEO": "./video-work/color_corrected.mp4"},
         check=chk_pass1("pass1@edit")),
    Step("edit/deesser-letter", f"{EC}:142", kind="control", expect="exit", quote="(`m=s`) is a parse error",
         text=r"""ffmpeg -hide_banner -i ./video-work/color_corrected.mp4 -af "${CHAIN}loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2> ./video-work/loudnorm_bad.txt""",
         where="edit", needs=["edit/color"], check=chk_deesser_error,
         env=lambda ctx: {"CHAIN": ctx.texts["edit/chain"].replace("deesser=i=0.4", "deesser=m=s")}),
    Step("edit/loud-extract", f"{EC}:174", r'''python3 -c "
import json, re, sys
m = re.search(r'\{[^}]*input_i[^}]*\}', open('./video-work/loudnorm_pass1.txt').read(), re.S)
print(json.dumps(json.loads(m.group()))) if m else sys.exit('no loudnorm JSON in pass 1 output')
"''', where="edit", needs=["edit/loud-pass1"], check=chk_extract),
    Step("edit/loud-pass2", f"{E}:192", LOUD_PASS2, where="edit", needs=["edit/loud-pass1"],
         env=lambda ctx: {**CHAIN_ENV(ctx), "CURRENT_VIDEO": "./video-work/color_corrected.mp4", **pass2_env("pass1@edit")(ctx)},
         check=chk_pass2("video-work/color_corrected.mp4", 1920, 1080)),
    Step("edit/loud-verify", [f"{E}:203", f"{EC}:186"], LOUD_VERIFY, where="edit", needs=["edit/loud-pass2"],
         check=chk_loud_stdout),
    Step("edit/probe-oneliners", f"{EC}:196", r"""ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT"                                    # everything
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$INPUT"            # duration
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 "$INPUT"               # resolution
ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate -of default=noprint_wrappers=1:nokey=1 "$INPUT"  # fps""",
         where="edit", env=lambda ctx: {"INPUT": ctx.p("src", "clip.mp4")}, check=chk_oneliners),

    # ---- video-edit on the portrait clip: zoom at 1080x1920, normalize-only mastering ------
    Step("portrait/fx", kind="fixture", fn=fx_portrait),
    Step("portrait/zoom-plan", f"{E}:150", ZOOM_PLAN, where="portrait", needs=["portrait/fx"],
         env={"CONTENT_TYPE": "talking_head", "FPS": f"{FPS}/1"},
         check=chk_zoom_plan(["normal", "punched_in", "tight"], [0.0, 2.0, 4.0], 1080, 1920, FACE_PORTRAIT)),
    Step("portrait/zoom-apply", f"{E}:156", ZOOM_APPLY, where="portrait", needs=["portrait/zoom-plan"],
         check=chk_zoom_apply(1080, 1920, FACE_PORTRAIT)),
    Step("portrait/loud-pass1", f"{E}:184", LOUD_PASS1, where="portrait", needs=["portrait/zoom-apply"],
         env={"CHAIN": "", "CURRENT_VIDEO": "./video-work/zoomed.mp4"}, check=chk_pass1("pass1@portrait")),
    Step("portrait/loud-pass2", f"{E}:192", LOUD_PASS2, where="portrait", needs=["portrait/loud-pass1"],
         env=lambda ctx: {"CHAIN": "", "CURRENT_VIDEO": "./video-work/zoomed.mp4", **pass2_env("pass1@portrait")(ctx)},
         check=chk_pass2("video-work/zoomed.mp4", 1080, 1920)),
    Step("portrait/loud-verify", f"{E}:203", LOUD_VERIFY, where="portrait", needs=["portrait/loud-pass2"],
         check=chk_loud_stdout),

    # ---- video-analyze ---------------------------------------------------------------------
    Step("analyze/mkdir", f"{AN}:31", "mkdir -p ./video-analysis/frames", where="analyze",
         check=chk_dirs("video-analysis/frames")),
    Step("analyze/version", f"{AN}:32", "ffmpeg -version", where="analyze", check=chk_version("ffmpeg")),
    Step("analyze/venv", f"{AN}:35", kind="skip", quote='import faster_whisper', why="faster-whisper check and uv venv: " + VENV),
    Step("analyze/probe", f"{AN}:42",
         r"""ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE" > ./video-analysis/probe.json""",
         where="analyze", env=SRC_CLIP, needs=["analyze/mkdir"],
         check=chk_probe_file("video-analysis/probe.json", 1920, 1080)),
    Step("analyze/interval", f"{AN}:64",
         r"""ffmpeg -i "$INPUT_FILE" -vf "fps=1/5:round=up" ./video-analysis/frames/interval_%04d.jpg   # overview (1/2 detailed, 1 dense, 1/10 long)""",
         where="analyze", env=SRC_CLIP, needs=["analyze/mkdir"], check=chk_interval("video-analysis/frames")),
    Step("analyze/interval-default-round", f"{AN}:66", kind="control", expect="check", quote="with the default rounding every frame is",
         text=r"""mkdir -p ./video-analysis/frames-near && ffmpeg -i "$INPUT_FILE" -vf "fps=1/5" ./video-analysis/frames-near/interval_%04d.jpg""",
         where="analyze", env=SRC_CLIP, needs=["analyze/mkdir"], check=chk_interval("video-analysis/frames-near")),
    Step("analyze/scenes", f"{AN}:71", r"""ffmpeg -i "$INPUT_FILE" -vf "select='gt(scene,0.3)',showinfo" -fps_mode vfr \
  ./video-analysis/frames/scene_%04d.jpg 2>&1 | grep "pts_time" > ./video-analysis/scene_times.txt""",
         where="analyze", env=SRC_CLIP, needs=["analyze/mkdir"],
         check=chk_scenes("video-analysis/frames", "video-analysis/scene_times.txt")),
    Step("analyze/scenes-frame-pts", f"{AN}:69", kind="control", expect="check", quote="Files are numbered in order",
         text=r"""mkdir -p ./video-analysis/frames-pts && ffmpeg -i "$INPUT_FILE" -vf "select='gt(scene,0.3)',showinfo" -fps_mode vfr -frame_pts 1 \
  ./video-analysis/frames-pts/scene_%04d.jpg 2>&1 | grep "pts_time" > ./video-analysis/scene_times_pts.txt""",
         where="analyze", env=SRC_CLIP, check=chk_scenes("video-analysis/frames-pts", "video-analysis/scene_times_pts.txt")),
    Step("analyze/targeted", f"{AN}:80", r"""for t in $(seq $((TS>3 ? TS-3 : 0)) $((TS+3))); do
  ffmpeg -ss ${t} -i "$INPUT_FILE" -frames:v 1 ./video-analysis/frames/target_${t}s.jpg 2>/dev/null
done""", where="analyze", env=lambda ctx: {**SRC_CLIP(ctx), "TS": "5"}, needs=["analyze/mkdir"], check=chk_targeted(5)),
    Step("analyze/targeted-near-start", f"{AN}:80", r"""for t in $(seq $((TS>3 ? TS-3 : 0)) $((TS+3))); do
  ffmpeg -ss ${t} -i "$INPUT_FILE" -frames:v 1 ./video-analysis/frames/target_${t}s.jpg 2>/dev/null
done""", where="analyze", env=lambda ctx: {**SRC_CLIP(ctx), "TS": "1"}, needs=["analyze/mkdir"], check=chk_targeted(1)),
    Step("analyze/audio", f"{AN}:92",
         r"""ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-analysis/audio.wav 2>/dev/null""",
         where="analyze", env=SRC_CLIP, needs=["analyze/mkdir"], check=chk_wav("video-analysis/audio.wav", CLIP_S)),
    Step("analyze/transcribe", f"{AN}:98", kind="skip", quote='"$PY" - <<\'PYEOF\'', why="faster-whisper heredoc: " + VENV),
    Step("analyze/api-curl", f"{AN}:120", kind="skip", quote='curl -s https://api.openai.com/v1/audio/transcriptions', why="OpenAI Whisper API: network and billed"),

    # ---- video-ad (source: video-edit's edited.mp4) ----------------------------------------
    Step("ad/version-ffmpeg", f"{AD}:49", "ffmpeg -version", where="ad", check=chk_version("ffmpeg")),
    Step("ad/version-ffprobe", f"{AD}:49", "ffprobe -version", where="ad", check=chk_version("ffprobe")),
    Step("ad/venv", f"{AD}:52", kind="skip", quote='import faster_whisper, mediapipe, cv2', why="video venv check and uv venv: " + VENV),
    Step("ad/mkdir", f"{AD}:62", "mkdir -p ./video-work/ads-20261213-143000/{base,captions,youtube,reels,tiktok,meta}",
         where="ad", check=chk_dirs(*[f"{AD_OUT}/{d}" for d in ("base", "captions", "youtube", "reels", "tiktok", "meta")])),
    Step("ad/probe", f"{AD}:68", r"""ffprobe -v quiet -print_format json -show_format -show_streams "$SRC""" '"',
         where="ad", needs=["edit/loud-pass2"], check=chk_probe_clip(store=False)),
    Step("ad/transcribe", f"{AD}:73", kind="skip", quote='video-edit/scripts/transcribe.py', why="transcribe.py: " + VENV),
    Step("ad/base-cut", f"{AD}:140", r"""ffmpeg -i "$SRC" -filter_complex "
[0:v]trim=start=0.5:end=2.0,setpts=PTS-STARTPTS[v0];
[0:a]atrim=start=0.5:end=2.0,asetpts=PTS-STARTPTS,afade=t=in:d=0.067,afade=t=out:st=1.433:d=0.067[a0];
[0:v]trim=start=4.2:end=6.0,setpts=PTS-STARTPTS[v1];
[0:a]atrim=start=4.2:end=6.0,asetpts=PTS-STARTPTS,afade=t=in:d=0.067,afade=t=out:st=1.733:d=0.067[a1];
[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]" -map "[v]" -map "[a]" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 "$OUT/base/30s_hook-pain.mp4""" '"',
         where="ad", needs=["ad/mkdir", "edit/loud-pass2"], check=chk_ad_base(AD_CUT)),
    Step("ad/acrossfade", f"{DC}:244", kind="control", expect="check", quote="Avoid `acrossfade` here",
         text=r"""ffmpeg -i "$SRC" -filter_complex "
[0:v]trim=start=0.5:end=2.0,setpts=PTS-STARTPTS[v0];
[0:a]atrim=start=0.5:end=2.0,asetpts=PTS-STARTPTS[a0];
[0:v]trim=start=4.2:end=6.0,setpts=PTS-STARTPTS[v1];
[0:a]atrim=start=4.2:end=6.0,asetpts=PTS-STARTPTS[a1];
[v0][v1]concat=n=2:v=1:a=0[v];[a0][a1]acrossfade=d=0.067[a]" -map "[v]" -map "[a]" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 "$OUT/base/acrossfade.mp4""" '"',
         where="ad", needs=["ad/mkdir", "edit/loud-pass2"], check=chk_ad_base(f"{AD_OUT}/base/acrossfade.mp4")),
    Step("ad/libass", f"{DM}:249", "ffmpeg -filters | grep ass", where="ad", check=chk_libass),
    Step("ad/ass-style", f"{DM}:256", kind="text",
         text="Style: Caption,DM Sans,64,&H00FFFFFF,&H00FFFFFF,&H66000000,&H00000000,1,0,0,0,100,100,0,0,3,14,0,2,60,110,320,1"),
    Step("ad/ass-highlight", f"{DM}:259", kind="text", text=r"{\c&H0E62E8&}word{\c&HFFFFFF&}"),
    Step("ad/encode", f"{DM}:448", kind="text",
         text="-c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000\n-movflags +faststart"),
    Step("ad/fx-ass", kind="fixture", fn=fx_ad_ass, needs=["ad/mkdir"]),
    Step("ad/platform", f"{AD}:154", r"""ffmpeg -i "$OUT/base/30s_hook-pain.mp4" \
  -vf "crop=ih*9/16:ih:min(max(0.62*iw-ih*9/32\,0)\,iw-ih*9/16):0,scale=1080:1920,ass=$OUT/captions/reels_30s_hook-pain.ass,drawtext=…" \
  -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -ar 48000 -movflags +faststart \
  "$OUT/reels/30s_hook-pain.mp4""" '"', subs=[(",drawtext=…", "")],
         where="ad", needs=["ad/base-cut", "ad/fx-ass"], check=chk_platform),
    Step("ad/dr-overlays", f"{AD}:167", kind="skip", quote='DR overlays (`drawtext`/`drawbox`)',
         why="drawtext=… / drawbox DR overlays: the doc gives no runnable text (dropped from ad/platform)"),
    Step("ad/faces", f"{AD}:160", kind="skip", quote='video-edit/scripts/detect_faces.py', why="detect_faces.py: " + VENV + "; CX = 0.62 as in the doc"),
    Step("ad/reframe-youtube", f"{DM}:463", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
         wrap=REFRAME.replace("{src}", "$OUT/base/30s_hook-pain.mp4").replace("{out}", "$OUT/youtube/30s_hook-pain.mp4"),
         where="ad", needs=["ad/base-cut"], check=chk_reframe(f"{AD_OUT}/youtube/30s_hook-pain.mp4", "cut", 1920, 1080, 1920, 1080)),
    Step("ad/reframe-9x16", f"{DM}:464", r"crop=ih*9/16:ih:min(max(CX*iw-ih*9/32\,0)\,iw-ih*9/16):0,scale=1080:1920",
         subs=[("CX", "0.62")], wrap=REFRAME.replace("{src}", "$OUT/base/30s_hook-pain.mp4").replace("{out}", "$OUT/tiktok/30s_hook-pain.mp4"),
         where="ad", needs=["ad/base-cut"], check=chk_reframe(f"{AD_OUT}/tiktok/30s_hook-pain.mp4", "cut", 1920, 1080, 1080, 1920, 9 / 16)),
    Step("ad/reframe-1x1", f"{DM}:465", r"crop=ih:ih:min(max(CX*iw-ih/2\,0)\,iw-ih):0,scale=1080:1080",
         subs=[("CX", "0.62")], wrap=REFRAME.replace("{src}", "$OUT/base/30s_hook-pain.mp4").replace("{out}", "$OUT/meta/1x1_30s_hook-pain.mp4"),
         where="ad", needs=["ad/base-cut"], check=chk_reframe(f"{AD_OUT}/meta/1x1_30s_hook-pain.mp4", "cut", 1920, 1080, 1080, 1080, 1.0)),
    Step("ad/reframe-4x5", f"{DM}:466", r"crop=ih*4/5:ih:min(max(CX*iw-ih*2/5\,0)\,iw-ih*4/5):0,scale=1080:1350",
         subs=[("CX", "0.62")], wrap=REFRAME.replace("{src}", "$OUT/base/30s_hook-pain.mp4").replace("{out}", "$OUT/meta/4x5_30s_hook-pain.mp4"),
         where="ad", needs=["ad/base-cut"], check=chk_reframe(f"{AD_OUT}/meta/4x5_30s_hook-pain.mp4", "cut", 1920, 1080, 1080, 1350, 4 / 5)),
    Step("ad/reframe-9x16-portrait", f"{DM}:464", r"crop=ih*9/16:ih:min(max(CX*iw-ih*9/32\,0)\,iw-ih*9/16):0,scale=1080:1920",
         subs=[("CX", "0.62")], wrap=REFRAME.replace("{src}", "$PORTRAIT").replace("{out}", "$OUT/reels/portrait.mp4"),
         where="ad", needs=["ad/mkdir"], env=lambda ctx: {"PORTRAIT": ctx.p("src", "portrait.mp4")},
         check=chk_reframe(f"{AD_OUT}/reels/portrait.mp4", "portrait", 1080, 1920, 1080, 1920, 9 / 16)),
    Step("ad/reframe-youtube-portrait", f"{DM}:463", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2",
         wrap=REFRAME.replace("{src}", "$PORTRAIT").replace("{out}", "$OUT/youtube/portrait.mp4"),
         where="ad", needs=["ad/mkdir"], env=lambda ctx: {"PORTRAIT": ctx.p("src", "portrait.mp4")},
         check=chk_reframe(f"{AD_OUT}/youtube/portrait.mp4", "portrait", 1080, 1920, 1920, 1080)),

    # ---- video-finalize (base: video-edit's edited.mp4) ------------------------------------
    Step("fin/version-ffmpeg", f"{FI}:44", "ffmpeg -version", where="fin", check=chk_version("ffmpeg")),
    Step("fin/version-ffprobe", f"{FI}:44", "ffprobe -version", where="fin", check=chk_version("ffprobe")),
    Step("fin/remotion", f"{FI}:59", kind="skip", quote='named `NNN_type_STARTs.webm`',
         why="overlay WebMs come from video-animate's Remotion render: out of scope; ffmpeg VP9-alpha WebMs stand in"),
    Step("fin/fx", kind="fixture", fn=fx_fin, needs=["edit/loud-pass2"]),
    Step("fin/probe", f"{FI}:56", "ffprobe -v quiet -print_format json -show_format -show_streams ./video-work/edited.mp4",
         where="fin", needs=["fin/fx"], check=chk_fin_probe),
    Step("fin/overlay-duration", f"{FI}:63",
         "ffprobe -v error -show_entries format=duration -of csv=p=0 ./video-work/overlays/001_counter_12.5s.webm",
         subs=[("001_counter_12.5s.webm", FIN_OVERLAYS[0][0])], where="fin", needs=["fin/fx"], check=chk_overlay_duration),
    Step("fin/pattern", f"{FI}:84", kind="text", text=r"""[K:v]setpts=PTS-STARTPTS+{START}/TB,scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];
[{prev}][ovK]overlay=enable='between(t,{START},{END})':eof_action=pass[tmpK];"""),
    Step("fin/pattern-copy", f"{FA}:106", kind="text", text=r"""[K:v]setpts=PTS-STARTPTS+{START_K}/TB,scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];
[{prev}][ovK]overlay=enable='between(t,{START_K},{END_K})':eof_action=pass[tmpK];"""),
    Step("fin/fragment-scale", f"{FA}:59", kind="text",
         text="[K:v]scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ovK];"),
    Step("fin/fragment-broll-scale", f"{FA}:71", kind="text",
         text="[K:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}[brK];"),
    Step("fin/fragment-eof", f"{FA}:86", kind="text", text="overlay=enable='between(t,{START},{END})':eof_action=pass"),
    Step("fin/copies-agree", kind="python", fn=py_copies_agree,
         needs=["fin/pattern-copy", "fin/fragment-scale", "fin/fragment-broll-scale", "fin/fragment-eof"]),
    Step("fin/pseudocode", f"{FA}:118", kind="python", fn=py_pseudocode, needs=["fin/probe"], text='''filters = []
prev_label = "0:v"

for k, overlay in enumerate(overlays, start=1):
    input_idx = k  # overlay inputs start at index 1
    start = overlay["start_time"]
    end = overlay["start_time"] + overlay["duration"]

    # Shift to start time, then scale guard with alpha preservation
    filters.append(
        f"[{input_idx}:v]setpts=PTS-STARTPTS+{start}/TB,"
        f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
        f"format=yuva420p,"
        f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov{k}]"
    )

    # Overlay composite
    out_label = f"tmp{k}" if k < len(overlays) else "final_video"
    filters.append(
        f"[{prev_label}][ov{k}]overlay="
        f"enable='between(t,{start},{end})':"
        f"eof_action=pass[{out_label}]"
    )
    prev_label = out_label

filter_complex = ";\\n".join(filters)'''),
    Step("fin/assemble", f"{FI}:93", r"""ffmpeg -y -i ./video-work/edited.mp4 \
  -c:v libvpx-vp9 -i ./video-work/overlays/001_counter_12.5s.webm \
  -filter_complex "…" \
  -map "[final_video]" -map 0:a -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart \
  ./video-work/assembled.mp4 2> ./video-work/ffmpeg-assembly.log""",
         subs=[("-c:v libvpx-vp9 -i ./video-work/overlays/001_counter_12.5s.webm",
                " ".join(f"-c:v libvpx-vp9 -i ./video-work/overlays/{n}" for n, *_ in FIN_OVERLAYS)),
               ('"…"', lambda ctx: '"' + chain_from_pattern(ctx, "fin") + '"')],
         where="fin", needs=["fin/probe"],
         check=chk_assembled("video-work/assembled.mp4", "video-work/edited.mp4", FIN_OVERLAYS, CLEAR_REGION)),
    Step("fin/native-vp9-decoder", f"{FA}:33", kind="control", expect="check", quote="ignores the WebM alpha channel",
         text=r"""ffmpeg -y -i ./video-work/edited.mp4 -i ./video-work/overlays/001_box_2.0s.webm -i ./video-work/overlays/002_box_5.5s.webm \
  -filter_complex "$CHAIN" -map "[final_video]" -map 0:a -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a copy ./video-work/assembled_native.mp4""",
         where="fin", needs=["fin/probe"], env=lambda ctx: {"CHAIN": chain_from_pattern(ctx, "fin")},
         check=chk_assembled("video-work/assembled_native.mp4", "video-work/edited.mp4", FIN_OVERLAYS, CLEAR_REGION)),
    Step("fin/check-frame", f"{FI}:104", "ffmpeg -y -ss 15.0 -i ./video-work/assembled.mp4 -frames:v 1 ./video-work/check_001.jpg",
         subs=[("-ss 15.0", "-ss 3.0")], where="fin", needs=["fin/assemble"], check=chk_check_frame),
    Step("fin/broll", f"{FA}:155", r"""[K:v]trim=start=0:end={BROLL_DUR},setpts=PTS-STARTPTS,
  scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},
  format=yuva420p,
  colorchannelmixer=aa=1,
  fade=t=in:st=0:d=0.5:alpha=1,
  fade=t=out:st={BROLL_DUR_MINUS_05}:d=0.5:alpha=1,
  setpts=PTS+{BR_START}/TB[brK];
[{prev}][brK]overlay=enable='between(t,{BR_START},{BR_END})':eof_action=pass[tmpK];""",
         subs=[("[K:v]", "[1:v]"), ("{BROLL_DUR_MINUS_05}", "2.5"), ("{BROLL_DUR}", "3.0"), ("{W}", "1920"),
               ("{H}", "1080"), ("{BR_START}", "4.0"), ("{BR_END}", "7.0"), ("[brK]", "[br1]"), ("{prev}", "0:v"),
               ("[tmpK];", "[final_video]")],
         wrap='ffmpeg -y -i ./video-work/edited.mp4 -i "$BROLL" -filter_complex "{text}" -map "[final_video]" -map 0:a '
              '-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart ./video-work/broll_test.mp4',
         where="fin", needs=["fin/fx"], env=lambda ctx: {"BROLL": ctx.p("src", "broll.mp4")}, check=chk_broll),
    Step("fin/loud-check", f"{FI}:112", r"""ffmpeg -hide_banner -i ./video-work/assembled.mp4 -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p'""",
         where="fin", needs=["fin/assemble"], check=chk_loud_stdout),
    Step("fin/loud-measure", f"{FA}:336", r"""ffmpeg -hide_banner -i ./video-work/assembled.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1 | sed -n '/^{/,/^}/p'""", where="fin", needs=["fin/assemble"], check=chk_loud_stdout),
    Step("fin/fx-quiet", kind="fixture", fn=fx_quiet, needs=["fin/assemble"]),
    Step("fin/loud-measure-quiet", f"{FA}:336", r"""ffmpeg -hide_banner -i ./video-work/assembled.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1 | sed -n '/^{/,/^}/p'""", subs=[("assembled.mp4", "quiet.mp4")],
         where="fin", needs=["fin/fx-quiet"], check=chk_quiet_measure),
    Step("fin/loud-fix", f"{FA}:375", r"""ffmpeg -i ./video-work/assembled.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:measured_i=${I_IN}:measured_tp=${TP_IN}:measured_lra=${LRA_IN}:measured_thresh=${THR_IN}:offset=${OFFSET}:linear=true" \
  -c:v copy -c:a aac -b:a 192k -ar 48000 \
  -y ./video-work/loudness_fixed.mp4""", subs=[("assembled.mp4", "quiet.mp4")],
         where="fin", needs=["fin/loud-measure-quiet"], env=quiet_env, check=chk_loud_fix),
    Step("fin/loud-reverify", f"{FA}:387", r"""ffmpeg -hide_banner -i ./video-work/loudness_fixed.mp4 \
  -af "loudnorm=I=${LUFS}:TP=${TP}:LRA=${LRA}:print_format=json" \
  -f null - 2>&1 | sed -n '/^{/,/^}/p'""", where="fin", needs=["fin/loud-fix"], check=chk_loud_stdout),
    Step("fin/chapters-file", f"{FA}:303", kind="file", dest="video-work/chapters.ffmeta", where="fin", text=""";FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=45000
title=Introduction

[CHAPTER]
TIMEBASE=1/1000
START=45000
END=120000
title=Main Topic""", subs=[("END=45000", "END=4000"), ("START=45000", "START=4000"), ("END=120000", "END=9400")]),
    Step("fin/final", f"{FI}:130", FINAL, subs=FINAL_SUBS, where="fin", needs=["fin/assemble", "fin/chapters-file"],
         check=chk_final("video-work/final.mp4", FIN_CHAPTERS)),
    Step("fin/map-metadata-1", f"{FI}:136", kind="control", expect="check", quote="`-map_metadata 1`: that replaces the global tags",
         text=FINAL.replace("-map_metadata 0", "-map_metadata 1").replace("final.mp4", "final_mapmeta1.mp4"),
         subs=FINAL_SUBS, where="fin", needs=["fin/assemble", "fin/chapters-file"],
         check=chk_final("video-work/final_mapmeta1.mp4", FIN_CHAPTERS)),
    Step("fin/final-no-chapters", f"{FI}:130", FINAL,
         subs=FINAL_SUBS + [(" -i ./video-work/chapters.ffmeta", ""), (" -map_chapters 1", ""),
                            ("final.mp4", "final_nochapters.mp4")],
         where="fin", needs=["fin/assemble"], check=chk_final("video-work/final_nochapters.mp4", None)),
    Step("fin/verify", f"{FI}:139",
         "ffprobe -v error -show_entries format=duration:format_tags=title,description,date -show_chapters -of json ./video-work/final.mp4",
         where="fin", needs=["fin/final"], check=chk_final_probe),
    Step("fin/troubleshoot-streams", f"{FA}:403", "ffprobe -v quiet -print_format json -show_streams {input_file}",
         subs=[("{input_file}", "./video-work/assembled.mp4")], where="fin", needs=["fin/assemble"], check=chk_json_streams),
    Step("fin/encoders-libx264", f"{FA}:421", "ffmpeg -encoders | grep libx264", where="fin", check=chk_grep("libx264")),
    Step("fin/encoders-aac", f"{FA}:422", "ffmpeg -encoders | grep aac", where="fin", check=chk_grep("aac")),
    Step("fin/duration-compare", f"{FA}:434", """ffprobe -v quiet -print_format json -show_format ./video-work/edited.mp4
ffprobe -v quiet -print_format json -show_format ./video-work/assembled.mp4""",
         where="fin", needs=["fin/assemble"], check=chk_two_formats),

    # ---- overlay-assembly.md's complete example, verbatim except the B-roll path ------------
    Step("example/fx", kind="fixture", fn=fx_example),
    Step("example/complete", f"{FA}:189", r"""ffmpeg \
  -i ./video-work/edited.mp4 \
  -c:v libvpx-vp9 -i ./video-work/overlays/001_counter_12.5s.webm \
  -c:v libvpx-vp9 -i ./video-work/overlays/002_flowchart_45.2s.webm \
  -c:v libvpx-vp9 -i ./video-work/overlays/003_quote_120.0s.webm \
  -i ~/Videos/broll/tech/coding-screen-01.mp4 \
  -filter_complex "
    [1:v]setpts=PTS-STARTPTS+12.5/TB,scale=1920:1080:force_original_aspect_ratio=decrease,format=yuva420p,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov1];
    [0:v][ov1]overlay=enable='between(t,12.5,18.0)':eof_action=pass[tmp1];

    [2:v]setpts=PTS-STARTPTS+45.2/TB,scale=1920:1080:force_original_aspect_ratio=decrease,format=yuva420p,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov2];
    [tmp1][ov2]overlay=enable='between(t,45.2,53.2)':eof_action=pass[tmp2];

    [4:v]trim=start=0:end=4.0,setpts=PTS-STARTPTS,scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,format=yuva420p,colorchannelmixer=aa=1,fade=t=in:st=0:d=0.5:alpha=1,fade=t=out:st=3.5:d=0.5:alpha=1,setpts=PTS+80.0/TB[br1];
    [tmp2][br1]overlay=enable='between(t,80.0,84.0)':eof_action=pass[tmp3];

    [3:v]setpts=PTS-STARTPTS+120.0/TB,scale=1920:1080:force_original_aspect_ratio=decrease,format=yuva420p,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov3];
    [tmp3][ov3]overlay=enable='between(t,120.0,124.0)':eof_action=pass[final_video]
  " \
  -map "[final_video]" -map 0:a \
  -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p \
  -c:a copy \
  -movflags +faststart \
  -y ./video-work/assembled.mp4 \
  2> ./video-work/ffmpeg-assembly.log""",
         subs=[("~/Videos/broll/tech/coding-screen-01.mp4", '"$BROLL"')],
         where="example", needs=["example/fx"], env=lambda ctx: {"BROLL": ctx.p("src", "broll.mp4")}, check=chk_example),
]


STEP = {st.id: st for st in STEPS}
assert len(STEP) == len(STEPS), "duplicate step ids"

# ---------------------------------------------------------------------------------------------
# drift and coverage
# ---------------------------------------------------------------------------------------------

_lines = {}


def doc_lines(rel):
    if rel not in _lines:
        _lines[rel] = open(os.path.join(REPO, rel), encoding="utf-8").read().split("\n")
    return _lines[rel]


def drift_errors():
    errs = []
    for st in STEPS:
        probe_text = st.quote if st.kind in ("control", "skip") else st.text
        if not st.docs:
            continue
        if probe_text is None:
            errs.append(f"{st.id}: has a doc ref but no text or quote to check it against")
            continue
        for ref in st.docs:
            rel, line = ref.rsplit(":", 1)
            lines, n = doc_lines(rel), probe_text.count("\n") + 1
            window = "\n".join(lines[int(line) - 1:int(line) - 1 + n])
            if one_line(probe_text) not in one_line(window):
                first = one_line(probe_text.split("\n")[0])
                at = [i + 1 for i, l in enumerate(lines) if first and first in one_line(l)]
                where = f"; its first line is now at line {', '.join(map(str, at))}" if at else "; text not found in the file"
                errs.append(f"{st.id}: {ref} no longer holds the row's text{where}")
    for st in STEPS:
        if st.kind in ("run", "file"):
            for old, _ in st.subs:
                if old not in (st.text or ""):
                    errs.append(f"{st.id}: substitution {old!r} matches nothing in the row's text")
    return errs


FENCE = re.compile(r"^\s*```")
CMD_IN_FENCE = re.compile(r"(?:^|[|;&(]|\$\(|\bdo\s|\bthen\s)\s*(ffmpeg|ffprobe)\s")
CMD_INLINE = re.compile(r"`(?:ffmpeg|ffprobe)\s[^`]*`")
# a fenced line that is (part of) a filter graph: starts with a filter, or a [label] then a filter
FILTER_IN_FENCE = re.compile(r"^\[[\w:{}.-]+\]\s*\w+=|^(?:scale|crop|overlay|setpts|trim|fade|pad|format|loudnorm|"
                             r"zoompan|colorbalance|curves|eq|silencedetect|select|aselect|afade|atrim|drawtext|drawbox|"
                             r"highpass|ass|subtitles)=")


def coverage_errors():
    covered = {}
    for st in STEPS:
        if st.kind in ("control",):
            continue
        n = (st.text or "").count("\n") + 1
        for ref in st.docs:
            rel, line = ref.rsplit(":", 1)
            covered.setdefault(rel, set()).update(range(int(line), int(line) + n))
    errs = []
    for skill in SCOPE:
        for fname in sorted(os.listdir(os.path.join(SKILLS, skill))):
            if not fname.endswith(".md"):
                continue
            rel = f"skills/{skill}/{fname}"
            in_fence = False
            for i, line in enumerate(doc_lines(rel), 1):
                if FENCE.match(line):
                    in_fence = not in_fence
                    continue
                hit = ((CMD_IN_FENCE.search(line.strip()) or FILTER_IN_FENCE.search(line.strip())) if in_fence
                       else CMD_INLINE.search(line))
                if hit and i not in covered.get(rel, set()):
                    errs.append(f"{rel}:{i}: ffmpeg/ffprobe command or filter graph with no row: {line.strip()[:90]}")
    return errs


# ---------------------------------------------------------------------------------------------
# runner
# ---------------------------------------------------------------------------------------------

def preflight():
    missing = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        sys.exit(f"FATAL: {', '.join(missing)} not on PATH (brew install ffmpeg / apt install ffmpeg)")
    if not SHELL:
        sys.exit("FATAL: neither zsh nor bash found")
    enc = run(["ffmpeg", "-hide_banner", "-encoders"]).decode()
    flt = run(["ffmpeg", "-hide_banner", "-filters"]).decode()
    dec = run(["ffmpeg", "-hide_banner", "-decoders"]).decode()
    need_have = [("encoder libx264", " libx264 " in enc), ("encoder libvpx-vp9", " libvpx-vp9 " in enc),
                 ("decoder libvpx-vp9", " libvpx-vp9 " in dec), ("filter ass (libass)", re.search(r" ass +V->V", flt))]
    for f in ("zoompan", "loudnorm", "deesser", "silencedetect", "colorbalance", "curves", "afade", "drawbox"):
        need_have.append((f"filter {f}", re.search(rf" {f} ", flt)))
    bad = [name for name, ok in need_have if not ok]
    if bad:
        sys.exit("FATAL: this ffmpeg lacks " + ", ".join(bad) + " — the video skills need them")


def env_for(st, ctx):
    env = dict(os.environ)
    env.update({"PY": sys.executable, "CFG": CFG_PATH, "CLAUDE_SKILL_DIR": st.skill_dir(),
                "LUFS": str(LUFS), "TP": str(TP), "LRA": str(LRA), "OUT": AD_OUT,
                "SRC": ctx.p("edit", "video-work/edited.mp4")})
    extra = st.env(ctx) if callable(st.env) else st.env
    env.update({k: str(v) for k, v in extra.items()})
    return env


def command_for(st, ctx):
    text = st.text
    for old, new in st.subs:
        text = text.replace(old, new(ctx) if callable(new) else new)
    if st.wrap:
        text = st.wrap.replace("{text}", one_line(text)).replace("{encode}", one_line(ctx.texts.get("ad/encode", "")))
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--keep", action="store_true", help="keep the work folder")
    ap.add_argument("--list", action="store_true", help="print the command table and exit")
    args = ap.parse_args()

    if args.list:
        for st in STEPS:
            print(f"{st.kind:8} {st.id:32} {', '.join(st.docs) or '-'}{'  (' + st.why + ')' if st.why else ''}")
        return

    errs = drift_errors() + coverage_errors()
    if errs:
        print("The smoke table is out of step with the docs. Update STEPS (text and line), then re-run:")
        for e in errs:
            print(f"  {e}")
        sys.exit(1)
    preflight()

    root = tempfile.mkdtemp(prefix="smoke-video-skills-")
    ctx = Ctx(root)
    print(f"work folder: {root}\nshell: {SHELL}\n")
    status, t0 = {}, time.time()
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0, "BLOCKED": 0, "CTRL": 0, "TEXT": 0, "FIXT": 0}

    def report(tag, st, note):
        counts[tag] += 1
        ref = st.docs[0] if st.docs else ""
        print(f"{tag:7} {st.id:32} {ref:46} {note}", flush=True)

    for st in STEPS:
        if st.kind == "text":
            ctx.texts[st.id] = st.text
            status[st.id] = "PASS"
            report("TEXT", st, "drift-checked; used by other rows")
            continue
        if st.kind == "skip":
            status[st.id] = "SKIP"
            report("SKIP", st, st.why)
            continue
        blockers = [n for n in st.needs if status.get(n) not in ("PASS",)]
        if blockers:
            status[st.id] = "BLOCKED"
            report("BLOCKED", st, "needs " + ", ".join(blockers))
            continue
        started, p = time.time(), None
        try:
            if st.kind == "fixture":
                note = st.fn(ctx)
                tag = "FIXT"
            elif st.kind == "python":
                note = st.fn(st, ctx)
                tag = "PASS"
            elif st.kind == "file":
                path = ctx.p(st.where, st.dest)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(command_for(st, ctx) + "\n")
                note, tag = f"wrote {st.dest}", "PASS"
            else:
                cwd = ctx.dir(st.where)
                cmd = command_for(st, ctx)
                argv = [SHELL, "-f", "-c", cmd] if SHELL.endswith("zsh") else [SHELL, "-c", cmd]
                p = subprocess.run(argv, cwd=cwd, env=env_for(st, ctx), capture_output=True, text=True,
                                   errors="replace", stdin=subprocess.DEVNULL, timeout=900)
                r = Result(cwd, p.returncode, p.stdout, p.stderr, cmd)
                if st.kind == "control":
                    if st.expect == "exit":
                        need(p.returncode != 0, "the bad variant exited 0: the doc's warning no longer holds")
                        note = f"exits {p.returncode} as the doc says" + (f": {st.check(r, ctx)}" if st.check else "")
                    else:
                        need(p.returncode == 0, f"the bad variant failed to run (exit {p.returncode}): {p.stderr[-300:]}")
                        try:
                            st.check(r, ctx)
                        except CheckFailed as e:
                            note = f"caught: {e}"
                        else:
                            raise CheckFailed("the checks did not catch the bad variant the doc warns about")
                    tag = "CTRL"
                else:
                    # a pipeline's exit status is its last stage's: checks parse the output, never trust exit 0 alone
                    need(p.returncode == 0, f"exit {p.returncode}")
                    note, tag = st.check(r, ctx) if st.check else "exit 0", "PASS"
            status[st.id] = "PASS"
            report(tag, st, f"{note}  [{time.time() - started:.1f} s]")
        except Exception as e:  # noqa: BLE001 - every failure is reported, then the run continues
            status[st.id] = "FAIL"
            msg = str(e)
            report("FAIL", st, msg.split("\n")[0][:300])
            detail = msg.split("\n")[1:] + ([msg.split("\n")[0][300:]] if len(msg.split("\n")[0]) > 300 else [])
            if st.kind in ("run", "control"):
                print(f"        command: {command_for(st, ctx)[:600]}")
                if p is not None and p.returncode != 0:
                    for line in p.stderr.strip().splitlines()[-12:]:
                        print(f"        | {line}")
            for line in detail[:12]:
                print(f"        {line}")
            if not isinstance(e, CheckFailed):
                import traceback
                traceback.print_exc()

    print(f"\n{counts['PASS']} passed, {counts['CTRL']} controls caught, {counts['FAIL']} failed, "
          f"{counts['BLOCKED']} blocked, {counts['SKIP']} skipped, {counts['FIXT']} fixtures, "
          f"{counts['TEXT']} text rows — {time.time() - t0:.0f} s")
    if args.keep or counts["FAIL"] or counts["BLOCKED"]:
        print(f"outputs kept in {root}")
    else:
        shutil.rmtree(root, ignore_errors=True)
    sys.exit(1 if counts["FAIL"] or counts["BLOCKED"] else 0)


if __name__ == "__main__":
    main()
