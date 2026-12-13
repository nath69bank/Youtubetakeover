# 11. Hybrid recording: you, your AI twin and your Mac screen

One video mixes three kinds of footage. Each one does the job it's best at.

| Label | What it is | Use it for | Why |
|---|---|---|---|
| **ME** | You, filmed for real | The hook (first 5–15 s), stories, opinions, the call to action | Trust. Business owners buy from a person, so the parts that sell must be really you. |
| **AI** | Your HeyGen twin speaking with your ElevenLabs voice | Explanations, lists, recaps, a line you fluffed | Saves filming time. You paste the words and it's done. |
| **SCREEN** | A recording of your Mac | Demos: building the chatbot, the website, the automation | Proof. Showing the real thing is what makes people believe it's doable (and that you're the one to do it). |

**A typical Short (45–60 s):** ME hook → SCREEN demo with your face in a bubble → AI recap → ME call to action.
**A typical long video:** ME intro (60 s) → SCREEN and AI blocks for each step → ME story in the middle → ME call to action at the end.

**Rule:** ME always does the first and last lines. If a viewer only ever sees the AI twin, they'll never trust you with their business.

## 1. Set up the Mac once

1. Install the free tools. Open Terminal and run:
   ```
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"   # skip if you already have Homebrew
   brew install ffmpeg openai-whisper
   ```
   `openai-whisper` writes the captions automatically. The first time it runs, it downloads a speech model of about 500 MB.
2. Clone this repo: `git clone https://github.com/nath69bank/Youtubetakeover.git` and `cd Youtubetakeover`.
3. Make each new video a folder, such as `~/Videos/yt/012-ai-receptionist/`, holding `me-hook.mov`, `screen-1.mov`, `ai-1.mp4`, `plan.json` and so on.

## 2. Record the screen so it's readable on a phone

A full Mac screen squashed into a phone is unreadable. Fix it before you record:

- **Make things bigger.** Set zoom to 150% or more in Chrome (Cmd +). In System Settings → Displays, choose a "Larger Text" resolution while you record.
- **Record only part of the screen.** Press **Cmd + Shift + 5** → **Record Selected Portion** and drag a box around the window you're demonstrating. A roughly square box looks best in 9:16.
- **Hide clutter.** Turn on Do Not Disturb, close other tabs, use a clean browser profile, hide the Dock, and hide anything with client data on it.
- **Recording your voice at the same time?** In Cmd + Shift + 5 → **Options**, choose your microphone. If you'll add an AI voiceover later, choose "None".
- **Click slowly.** Pause about a second after each click so viewers can follow.

You can still zoom in afterwards with `crop` (see step 4).

## 3. Record ME and SCREEN at the same time (optional)

To show your face in a bubble while you demo:

1. Put your iPhone on a stand above the Mac and record with the Camera app. Alternatively, open **Photo Booth** or **QuickTime → New Movie Recording**; the iPhone appears there as a Continuity Camera.
2. Start the camera, start the screen recording, then **clap once** where both can catch it.
3. Afterwards, check the time of the clap in each clip. If the clap happens 2.4 s into the screen recording and 0.0 s into the face clip, set `"screen_offset": 2.4` and the two line up.

Easier: record the demo silently, then make the face part as an **AI** clip from the script. No syncing is needed because the twin's audio drives the timing.

## 4. Build the video

Write `plan.json` in the video's folder. The AI Studio's **Shot list** tool writes this for you from a script.

```json
{
  "title": "AI receptionist in 10 minutes",
  "handle": "wirral.ai",
  "captions": "auto",
  "segments": [
    { "layout": "face",   "face": "me-hook.mov", "end": 6 },
    { "layout": "bubble", "screen": "screen-1.mov", "face": "ai-1.mp4", "crop": "right", "title": "Step 1: the number" },
    { "layout": "screen", "screen": "screen-2.mov", "voice": "vo-2.mp3", "crop": "0.1,0.1,0.5,0.6" },
    { "layout": "stack",  "screen": "screen-3.mov", "face": "me-demo.mov", "screen_offset": 2.4 },
    { "layout": "face",   "face": "me-cta.mov", "title": "" }
  ]
}
```

Then run:

```
python3 tools/vertical.py build ~/Videos/yt/012-ai-receptionist/plan.json -o ~/Videos/yt/012-ai-receptionist/final.mp4
```

Add `--fast` for a quick preview. For a single clip, you don't need a plan:

```
python3 tools/vertical.py render --screen screen.mov --face me.mov --layout bubble --title "3 AI tools for trades" --captions auto -o short.mp4
```

### Layouts

| Layout | What it looks like | Needs |
|---|---|---|
| `face` | You or the twin filling the frame | `face` |
| `screen` | The screen on a blurred copy of itself, with a title above | `screen` (plus `voice` if you want speech) |
| `bubble` | The screen with your face in a round bubble, bottom-right | `screen` + `face` |
| `stack` | The screen on the top half, your face on the bottom half | `screen` + `face` |

### Segment options

| Option | What it does |
|---|---|
| `face`, `screen`, `voice` | File paths, relative to plan.json. `voice` is an audio file, such as an ElevenLabs .mp3. |
| `crop` | Zooms into part of the screen: `left`, `right`, `top-left`, `top-right`, `bottom-left`, `bottom-right` or `centre`. Or give `"x,y,w,h"` as fractions (`0.1,0.1,0.5,0.6`) or pixels. Retina recordings are double size, so a 1440-wide screen records 2880 wide. |
| `start`, `end` | Trim, in seconds. |
| `screen_offset` | Seconds to skip at the start of the screen recording so it lines up with the face clip. |
| `title`, `handle` | Override the plan's title or handle for this segment. `""` hides it. |
| `captions` | `"auto"` (Whisper), an `.srt` file timed to that segment's main clip, or leave it out. |

These options can also be set for the whole plan: `title`, `handle`, `captions`, `accent` (a hex colour, default the app's blue) and `font` (path to a .ttf).

**Which audio plays:** `voice` if given, otherwise the face clip's sound, otherwise the screen recording's sound. Each segment lasts as long as that audio. If the screen recording is shorter, its last frame holds.

Output is 1080×1920 at 30 fps, H.264/AAC, ready for YouTube Shorts, Reels and TikTok. Videos over 3 minutes aren't counted as Shorts, and the tool warns you about that.

## 5. Make the AI segments

1. Put the AI lines from the shot list into HeyGen (your twin), using your ElevenLabs voice. Export at 1080p. Portrait or landscape both work, because the tool crops to fit.
2. For a voice-only screen segment, paste the line into ElevenLabs and download the .mp3 for `voice`.
3. Tick YouTube's **"altered or synthetic content"** box when you upload anything with the twin in it.

## 6. Long (16:9) videos

This tool makes the vertical cuts. For the main 16:9 video, use the same footage in CapCut or Descript, then turn its best 30–60 s into Shorts with the plan above.
