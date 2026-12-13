#!/usr/bin/env python3
"""Turn Mac screen recordings, your own camera footage and AI-twin clips into
1080x1920 (9:16) videos for Shorts, Reels and TikTok.

Needs only Python 3 and ffmpeg (Mac: `brew install ffmpeg`).
Optional auto-captions: `brew install openai-whisper`.

One clip:
  python3 tools/vertical.py render --screen demo.mov --face me.mov --layout bubble \
      --title "3 AI tools for trades" --captions auto -o short.mp4

A hybrid video (you + AI twin + screen) from a plan file:
  python3 tools/vertical.py build plan.json -o final.mp4

Layouts:
  face    talking head fills the frame (you or your AI twin)
  screen  screen recording on a blurred background, with title (voice optional)
  bubble  screen recording with your face in a circle
  stack   screen on top, face underneath

See playbook/operations/11-hybrid-recording.md for the full workflow.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

W, H, FPS = 1080, 1920, 30
FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
NAMED_CROPS = {  # fractions of the screen: x, y, w, h
    "left": (0, 0, 0.5, 1), "right": (0.5, 0, 0.5, 1),
    "top-left": (0, 0, 0.5, 0.5), "top-right": (0.5, 0, 0.5, 0.5),
    "bottom-left": (0, 0.5, 0.5, 0.5), "bottom-right": (0.5, 0.5, 0.5, 0.5),
    "centre": (0.2, 0.15, 0.6, 0.7), "center": (0.2, 0.15, 0.6, 0.7),
}
# Where captions sit (distance of the text's bottom edge from the frame's bottom),
# kept clear of the Shorts/Reels buttons and caption area.
CAPTION_MARGIN = {"face": 420, "screen": 420, "bubble": 300, "stack": 900}


def die(msg):
    sys.exit(f"vertical: {msg}")


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        die(f"command failed: {' '.join(cmd[:3])} ...\n{r.stderr[-2500:]}")
    return r.stdout


def probe(path):
    if not os.path.exists(path):
        die(f"file not found: {path}")
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    return {
        "duration": float(info["format"].get("duration", 0) or 0),
        "audio": any(s["codec_type"] == "audio" for s in info["streams"]),
        "w": int(v["width"]) if v else 0,
        "h": int(v["height"]) if v else 0,
    }


def crop_filter(crop, w, h):
    if not crop:
        return ""
    if crop in NAMED_CROPS:
        vals = NAMED_CROPS[crop]
    else:
        try:
            vals = tuple(float(x) for x in re.split(r"[,:x ]+", crop.strip()))
        except ValueError:
            vals = ()
        if len(vals) != 4:
            die(f'crop must be a name ({", ".join(NAMED_CROPS)}) or "x,y,w,h"; got {crop!r}')
    if all(0 <= x <= 1 for x in vals):  # fractions of the frame
        vals = (vals[0] * w, vals[1] * h, vals[2] * w, vals[3] * h)
    x, y, cw, ch = (int(round(v)) // 2 * 2 for v in vals)
    cw, ch = min(cw, w - x), min(ch, h - y)
    if cw <= 0 or ch <= 0:
        die(f"crop {crop!r} is outside the {w}x{h} video")
    return f"crop={cw}:{ch}:{x}:{y},"


def srt_time(t):
    hh, mm, rest = t.replace(",", ".").split(":")
    return int(hh) * 3600 + int(mm) * 60 + float(rest)


def ass_time(s):
    s = max(0.0, s)
    cs = int(round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def srt_to_ass(srt_path, ass_path, shift, duration, margin, max_words=5):
    """Converts an SRT to big, bold vertical-video captions, at most `max_words` per screen."""
    text = open(srt_path, encoding="utf-8-sig").read()
    events = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        tl = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if tl is None:
            continue
        a, b = (srt_time(x.strip().split()[0]) for x in lines[tl].split("-->"))
        words = re.sub(r"<[^>]+>|\{[^}]*\}", "", " ".join(lines[tl + 1:])).split()
        if not words:
            continue
        chunks = [words[i:i + max_words] for i in range(0, len(words), max_words)]
        step = (b - a) / len(chunks)
        for i, c in enumerate(chunks):
            s, e = a + i * step - shift, a + (i + 1) * step - shift
            if e <= 0 or s >= duration:
                continue
            events.append(f"Dialogue: 0,{ass_time(s)},{ass_time(min(e, duration))},Cap,,0,0,0,,{' '.join(c)}")
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial,82,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,70,70,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(ass_path, "w", encoding="utf-8").write(head + "\n".join(events) + "\n")
    return len(events)


def auto_captions(src, start, duration, tmp, idx):
    whisper = shutil.which("whisper")
    if not whisper:
        die('captions "auto" needs Whisper: run `brew install openai-whisper`, or pass an .srt file '
            "(Descript and CapCut can export one).")
    wav = os.path.join(tmp, f"seg{idx}.wav")
    run(["ffmpeg", "-y", "-v", "error", "-ss", str(start), "-t", str(duration), "-i", src,
         "-vn", "-ac", "1", "-ar", "16000", wav])
    run([whisper, wav, "--model", "small", "--language", "en", "--output_format", "srt",
         "--output_dir", tmp, "--word_timestamps", "True", "--max_words_per_line", "5",
         "--fp16", "False", "--verbose", "False"])
    return os.path.join(tmp, f"seg{idx}.srt")


def hexcolour(c):
    c = c.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        die(f"accent must be a hex colour like #2457d6, got {c!r}")
    return "0x" + c


def render_segment(seg, out, opts, tmp, idx):
    layout = seg.get("layout") or ("bubble" if seg.get("screen") and seg.get("face") else
                                   "screen" if seg.get("screen") else "face")
    if layout not in CAPTION_MARGIN:
        die(f"unknown layout {layout!r} (use face, screen, bubble or stack)")
    screen, face, voice = seg.get("screen"), seg.get("face"), seg.get("voice")
    if layout in ("screen", "bubble", "stack") and not screen:
        die(f"segment {idx + 1}: layout {layout!r} needs a screen recording")
    if layout in ("face", "bubble", "stack") and not face:
        die(f"segment {idx + 1}: layout {layout!r} needs a face clip (you or your AI twin)")

    start = float(seg.get("start", 0))
    lead = voice or face or screen
    lead_info = probe(lead)
    end = float(seg["end"]) if seg.get("end") is not None else lead_info["duration"]
    dur = round(end - start, 3)
    if dur <= 0:
        die(f"segment {idx + 1}: nothing to render (start {start}, end {end})")

    inputs, f = [], []

    def add(*args):
        inputs.extend(args)
        return sum(1 for a in inputs if a == "-i") - 1

    accent = hexcolour(seg.get("accent") or opts["accent"])
    if screen:
        si = probe(screen)
        offs = start + float(seg.get("screen_offset", 0))
        s_in = add("-ss", str(max(0.0, offs)), "-i", screen)
        crop = crop_filter(seg.get("crop"), si["w"], si["h"])
        f.append(f"[{s_in}:v]{crop}setsar=1,fps={FPS},tpad=stop_mode=clone:stop=-1,split[sbg][sfg]")
    if face:
        f_in = add("-ss", str(start), "-i", face)
        f.append(f"[{f_in}:v]setsar=1,fps={FPS},tpad=stop_mode=clone:stop=-1[fsrc]")
    if voice:
        v_in = add("-ss", str(start), "-i", voice)

    def screen_panel(pw, ph, label, fg_w, fg_h, cy):
        f.append(f"[sbg]scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph},"
                 f"boxblur=28:2,eq=brightness=-0.18[bg{label}]")
        f.append(f"[sfg]scale={fg_w}:{fg_h}:force_original_aspect_ratio=decrease,setsar=1,"
                 f"pad=iw+12:ih+12:6:6:color={accent}[fg{label}]")
        f.append(f"[bg{label}][fg{label}]overlay=(W-w)/2:{cy}-h/2[{label}]")

    if layout == "face":
        f.append(f"[fsrc]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}[base]")
    elif layout == "screen":
        screen_panel(W, H, "base", W - 60, 1200, 940)
    elif layout == "bubble":
        screen_panel(W, H, "scr", W - 60, 1100, 880)
        mask = os.path.join(tmp, "mask.png")
        if not os.path.exists(mask):
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=black:s=600x600",
                 "-vf", "format=gray,geq=lum='255*lte(hypot(X-299.5,Y-299.5),299)'", "-frames:v", "1", mask])
        m_in = add("-loop", "1", "-i", mask)
        f.append(f"[{m_in}:v]format=gray,split[m1][m2]")
        f.append("[m1]scale=400:400[mf]")
        f.append("[m2]scale=420:420[mr]")
        f.append("[fsrc]scale=400:400:force_original_aspect_ratio=increase,crop=400:400,format=rgba[fc]")
        f.append("[fc][mf]alphamerge[bub]")
        f.append(f"color=c={accent}:s=420x420:r={FPS},format=rgba[ring0]")
        f.append("[ring0][mr]alphamerge[ring]")
        f.append(f"[scr][ring]overlay={W - 470}:{H - 900}:shortest=1[scr2]")
        f.append(f"[scr2][bub]overlay={W - 460}:{H - 890}:shortest=1[base]")
    else:  # stack
        half = H // 2
        screen_panel(W, half, "top", W - 50, half - 340, 640)
        f.append(f"[fsrc]scale={W}:{half}:force_original_aspect_ratio=increase,crop={W}:{half}[bot]")
        f.append("[top][bot]vstack[base]")

    chain = []
    title = seg.get("title", opts.get("title"))
    if title:
        tf = os.path.join(tmp, f"title{idx}.txt")
        open(tf, "w", encoding="utf-8").write(title)
        chain.append(f"drawtext=fontfile=font.ttf:textfile={os.path.basename(tf)}:fontsize=56:fontcolor=white:"
                     f"box=1:boxcolor={accent}@0.95:boxborderw=26:x=(w-text_w)/2:y=120")
    handle = seg.get("handle", opts.get("handle"))
    if handle:
        hf = os.path.join(tmp, f"handle{idx}.txt")
        open(hf, "w", encoding="utf-8").write(handle)
        chain.append(f"drawtext=fontfile=font.ttf:textfile={os.path.basename(hf)}:fontsize=34:"
                     f"fontcolor=white@0.85:shadowcolor=black@0.6:shadowx=2:shadowy=2:x=(w-text_w)/2:y={250 if title else 120}")

    caps = seg.get("captions", opts.get("captions"))
    if caps:
        if caps == "auto":
            srt, shift = auto_captions(lead, start, dur, tmp, idx), 0.0
        else:
            srt, shift = caps, start
            if not os.path.exists(srt):
                die(f"captions file not found: {srt}")
        ass = os.path.join(tmp, f"caps{idx}.ass")
        n = srt_to_ass(srt, ass, shift, dur, CAPTION_MARGIN[layout])
        if n:
            chain.append(f"ass={os.path.basename(ass)}")
    chain.append("format=yuv420p")
    f.append(f"[base]{','.join(chain)}[v]")

    # Audio: a voiceover file beats the face clip, which beats the screen recording.
    if voice and probe(voice)["audio"]:
        a_src = f"{v_in}:a"
    elif face and probe(face)["audio"]:
        a_src = f"{f_in}:a"
    elif screen and probe(screen)["audio"]:
        a_src = f"{s_in}:a"
    else:
        a_in = add("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo")
        a_src = f"{a_in}:a"
    f.append(f"[{a_src}]aresample=48000,aformat=channel_layouts=stereo,apad[a]")

    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(f),
           "-map", "[v]", "-map", "[a]", "-t", str(dur), "-r", str(FPS),
           "-c:v", "libx264", "-preset", opts["preset"], "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", out]
    run(cmd, cwd=tmp)
    print(f"  segment {idx + 1}: {layout}, {dur:.1f}s")
    return dur


def build(plan, out, base_dir):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        die("ffmpeg isn't installed. On a Mac run: brew install ffmpeg")
    segs = plan.get("segments") or []
    if not segs:
        die("the plan has no segments")
    font = plan.get("font") or next((p for p in FONTS if os.path.exists(p)), None)
    if not font or not os.path.exists(font):
        die("no font found; pass one with --font /path/to/font.ttf")
    opts = {
        "accent": plan.get("accent", "#2457d6"),
        "title": plan.get("title"),
        "handle": plan.get("handle"),
        "captions": plan.get("captions"),
        "preset": plan.get("preset", "medium"),
        "font": font,
    }
    for seg in segs:
        for k in ("screen", "face", "voice"):
            if seg.get(k):
                seg[k] = os.path.abspath(os.path.join(base_dir, os.path.expanduser(seg[k])))
        if seg.get("captions") and seg["captions"] != "auto":
            seg["captions"] = os.path.abspath(os.path.join(base_dir, os.path.expanduser(seg["captions"])))
    if opts["captions"] and opts["captions"] != "auto":
        opts["captions"] = os.path.abspath(os.path.join(base_dir, os.path.expanduser(opts["captions"])))

    out = os.path.abspath(out)
    with tempfile.TemporaryDirectory(prefix="vertical-") as tmp:
        shutil.copy(font, os.path.join(tmp, "font.ttf"))
        parts, total = [], 0.0
        print(f"Rendering {len(segs)} segment(s) at {W}x{H}...")
        for i, seg in enumerate(segs):
            p = os.path.join(tmp, f"part{i:03d}.mp4")
            total += render_segment(seg, p, opts, tmp, i)
            parts.append(p)
        if len(parts) == 1:
            shutil.move(parts[0], out)
        else:
            lst = os.path.join(tmp, "list.txt")
            open(lst, "w").write("".join(f"file '{os.path.basename(p)}'\n" for p in parts))
            run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
                 "-c", "copy", "-movflags", "+faststart", out], cwd=tmp)
    print(f"Done: {out} ({total:.1f}s)")
    if total > 180:
        print("Note: over 3 minutes, so YouTube won't treat it as a Short.")


def main():
    ap = argparse.ArgumentParser(description="Make 9:16 videos from screen recordings, your camera and AI-twin clips.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("render", help="render one clip")
    r.add_argument("--layout", choices=list(CAPTION_MARGIN))
    r.add_argument("--screen", help="screen recording (.mov/.mp4)")
    r.add_argument("--face", help="you on camera, or an AI-twin clip from HeyGen etc.")
    r.add_argument("--voice", help="voiceover audio (e.g. ElevenLabs .mp3); used instead of the clips' sound")
    r.add_argument("--crop", help='zoom into part of the screen: left, right, top-left, centre... or "x,y,w,h" (pixels or 0–1 fractions)')
    r.add_argument("--screen-offset", type=float, default=0, help="seconds to skip at the start of the screen recording to line it up")
    r.add_argument("--start", type=float, default=0)
    r.add_argument("--end", type=float)
    r.add_argument("--title")
    r.add_argument("--handle", help='small brand line under the title, e.g. "wirral.ai"')
    r.add_argument("--captions", help='"auto" (Whisper) or an .srt file')
    r.add_argument("--accent", default="#2457d6")
    r.add_argument("--font")
    r.add_argument("--fast", action="store_true", help="quicker, slightly larger file (for previews)")
    r.add_argument("-o", "--out", default="vertical.mp4")

    b = sub.add_parser("build", help="render a plan.json of several segments into one video")
    b.add_argument("plan")
    b.add_argument("--fast", action="store_true")
    b.add_argument("-o", "--out", default="final.mp4")

    a = ap.parse_args()
    if a.cmd == "render":
        seg = {k: getattr(a, k) for k in ("layout", "screen", "face", "voice", "crop", "start", "end")}
        seg["screen_offset"] = a.screen_offset
        plan = {"segments": [seg], "title": a.title, "handle": a.handle, "captions": a.captions,
                "accent": a.accent, "font": a.font, "preset": "veryfast" if a.fast else "medium"}
        build(plan, a.out, os.getcwd())
    else:
        try:
            plan = json.load(open(a.plan, encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            die(f"can't read {a.plan}: {e}")
        if a.fast:
            plan["preset"] = "veryfast"
        build(plan, a.out, os.path.dirname(os.path.abspath(a.plan)))


if __name__ == "__main__":
    main()
