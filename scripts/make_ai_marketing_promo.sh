#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="$ROOT_DIR/dist/ai-marketing-promo"
WORK_DIR="$OUT_DIR/work"
FINAL_MP4="$OUT_DIR/ai-marketing-agency-promo-vertical.mp4"

FFMPEG="${FFMPEG:-ffmpeg}"
FFPROBE="${FFPROBE:-ffprobe}"
SAY="${SAY:-say}"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
FONT="/System/Library/Fonts/Helvetica.ttc"

mkdir -p "$WORK_DIR"
SCENES_DIR="$WORK_DIR/scenes"
mkdir -p "$SCENES_DIR"

VOICE_TEXT="Your next campaign should not take weeks. With AI-powered marketing, your brand can move faster from idea, to launch, to results. We create smarter ads, sharper content, automated funnels, and insights that help every dollar work harder. Less guesswork. More growth. Ready to market at AI speed? Book your strategy call today."

VOICE_AIFF="$WORK_DIR/voice.aiff"
VOICE_WAV="$WORK_DIR/voice.wav"
MUSIC_WAV="$WORK_DIR/music.wav"
SILENT_VIDEO="$WORK_DIR/silent.mp4"
SEGMENTS_FILE="$WORK_DIR/segments.txt"

"$SAY" -v Samantha -r 174 -o "$VOICE_AIFF" "$VOICE_TEXT"
"$FFMPEG" -y -hide_banner -loglevel error -i "$VOICE_AIFF" -ar 48000 -ac 2 "$VOICE_WAV"

python3 - "$MUSIC_WAV" <<'PY'
import math
import struct
import sys
import wave

path = sys.argv[1]
sample_rate = 48000
duration = 30.0
tempo = 122
beat = 60.0 / tempo
chords = [
    (261.63, 329.63, 392.00, 523.25),
    (196.00, 246.94, 329.63, 392.00),
    (220.00, 261.63, 329.63, 440.00),
    (174.61, 220.00, 261.63, 349.23),
]

def env(x, length):
    attack = min(0.025, length * 0.25)
    release = min(0.08, length * 0.35)
    if x < attack:
        return x / attack
    if x > length - release:
        return max(0.0, (length - x) / release)
    return 1.0

def tone(freq, t):
    return math.sin(2 * math.pi * freq * t)

with wave.open(path, "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(sample_rate)
    frames = []
    total = int(duration * sample_rate)
    for n in range(total):
        t = n / sample_rate
        bar = int(t / (beat * 4))
        chord = chords[bar % len(chords)]
        beat_pos = (t % beat) / beat
        eighth = int(t / (beat / 2))
        note_len = beat * 0.46
        note_pos = t % (beat / 2)
        lead_freq = chord[eighth % len(chord)]
        lead = 0.18 * tone(lead_freq, t) * env(note_pos, note_len)

        bass_len = beat * 0.72
        bass_pos = t % beat
        bass = 0.12 * tone(chord[0] / 2, t) * env(bass_pos, bass_len)

        kick = 0.0
        kick_pos = t % beat
        if kick_pos < 0.11:
            kick = 0.26 * math.sin(2 * math.pi * (90 - 420 * kick_pos) * t) * (1 - kick_pos / 0.11)

        clap = 0.0
        half_pos = t % (beat * 2)
        if beat * 0.98 < half_pos < beat * 1.10:
            x = half_pos - beat * 0.98
            clap = 0.08 * (math.sin(2 * math.pi * 2400 * t) + math.sin(2 * math.pi * 3100 * t)) * (1 - x / (beat * 0.12))

        hat = 0.0
        if beat_pos < 0.045:
            hat = 0.045 * math.sin(2 * math.pi * 7600 * t) * (1 - beat_pos / 0.045)

        pad = 0.035 * sum(tone(f / 2, t) for f in chord) / len(chord)
        sample = max(-0.9, min(0.9, lead + bass + kick + clap + hat + pad))
        value = int(sample * 32767)
        frames.append(struct.pack("<hh", value, value))
    w.writeframes(b"".join(frames))
PY

cat > "$SCENES_DIR/scene_01.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#07111f"/><stop offset="1" stop-color="#113a66"/></linearGradient></defs>
  <rect width="1080" height="1920" fill="url(#g)"/>
  <rect x="70" y="185" width="940" height="520" rx="34" fill="#ffffff" opacity=".10"/>
  <rect x="125" y="265" width="360" height="300" rx="28" fill="#0f2a44"/>
  <circle cx="250" cy="350" r="55" fill="#38bdf8" opacity=".86"/><rect x="190" y="420" width="120" height="145" rx="58" fill="#dbeafe" opacity=".55"/>
  <rect x="535" y="295" width="350" height="40" rx="20" fill="#38bdf8"/><rect x="535" y="375" width="285" height="28" rx="14" fill="#fff" opacity=".48"/><rect x="535" y="430" width="380" height="28" rx="14" fill="#fff" opacity=".25"/>
  <text x="80" y="915" font-family="Helvetica,Arial,sans-serif" font-size="82" font-weight="700" fill="#fff">AI Marketing</text>
  <text x="80" y="1010" font-family="Helvetica,Arial,sans-serif" font-size="82" font-weight="700" fill="#fff">Agency</text>
  <text x="80" y="1215" font-family="Helvetica,Arial,sans-serif" font-size="108" font-weight="700" fill="#38bdf8">Launch faster</text>
  <text x="80" y="1365" font-family="Helvetica,Arial,sans-serif" font-size="42" fill="#fff">Your next campaign should not take weeks.</text>
  <text x="80" y="1430" font-family="Helvetica,Arial,sans-serif" font-size="42" fill="#cbd5e1">Move from idea to launch to results.</text>
</svg>
SVG

cat > "$SCENES_DIR/scene_02.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <rect width="1080" height="1920" fill="#08111f"/>
  <rect x="90" y="230" width="900" height="610" rx="36" fill="#102c4d"/>
  <circle cx="245" cy="420" r="70" fill="#bfdbfe"/><circle cx="535" cy="405" r="70" fill="#93c5fd"/><circle cx="825" cy="430" r="70" fill="#7dd3fc"/>
  <rect x="175" y="510" width="140" height="210" rx="70" fill="#e0f2fe" opacity=".65"/><rect x="465" y="495" width="140" height="225" rx="70" fill="#dbeafe" opacity=".65"/><rect x="755" y="520" width="140" height="200" rx="70" fill="#ccfbf1" opacity=".65"/>
  <rect x="118" y="925" width="844" height="360" rx="26" fill="#fff" opacity=".11"/>
  <rect x="155" y="985" width="180" height="205" rx="22" fill="#38bdf8" opacity=".85"/><rect x="365" y="1035" width="180" height="155" rx="22" fill="#2563eb" opacity=".88"/><rect x="575" y="960" width="180" height="230" rx="22" fill="#22d3ee" opacity=".85"/><rect x="785" y="1080" width="130" height="110" rx="22" fill="#facc15" opacity=".90"/>
  <text x="80" y="1510" font-family="Helvetica,Arial,sans-serif" font-size="58" font-weight="700" fill="#fff">From strategy to creative,</text>
  <text x="80" y="1582" font-family="Helvetica,Arial,sans-serif" font-size="58" font-weight="700" fill="#38bdf8">AI speeds up the work.</text>
</svg>
SVG

cat > "$SCENES_DIR/scene_03.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <rect width="1080" height="1920" fill="#061627"/>
  <rect x="78" y="210" width="924" height="740" rx="34" fill="#fff" opacity=".08"/>
  <rect x="125" y="285" width="250" height="285" rx="28" fill="#38bdf8" opacity=".35"/><rect x="415" y="285" width="250" height="285" rx="28" fill="#2563eb" opacity=".35"/><rect x="705" y="285" width="250" height="285" rx="28" fill="#14b8a6" opacity=".35"/>
  <rect x="150" y="620" width="785" height="48" rx="24" fill="#fff" opacity=".34"/><rect x="150" y="705" width="625" height="34" rx="17" fill="#fff" opacity=".22"/>
  <text x="95" y="1115" font-family="Helvetica,Arial,sans-serif" font-size="76" font-weight="700" fill="#fff">Smarter ads</text>
  <text x="95" y="1220" font-family="Helvetica,Arial,sans-serif" font-size="76" font-weight="700" fill="#38bdf8">Sharper content</text>
  <text x="95" y="1325" font-family="Helvetica,Arial,sans-serif" font-size="76" font-weight="700" fill="#fff">Automated funnels</text>
  <text x="95" y="1485" font-family="Helvetica,Arial,sans-serif" font-size="42" fill="#cbd5e1">Campaign assets built to move faster.</text>
</svg>
SVG

cat > "$SCENES_DIR/scene_04.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <rect width="1080" height="1920" fill="#08111f"/>
  <text x="80" y="250" font-family="Helvetica,Arial,sans-serif" font-size="78" font-weight="700" fill="#38bdf8">Campaign clarity</text>
  <rect x="92" y="430" width="896" height="650" rx="34" fill="#0f2440"/>
  <rect x="155" y="940" width="95" height="90" rx="18" fill="#38bdf8"/><rect x="292" y="860" width="95" height="170" rx="18" fill="#2563eb"/><rect x="429" y="790" width="95" height="240" rx="18" fill="#60a5fa"/><rect x="566" y="710" width="95" height="320" rx="18" fill="#22d3ee"/><rect x="703" y="625" width="95" height="405" rx="18" fill="#14b8a6"/><rect x="840" y="550" width="95" height="480" rx="18" fill="#facc15"/>
  <path d="M160 760 C310 690 370 710 500 630 C650 540 760 540 930 455" stroke="#fff" stroke-width="18" fill="none" opacity=".72"/>
  <circle cx="930" cy="455" r="22" fill="#38bdf8"/>
  <text x="80" y="1285" font-family="Helvetica,Arial,sans-serif" font-size="54" font-weight="700" fill="#fff">Insights help every dollar</text>
  <text x="80" y="1360" font-family="Helvetica,Arial,sans-serif" font-size="54" font-weight="700" fill="#fff">work harder.</text>
</svg>
SVG

cat > "$SCENES_DIR/scene_05.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#061627"/><stop offset="1" stop-color="#030712"/></linearGradient></defs>
  <rect width="1080" height="1920" fill="url(#g)"/>
  <rect x="205" y="430" width="670" height="670" rx="56" fill="#0f3a5c" opacity=".86"/>
  <rect x="270" y="560" width="540" height="90" rx="45" fill="#38bdf8" opacity=".85"/><rect x="270" y="735" width="430" height="56" rx="28" fill="#fff" opacity=".28"/><rect x="270" y="855" width="510" height="56" rx="28" fill="#fff" opacity=".18"/>
  <text x="110" y="1310" font-family="Helvetica,Arial,sans-serif" font-size="92" font-weight="700" fill="#fff">Less guesswork.</text>
  <text x="110" y="1435" font-family="Helvetica,Arial,sans-serif" font-size="108" font-weight="700" fill="#38bdf8">More growth.</text>
</svg>
SVG

cat > "$SCENES_DIR/scene_06.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
  <rect width="1080" height="1920" fill="#030712"/>
  <circle cx="540" cy="620" r="300" fill="#0f3a5c" opacity=".70"/>
  <circle cx="540" cy="620" r="190" fill="#38bdf8" opacity=".20"/>
  <text x="90" y="1040" font-family="Helvetica,Arial,sans-serif" font-size="64" font-weight="700" fill="#fff">Ready to market</text>
  <text x="90" y="1122" font-family="Helvetica,Arial,sans-serif" font-size="86" font-weight="700" fill="#38bdf8">at AI speed?</text>
  <rect x="96" y="1320" width="888" height="136" rx="68" fill="#38bdf8"/>
  <text x="540" y="1408" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-size="62" font-weight="700" fill="#03111f">Book your strategy call</text>
  <text x="540" y="1580" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-size="36" fill="#cbd5e1">AI-powered campaigns. Clean creative. Better results.</text>
</svg>
SVG

: > "$SEGMENTS_FILE"
for idx in 01 02 03 04 05 06; do
  scene="$SCENES_DIR/scene_${idx}.svg"
  png="$SCENES_DIR/scene_${idx}-$$.png"
  segment="$WORK_DIR/segment_${idx}.mp4"
  chrome_profile="$WORK_DIR/chrome-profile-${idx}-$$"
  mkdir -p "$chrome_profile"
  python3 - "$CHROME" "$scene" "$png" "$chrome_profile" <<'PY'
import os
import signal
import subprocess
import sys
import time

chrome, scene, png, profile = sys.argv[1:]
cmd = [
    chrome,
    "--headless=new",
    "--disable-gpu",
    "--hide-scrollbars",
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-background-networking",
    "--disable-extensions",
    "--disable-sync",
    "--disable-crash-reporter",
    "--disable-features=Translate,OptimizationHints,MediaRouter",
    f"--user-data-dir={profile}",
    "--window-size=1080,1920",
    f"--screenshot={png}",
    f"file://{scene}",
]
proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
deadline = time.monotonic() + 12
while time.monotonic() < deadline:
    if proc.poll() is not None:
        break
    if os.path.exists(png) and os.path.getsize(png) > 1000:
        break
    time.sleep(0.2)
if proc.poll() is None:
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=3)
if not (os.path.exists(png) and os.path.getsize(png) > 1000):
    raise SystemExit(f"Chrome did not render {scene}")
PY
  "$FFMPEG" -y -hide_banner -loglevel error \
    -loop 1 -t 5 -i "$png" \
    -vf "scale=1080:1920,fps=30,fade=t=in:st=0:d=0.18,fade=t=out:st=4.82:d=0.18,format=yuv420p" \
    -c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p "$segment"
  printf "file '%s'\n" "$segment" >> "$SEGMENTS_FILE"
done

"$FFMPEG" -y -hide_banner -loglevel error \
  -f concat -safe 0 -i "$SEGMENTS_FILE" \
  -c copy "$SILENT_VIDEO"

"$FFMPEG" -y -hide_banner -loglevel error \
  -i "$SILENT_VIDEO" -i "$VOICE_WAV" -i "$MUSIC_WAV" \
  -filter_complex "[1:a]volume=1.25,adelay=350|350,apad=pad_dur=8[voice];[2:a]volume=0.22,afade=t=in:st=0:d=0.7,afade=t=out:st=29:d=1[music];[voice][music]amix=inputs=2:duration=longest:normalize=0,atrim=0:30,alimiter=limit=0.95[a]" \
  -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart -t 30 "$FINAL_MP4"

"$FFPROBE" -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$FINAL_MP4"
echo "$FINAL_MP4"
