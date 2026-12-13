#!/usr/bin/env python3
"""Smoke-test the ffmpeg commands the video skills document.

Runs each documented ffmpeg/ffprobe command, plus the bundled stdlib scripts parse_silence.py and
zoom_plan.py, on short generated clips, and checks real outcomes: exit code, streams, frame sizes,
audio vs video duration, pixels inside and outside overlays, loudness, metadata and chapters.

Every case names the doc it mirrors and an exact snippet of that doc. If the snippet is gone (the doc
changed), the case fails as "doc drift" until it is updated, so docs and tests can't silently diverge.

Usage:  python3 scripts/smoke-video-skills.py [--skills-dir DIR] [--keep]
Needs:  ffmpeg + ffprobe with libx264, libvpx-vp9 and libass. Exit 1 on any failure.
Skipped (out of scope): Remotion rendering, and the scripts that need the video venv
(transcribe.py, detect_faces.py, detect_content.py).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FPS = 30
W, H = 1280, 720
SRC_DUR = 12.0          # source clip length
GAP = (4.0, 6.0)        # silent stretch in the source audio
PAD = 0.15              # silence_removal.natural_pause_s
ONE_FRAME = 1 / FPS
LUFS, TP, LRA = -14, -1, 11

# Video-edit Step 6 processing chain, exactly as documented.
CHAIN = ("highpass=f=80,lowpass=f=14000,equalizer=f=3000:t=q:w=1:g=3,equalizer=f=200:t=q:w=1:g=2,"
         "deesser=i=0.4,acompressor=threshold=0.089:ratio=3:attack=5:release=50,")


class Fail(Exception):
    pass


# ---------------------------------------------------------------- helpers

def run(args, cwd, stdin=None):
    """Run a command list; raise Fail with the stderr tail on a non-zero exit."""
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, input=stdin)
    if r.returncode != 0:
        raise Fail(f"exit {r.returncode}: {' '.join(args)[:160]}\n{r.stderr[-600:]}")
    return r


def bash(cmd, cwd):
    """Run a documented shell pipeline as written (pipefail on, so every stage must succeed)."""
    r = subprocess.run(["bash", "-o", "pipefail", "-c", cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise Fail(f"exit {r.returncode}: {cmd[:160]}\n{r.stderr[-600:]}")
    return r


def ff(cwd, *args):
    return run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], cwd)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", "-show_chapters", str(path)], capture_output=True, text=True)
    if r.returncode:
        raise Fail(f"ffprobe can't read {path}: {r.stderr[-300:]}")
    return json.loads(r.stdout)


def stream(p, kind):
    s = [x for x in p["streams"] if x["codec_type"] == kind]
    if not s:
        raise Fail(f"no {kind} stream")
    return s[0]


def dur(p, kind):
    return float(stream(p, kind).get("duration") or p["format"]["duration"])


def expect(cond, msg):
    if not cond:
        raise Fail(msg)


def close(a, b, tol, what):
    expect(abs(a - b) <= tol, f"{what}: got {a:.3f}, expected {b:.3f} ± {tol}")


def av(path, expected=None, tol=0.1, sync=2 * ONE_FRAME):
    """Audio and video end together (within `sync`), and optionally match an expected length."""
    p = probe(path)
    vs = stream(p, "video")
    if vs["codec_name"] == "h264":
        expect(vs["pix_fmt"] == "yuv420p", f"{Path(path).name}: {vs['pix_fmt']} H.264 ({vs.get('profile')}); "
               "players need yuv420p, add -pix_fmt yuv420p")
    v, a = dur(p, "video"), dur(p, "audio")
    close(a, v, sync, f"{Path(path).name}: audio vs video duration")
    if expected is not None:
        close(v, expected, tol, f"{Path(path).name}: duration")
    return p


def size(p):
    s = stream(p, "video")
    return s["width"], s["height"]


def frame(path, t, w=64, h=36):
    """One frame at `t` seconds, scaled to w x h, as rgb24 bytes."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1",
                        "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       capture_output=True)
    if r.returncode or len(r.stdout) != w * h * 3:
        raise Fail(f"can't read a frame at {t}s from {Path(path).name}")
    return r.stdout


def pixel(buf, x, y, w=64):
    i = (y * w + x) * 3
    return tuple(buf[i:i + 3])


def diff(a, b):
    """Mean absolute difference per channel value, 0-255."""
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def loudnorm_json(text):
    blocks = re.findall(r"\{[^{}]*\}", text)
    if not blocks:
        raise Fail("no loudnorm JSON block in ffmpeg's output")
    return json.loads(blocks[-1])


def measured_loudness(path, cwd):
    r = bash(f'ffmpeg -hide_banner -i "{path}" -af "loudnorm=I={LUFS}:TP={TP}:LRA={LRA}:print_format=json" '
             f"-f null - 2>&1 | sed -n '/^{{/,/^}}/p'", cwd)
    return loudnorm_json(r.stdout)


def needs(ctx, key):
    if key not in ctx:
        raise Fail(f"skipped: needs the output of an earlier case ({key})")
    return ctx[key]


# ---------------------------------------------------------------- cases

CASES = []


def case(doc, snippet):
    """Register a case mirroring `doc`; `snippet` must still appear in it verbatim."""
    def wrap(fn):
        CASES.append((fn, doc, snippet))
        return fn
    return wrap


@case("video-edit/SKILL.md", 'ffprobe -v quiet -print_format json -show_format -show_streams "$INPUT_FILE"')
def probe_input(ctx):
    r = run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", "src.mp4"], ctx["cwd"])
    p = json.loads(r.stdout)
    expect(size(p) == (W, H), f"size {size(p)}")
    expect(stream(p, "video")["r_frame_rate"] == f"{FPS}/1", "frame rate")
    stream(p, "audio")


@case("video-edit/ffmpeg-chains.md", "-show_entries stream=width,height -of csv=p=0")
def probe_one_liners(ctx):
    cwd = ctx["cwd"]
    d = bash('ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 src.mp4', cwd)
    close(float(d.stdout), SRC_DUR, 0.1, "duration one-liner")
    r = bash('ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 src.mp4', cwd)
    expect(r.stdout.strip() == f"{W},{H}", f"resolution one-liner printed {r.stdout.strip()!r}")
    f = bash('ffprobe -v error -select_streams v:0 -show_entries stream=r_frame_rate '
             '-of default=noprint_wrappers=1:nokey=1 src.mp4', cwd)
    expect(f.stdout.strip() == f"{FPS}/1", f"fps one-liner printed {f.stdout.strip()!r}")


@case("video-edit/SKILL.md", 'ffmpeg -i "$INPUT_FILE" -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-work/audio.wav')
def extract_audio(ctx):
    bash('ffmpeg -y -i src.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 ./video-work/audio.wav 2>/dev/null', ctx["cwd"])
    a = stream(probe(ctx["work"] / "audio.wav"), "audio")
    expect((a["codec_name"], a["sample_rate"], a["channels"]) == ("pcm_s16le", "16000", 1),
           f"got {a['codec_name']} {a['sample_rate']} Hz {a['channels']} ch")


@case("video-edit/SKILL.md", '-af "silencedetect=noise=${SILENCE_THRESHOLD}dB:d=${MIN_GAP}" -f null - 2>&1')
def silence_detect_and_parse(ctx):
    script = ctx["skills"] / "video-edit/scripts/parse_silence.py"
    src = ctx["cwd"] / "src.mp4"
    r = bash(f'ffmpeg -i src.mp4 -af "silencedetect=noise=-30dB:d=0.5" -f null - 2>&1 | grep "silence_" '
             f'| "{sys.executable}" "{script}" {PAD} {SRC_DUR} "{src}"', ctx["cwd"])
    out = json.loads(r.stdout.strip().splitlines()[-1])
    expect(out["total_silences"] == 1, f"expected 1 silence, parse_silence.py found {out['total_silences']}")
    close(out["removed_duration"], GAP[1] - GAP[0] - 2 * PAD, 0.1, "removed_duration")
    expect((ctx["work"] / "segments.txt").exists(), "segments.txt not written")
    ctx["kept"] = SRC_DUR - out["removed_duration"]


@case("video-edit/SKILL.md", "-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart \\\n  ./video-work/silence_removed.mp4")
def concat_cut(ctx):
    kept = needs(ctx, "kept")
    ff(ctx["cwd"], "-f", "concat", "-safe", "0", "-i", "./video-work/segments.txt",
       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
       "-movflags", "+faststart", "./video-work/silence_removed.mp4")
    av(ctx["work"] / "silence_removed.mp4", expected=kept, tol=0.1)
    ctx["cut"] = ctx["work"] / "silence_removed.mp4"


@case("video-edit/SKILL.md", '-vf "$(cat ./video-work/zoom_filter.txt)"')
def zoom(ctx):
    cut = needs(ctx, "cut")
    length = dur(probe(cut), "video")
    work = ctx["work"]
    (work / "transcript.json").write_text(json.dumps({"language": "en", "segments": [
        {"start": 0.0, "end": 3.0, "text": "Hello there everyone"},
        {"start": 3.0, "end": 6.0, "text": "This part is really important"},
        {"start": 6.0, "end": length, "text": "Okay, moving on"}]}))
    face = {"x": 0.4, "y": 0.3, "w": 0.2, "h": 0.3}
    (work / "face_data.json").write_text(json.dumps({
        "width": W, "height": H, "reference_face": face,
        "frames": [{"time": round(i * 0.25, 2), "face": face} for i in range(int(length * 4))]}))
    cfg = ctx["skills"] / "video-config.json"
    r = run([sys.executable, str(ctx["skills"] / "video-edit/scripts/zoom_plan.py"), str(cfg),
             "talking_head", str(FPS)], ctx["cwd"])
    expect(json.loads(r.stdout)["zoom_changes"] >= 2, f"expected zoom in and out, got {r.stdout.strip()}")
    vf = (work / "zoom_filter.txt").read_text()
    ff(ctx["cwd"], "-i", str(cut), "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "18",
       "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "./video-work/zoomed.mp4")
    zoomed = work / "zoomed.mp4"
    p = av(zoomed, expected=length, tol=2 * ONE_FRAME)
    expect(size(p) == (W, H), f"zoomed size {size(p)}")
    still = diff(frame(cut, 1.0), frame(zoomed, 1.0))
    punched = diff(frame(cut, 4.5), frame(zoomed, 4.5))
    expect(still < 6, f"normal section changed (mean diff {still:.1f}); zoom applied where it shouldn't")
    expect(punched > 12, f"punched-in section looks unzoomed (mean diff {punched:.1f})")
    ctx["current"] = zoomed


@case("video-edit/SKILL.md", "-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart ./video-work/color_corrected.mp4")
def color(ctx):
    src = ctx.get("current", ctx["cwd"] / "src.mp4")
    ff(ctx["cwd"], "-i", str(src), "-vf",
       "colorbalance=rs=0.05:bs=-0.05,curves=master='0/0 0.25/0.20 0.5/0.52 0.75/0.82 1/1',eq=brightness=0.05",
       "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy",
       "-movflags", "+faststart", "./video-work/color_corrected.mp4")
    out = ctx["work"] / "color_corrected.mp4"
    av(out, expected=dur(probe(src), "video"), tol=2 * ONE_FRAME)
    expect(diff(frame(src, 2.0), frame(out, 2.0)) > 2, "color chain changed nothing")
    ctx["current"] = out


@case("video-edit/SKILL.md", CHAIN)
def audio_mastering(ctx):
    src = ctx.get("current", ctx["cwd"] / "src.mp4")
    r = bash(f'ffmpeg -hide_banner -i "{src}" -af "{CHAIN}loudnorm=I={LUFS}:TP={TP}:LRA={LRA}:print_format=json" '
             f'-f null - 2> ./video-work/loudnorm_pass1.txt', ctx["cwd"])
    m = loudnorm_json((ctx["work"] / "loudnorm_pass1.txt").read_text())
    af = (f"{CHAIN}loudnorm=I={LUFS}:TP={TP}:LRA={LRA}:measured_i={m['input_i']}:measured_tp={m['input_tp']}"
          f":measured_lra={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    ff(ctx["cwd"], "-i", str(src), "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
       "-movflags", "+faststart", "./video-work/edited.mp4")
    out = ctx["work"] / "edited.mp4"
    p = av(out, expected=dur(probe(src), "video"), tol=2 * ONE_FRAME, sync=0.05)
    a = stream(p, "audio")
    expect((a["codec_name"], a["sample_rate"]) == ("aac", "48000"), f"audio {a['codec_name']} {a['sample_rate']}")
    lo = measured_loudness(out, ctx["cwd"])
    close(float(lo["input_i"]), LUFS, 1.5, "integrated loudness after mastering (LUFS)")
    expect(float(lo["input_tp"]) <= TP + 0.5, f"true peak {lo['input_tp']} dBTP over {TP}")
    ctx["edited"] = out
    del r


@case("video-edit/ffmpeg-chains.md", "crop=iw/1.3:ih/1.3:min(max(cx*iw-iw/1.3/2\\,0)\\,iw-iw/1.3):min(max(cy*ih-ih/1.3/2\\,0)\\,ih-ih/1.3),scale={W}:{H}")
def static_crop(ctx):
    for cx, cy in ((0.5, 0.4), (0.98, 0.02)):  # centred, and a face at the corner (clamped)
        vf = (f"crop=iw/1.3:ih/1.3:min(max({cx}*iw-iw/1.3/2\\,0)\\,iw-iw/1.3)"
              f":min(max({cy}*ih-ih/1.3/2\\,0)\\,ih-ih/1.3),scale={W}:{H}")
        ff(ctx["cwd"], "-t", "1", "-i", "src.mp4", "-vf", vf, "-an", "./video-work/crop.mp4")
        expect(size(probe(ctx["work"] / "crop.mp4")) == (W, H), f"crop at ({cx},{cy}) wrong size")


@case("video-ad/SKILL.md", "afade=t=in:d=0.067,afade=t=out:st=1.433:d=0.067[a0]")
def ad_splice(ctx):
    fc = ("[0:v]trim=start=0.5:end=2.0,setpts=PTS-STARTPTS[v0];"
          "[0:a]atrim=start=0.5:end=2.0,asetpts=PTS-STARTPTS,afade=t=in:d=0.067,afade=t=out:st=1.433:d=0.067[a0];"
          "[0:v]trim=start=4.2:end=6.0,setpts=PTS-STARTPTS[v1];"
          "[0:a]atrim=start=4.2:end=6.0,asetpts=PTS-STARTPTS,afade=t=in:d=0.067,afade=t=out:st=1.733:d=0.067[a1];"
          "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    ff(ctx["cwd"], "-i", "src.mp4", "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
       "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "./video-work/ad_base.mp4")
    av(ctx["work"] / "ad_base.mp4", expected=1.5 + 1.8, tol=ONE_FRAME, sync=0.05)
    ctx["ad_base"] = ctx["work"] / "ad_base.mp4"


REFRAMES = {  # dr-marketing.md → Reframe Commands
    "youtube": ("scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2", (1920, 1080)),
    "reels": ("crop=ih*9/16:ih:min(max(CX*iw-ih*9/32\\,0)\\,iw-ih*9/16):0,scale=1080:1920", (1080, 1920)),
    "meta_1x1": ("crop=ih:ih:min(max(CX*iw-ih/2\\,0)\\,iw-ih):0,scale=1080:1080", (1080, 1080)),
    "meta_4x5": ("crop=ih*4/5:ih:min(max(CX*iw-ih*2/5\\,0)\\,iw-ih*4/5):0,scale=1080:1350", (1080, 1350)),
}


@case("video-ad/dr-marketing.md", "crop=ih*4/5:ih:min(max(CX*iw-ih*2/5\\,0)\\,iw-ih*4/5):0,scale=1080:1350")
def ad_reframes(ctx):
    doc = (ctx["skills"] / "video-ad/dr-marketing.md").read_text()
    for name, (vf, want) in REFRAMES.items():
        expect(vf in doc, f"doc drift: dr-marketing.md no longer has the {name} reframe `{vf}`")
        for cx in (0.62, 0.02, 0.98):  # face-anchored, and clamped at both edges
            ff(ctx["cwd"], "-t", "1", "-i", "src.mp4", "-vf", vf.replace("CX", str(cx)), "-an",
               f"./video-work/reframe_{name}.mp4")
            got = size(probe(ctx["work"] / f"reframe_{name}.mp4"))
            expect(got == want, f"{name} at CX={cx}: {got}, expected {want}")


@case("video-ad/SKILL.md", "scale=1080:1920,ass=$OUT/captions/reels_30s_hook-pain.ass")
def ad_captions(ctx):
    base = needs(ctx, "ad_base")
    ass = ctx["work"] / "captions.ass"
    ass.write_text(
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,DM Sans,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,320,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.00,0:00:03.00,Default,,0,0,0,,STOP SCROLLING NOW\n")
    crop = "crop=ih*9/16:ih:min(max(0.62*iw-ih*9/32\\,0)\\,iw-ih*9/16):0,scale=1080:1920"
    common = ["-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p",
              "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart"]
    ff(ctx["cwd"], "-i", str(base), "-vf", f"{crop},ass={ass}", *common, "./video-work/ad_reels.mp4")
    ff(ctx["cwd"], "-i", str(base), "-vf", crop, *common, "./video-work/ad_reels_nocap.mp4")
    out = ctx["work"] / "ad_reels.mp4"
    p = av(out, expected=dur(probe(base), "video"), tol=ONE_FRAME, sync=0.05)
    expect(size(p) == (1080, 1920), f"reels size {size(p)}")
    burned = diff(frame(out, 1.0, 36, 64), frame(ctx["work"] / "ad_reels_nocap.mp4", 1.0, 36, 64))
    expect(burned > 0.5, f"captions not visible (mean diff {burned:.2f})")


@case("video-finalize/overlay-assembly.md", "fade=t=in:st=0:d=0.5:alpha=1,fade=t=out:st=3.5:d=0.5:alpha=1,setpts=PTS+80.0/TB[br1]")
def assembly(ctx):
    base = ctx.get("edited", ctx["cwd"] / "src.mp4")
    length = dur(probe(base), "video")
    # overlay 2.0-4.0 s (opaque red box on a transparent canvas); b-roll 6.0-8.0 s
    fc = (f"[1:v]setpts=PTS-STARTPTS+2.0/TB,scale={W}:{H}:force_original_aspect_ratio=decrease,format=yuva420p,"
          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x00000000[ov1];"
          f"[0:v][ov1]overlay=enable='between(t,2.0,4.0)':eof_action=pass[tmp1];"
          f"[2:v]trim=start=0:end=2.0,setpts=PTS-STARTPTS,scale={W}:{H}:force_original_aspect_ratio=increase,"
          f"crop={W}:{H},format=yuva420p,colorchannelmixer=aa=1,fade=t=in:st=0:d=0.5:alpha=1,"
          f"fade=t=out:st=1.5:d=0.5:alpha=1,setpts=PTS+6.0/TB[br1];"
          f"[tmp1][br1]overlay=enable='between(t,6.0,8.0)':eof_action=pass[final_video]")
    log = ctx["work"] / "ffmpeg-assembly.log"
    with open(log, "w") as err:
        r = subprocess.run(["ffmpeg", "-y", "-i", str(base), "-c:v", "libvpx-vp9", "-i", "overlay.webm",
                            "-i", "broll.mp4", "-filter_complex", fc, "-map", "[final_video]", "-map", "0:a",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                            "-c:a", "copy", "-movflags", "+faststart", "./video-work/assembled.mp4"],
                           cwd=ctx["cwd"], stderr=err, stdout=subprocess.DEVNULL)
    expect(r.returncode == 0, f"assembly exit {r.returncode}; see {log}")
    out = ctx["work"] / "assembled.mp4"
    av(out, expected=length, tol=2 * ONE_FRAME, sync=0.05)
    # control: the same base through the same encoder settings with no overlays, so outside the
    # overlay windows the assembled frames must match it almost exactly (re-encode noise cancels out)
    ff(ctx["cwd"], "-i", str(base), "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
       "-pix_fmt", "yuv420p", "./video-work/control.mp4")
    ctrl = ctx["work"] / "control.mp4"
    c3, o3 = frame(ctrl, 3.0), frame(out, 3.0)
    r_, g_, b_ = pixel(o3, 32, 18)
    expect(r_ > 150 and g_ < 90 and b_ < 90, f"overlay box missing at 3.0 s (centre pixel {r_, g_, b_})")
    corner = diff(pixel(c3, 3, 3), pixel(o3, 3, 3))
    expect(corner < 10, f"overlay's transparent area isn't transparent at 3.0 s (corner diff {corner:.0f})")
    for t, what in ((1.0, "before any overlay"), (5.0, "between overlay and b-roll"), (9.0, "after the b-roll")):
        d = diff(frame(ctrl, t), frame(out, t))
        expect(d < 1.5, f"picture changed {what} ({t} s, mean diff {d:.2f} vs control)")
    d = diff(frame(ctrl, 7.0), frame(out, 7.0))
    expect(d > 20, f"b-roll not visible at 7.0 s (mean diff {d:.1f})")
    ctx["assembled"] = out


@case("video-finalize/SKILL.md", "ffmpeg -y -ss 15.0 -i ./video-work/assembled.mp4 -frames:v 1 ./video-work/check_001.jpg")
def check_frame(ctx):
    src = needs(ctx, "assembled")
    ff(ctx["cwd"], "-ss", "3.0", "-i", str(src), "-frames:v", "1", "./video-work/check_001.jpg")
    expect(size(probe(ctx["work"] / "check_001.jpg")) == (W, H), "check frame wrong size")


@case("video-finalize/overlay-assembly.md", ":offset=${OFFSET}:linear=true")
def finalize_loudness(ctx):
    src = needs(ctx, "assembled")
    m = measured_loudness(src, ctx["cwd"])
    af = (f"loudnorm=I={LUFS}:TP={TP}:LRA={LRA}:measured_i={m['input_i']}:measured_tp={m['input_tp']}"
          f":measured_lra={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    ff(ctx["cwd"], "-i", str(src), "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
       "./video-work/loudness_fixed.mp4")
    out = ctx["work"] / "loudness_fixed.mp4"
    av(out, expected=dur(probe(src), "video"), tol=2 * ONE_FRAME, sync=0.05)
    close(float(measured_loudness(out, ctx["cwd"])["input_i"]), LUFS, 1.5, "loudness after fix (LUFS)")


@case("video-finalize/SKILL.md", "-map 0 -map_metadata 0 -map_chapters 1 -c copy")
def metadata_and_chapters(ctx):
    # tag the input (stream copy) so the test can tell whether -map_metadata 0 keeps the input's tags
    ff(ctx["cwd"], "-i", str(ctx.get("assembled", ctx["cwd"] / "src.mp4")), "-c", "copy",
       "-metadata", "artist=smoke-source", "./video-work/tagged.mp4")
    src = ctx["work"] / "tagged.mp4"
    length = dur(probe(src), "video")
    (ctx["work"] / "chapters.ffmeta").write_text(
        ";FFMETADATA1\n"
        "[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=4000\ntitle=Intro\n\n"
        "[CHAPTER]\nTIMEBASE=1/1000\nSTART=4000\nEND=8000\ntitle=Middle\n\n"
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART=8000\nEND={int(length * 1000)}\ntitle=End\n")
    ff(ctx["cwd"], "-i", str(src), "-i", "./video-work/chapters.ffmeta", "-map", "0", "-map_metadata", "0",
       "-map_chapters", "1", "-c", "copy", "-metadata", "title=Smoke title", "-metadata", "description=Smoke desc",
       "-metadata", "date=2026-01-01", "-movflags", "+faststart", "./video-work/final.mp4")
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags=title,description,date,artist",
             "-show_chapters", "-of", "json", "./video-work/final.mp4"], ctx["cwd"])
    p = json.loads(r.stdout)
    tags = {k.lower(): v for k, v in p["format"].get("tags", {}).items()}
    for k, v in (("title", "Smoke title"), ("description", "Smoke desc"), ("date", "2026-01-01")):
        expect(tags.get(k) == v, f"tag {k} = {tags.get(k)!r}")
    expect(tags.get("artist") == "smoke-source", "source tags lost (expected -map_metadata 0 to keep them)")
    expect(len(p.get("chapters", [])) == 3, f"{len(p.get('chapters', []))} chapters, expected 3")
    close(float(p["format"]["duration"]), length, 1.0, "final duration")


@case("video-analyze/SKILL.md", 'ffmpeg -i "$INPUT_FILE" -vf "fps=1/5" ./video-analysis/frames/interval_%04d.jpg')
def analyze_interval_frames(ctx):
    (ctx["cwd"] / "video-analysis/frames").mkdir(parents=True, exist_ok=True)
    ff(ctx["cwd"], "-i", "src.mp4", "-vf", "fps=1/5", "./video-analysis/frames/interval_%04d.jpg")
    n = len(list((ctx["cwd"] / "video-analysis/frames").glob("interval_*.jpg")))
    expect(2 <= n <= 3, f"{n} interval frames from a {SRC_DUR:.0f} s clip at 1/5 fps")


@case("video-analyze/SKILL.md", "-vf \"select='gt(scene,0.3)',showinfo\" -fps_mode vfr")
def analyze_scene_frames(ctx):
    cwd = ctx["cwd"]
    bash("ffmpeg -i scenes.mp4 -vf \"select='gt(scene,0.3)',showinfo\" -fps_mode vfr "
         "./video-analysis/frames/scene_%04d.jpg 2>&1 | grep \"pts_time\" > ./video-analysis/scene_times.txt", cwd)
    files = sorted((cwd / "video-analysis/frames").glob("scene_*.jpg"))
    lines = (cwd / "video-analysis/scene_times.txt").read_text().splitlines()
    expect(len(files) == 2, f"{len(files)} scene frames from a clip with 2 cuts")
    expect(len(lines) == len(files), f"{len(lines)} lines in scene_times.txt vs {len(files)} frames")
    expect([f.name for f in files] == ["scene_0001.jpg", "scene_0002.jpg"],
           f"scene frames not numbered 1, 2: {[f.name for f in files]}")
    times = [float(re.search(r"pts_time:([\d.]+)", ln).group(1)) for ln in lines]
    close(times[0], 2.0, 0.1, "first scene cut time")
    close(times[1], 4.0, 0.1, "second scene cut time")


@case("video-analyze/SKILL.md", 'ffmpeg -ss ${t} -i "$INPUT_FILE" -frames:v 1 ./video-analysis/frames/target_${t}s.jpg')
def analyze_target_frame(ctx):
    bash('t=7; ffmpeg -ss ${t} -i src.mp4 -frames:v 1 ./video-analysis/frames/target_${t}s.jpg 2>/dev/null', ctx["cwd"])
    expect((ctx["cwd"] / "video-analysis/frames/target_7s.jpg").exists(), "target frame not written")


SKIPPED = [
    ("video-edit", "transcribe.py, detect_faces.py, detect_content.py (need the video venv)"),
    ("video-animate", "Remotion render and studio"),
    ("video-analyze", "local and OpenAI transcription"),
]


# ---------------------------------------------------------------- fixtures and runner

def make_fixtures(cwd):
    ff(cwd, "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r={FPS}:d={SRC_DUR}",
       "-f", "lavfi", "-i", f"aevalsrc='0.3*sin(2*PI*440*t)*not(between(t,{GAP[0]},{GAP[1]}))':s=48000:d={SRC_DUR}:c=stereo",
       "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "128k", "-shortest", "src.mp4")
    ff(cwd, "-f", "lavfi", "-i", f"color=c=black@0.0:s={W}x{H}:r={FPS}:d=2,format=rgba,"
       f"drawbox=x={W // 2 - 100}:y={H // 2 - 100}:w=200:h=200:color=red@1.0:t=fill:replace=1",
       "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-b:v", "0", "-crf", "30",
       "-an", "overlay.webm")
    ff(cwd, "-f", "lavfi", "-i", f"mandelbrot=s=640x360:r={FPS}", "-t", "3",
       "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "broll.mp4")
    ff(cwd, "-f", "lavfi", "-i", f"color=c=red:s=320x240:r={FPS}:d=2",
       "-f", "lavfi", "-i", f"color=c=blue:s=320x240:r={FPS}:d=2",
       "-f", "lavfi", "-i", f"color=c=green:s=320x240:r={FPS}:d=2",
       "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", "-c:v", "libx264", "-pix_fmt", "yuv420p", "scenes.mp4")
    # the overlay must really be an opaque box on a transparent canvas, or the assembly checks prove nothing
    a = stream(probe(cwd / "overlay.webm"), "video")
    expect(a.get("tags", {}).get("alpha_mode") == "1", "fixture overlay.webm has no alpha channel")
    r = subprocess.run(["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", "overlay.webm", "-ss", "1",
                        "-frames:v", "1", "-vf", "scale=64:36,format=rgba", "-f", "rawvideo", "-"],
                       cwd=cwd, capture_output=True)
    centre, corner = r.stdout[(18 * 64 + 32) * 4 + 3], r.stdout[(3 * 64 + 3) * 4 + 3]
    expect(r.returncode == 0 and centre > 240 and corner < 15,
           f"fixture overlay alpha wrong: centre {centre}, corner {corner} (want opaque box, clear corner)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skills-dir", default=str(Path(__file__).resolve().parent.parent / "skills"),
                    help="folder holding video-edit/, video-ad/ … and video-config.json (default: this repo's skills/)")
    ap.add_argument("--keep", action="store_true", help="keep the temp folder for inspection")
    args = ap.parse_args()
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"smoke-video-skills: {tool} not found on PATH")
    skills = Path(args.skills_dir).expanduser().resolve()
    if not (skills / "video-config.json").exists():
        sys.exit(f"smoke-video-skills: no video-config.json in {skills}")

    tmp = Path(tempfile.mkdtemp(prefix="smoke-video-"))
    (tmp / "video-work").mkdir()
    ctx = {"cwd": tmp, "work": tmp / "video-work", "skills": skills}
    failed = 0
    try:
        try:
            make_fixtures(tmp)
        except Fail as e:
            sys.exit(f"smoke-video-skills: fixtures failed: {e}")
        for fn, doc, snippet in CASES:
            text = (skills / doc).read_text()
            where = f"{doc}:{text[:text.index(snippet)].count(chr(10)) + 1}" if snippet in text else doc
            try:
                if snippet not in text:
                    raise Fail(f"doc drift: {doc} no longer contains `{snippet[:70]}`; update this case")
                fn(ctx)
                print(f"PASS  {fn.__name__:<26} {where}")
            except Fail as e:
                failed += 1
                print(f"FAIL  {fn.__name__:<26} {where}\n      {str(e).strip()}".replace("\n", "\n      "))
        for skill, what in SKIPPED:
            print(f"SKIP  {skill:<26} {what}")
    finally:
        if args.keep:
            print(f"\nkept {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{len(CASES) - failed} passed, {failed} failed, {len(SKIPPED)} skipped")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
