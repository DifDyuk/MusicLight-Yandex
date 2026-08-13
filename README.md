# 🎵 MusicLight

Real-time music reactive lighting for Yandex Smart Home and Matter smart bulbs.

MusicLight analyzes the system audio on Windows and controls a Yandex/Matter smart bulb based on the rhythm, bass, volume and frequency spectrum of the music.

The project was designed for the Yandex YNDX-00553 Matter smart bulb.

---

## ✨ Features

- 🎵 Real-time system audio capture
- 📊 FFT frequency spectrum analysis
- 🥁 Bass detection
- 🎶 Mid-frequency detection
- ✨ Treble detection
- 🔊 Volume analysis
- 🥁 Beat detection
- ⏱ Approximate BPM tracking
- 🎨 Dynamic HSV color generation
- 🌈 Smooth color transitions
- 💡 Dynamic brightness
- ⚡ Bass-hit flashes
- 🚀 Asynchronous Yandex API requests
- 📦 Non-blocking lamp command queue
- 🔐 OAuth token stored in `.env`
- 💡 Yandex Matter smart bulb control

---

## 🧠 How it works

```text
             🎵 SYSTEM AUDIO
                    │
                    ▼
            Windows Loopback
                    │
                    ▼
             NumPy / FFT
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
      Bass         Mid        Treble
        │           │           │
        └───────────┼───────────┘
                    ▼
             Beat Detection
                    │
                    ▼
              Tempo Tracker
                    │
                    ▼
              HSV Generator
                    │
                    ▼
             Brightness Logic
                    │
                    ▼
            Yandex Smart Home API
                    │
                    ▼
             Matter Wi-Fi
                    │
                    ▼
             💡 YNDX-00553
             🎨 Color mapping

MusicLight converts the frequency balance into a hue:

Frequency range	Color
40–160 Hz	🔴 Red / warm
160–2000 Hz	🟢 Green
2000–8000 Hz	🔵 Blue / cool

The final hue is calculated from the relative contribution of each frequency band.

💡 Brightness

Brightness depends mainly on:

overall volume
bass level
sudden bass hits

Strong bass hits can temporarily increase the brightness to 100%.

This creates a visual pulse that follows the rhythm.

🥁 Beat Detection

MusicLight uses an adaptive detector with:

fast attack
slow release
adaptive average level

This allows the system to adapt to different music volumes.

The algorithm detects sudden changes in bass level instead of simply reacting to absolute volume.

⏱ BPM Tracking

The TempoTracker estimates the tempo using the time interval between detected bass hits.

It stores recent intervals and calculates a smoothed median interval.

The estimated BPM is then used to control the speed of color transitions.

🌈 HSV Lighting

The Yandex API expects HSV values:

H = Hue
S = Saturation
V = Brightness

Example:

{
    "h": 0,
    "s": 100,
    "v": 100
}

produces a bright red color.

🚀 Installation
1. Clone the repository
git clone https://github.com/YOUR_USERNAME/MusicLight.git
cd MusicLight
2. Install dependencies
python -m pip install -r requirements.txt
3. Create .env

Copy:

.env.example

to:

.env

Then add your Yandex OAuth token:

YANDEX_TOKEN=your_token_here
🔐 Yandex OAuth

MusicLight uses the Yandex Smart Home API.

The OAuth application requires:

iot:view
iot:control

iot:view is used to access smart-home information.

iot:control is required to control the lamp.

Never commit your OAuth token to GitHub.

⚙️ Configuration

Open:

music_light.py

and configure:

DEVICE_ID = "YOUR_DEVICE_ID"

Audio settings:

SAMPLE_RATE = 44100
BLOCK_SIZE = 1024

Update interval:

UPDATE_INTERVAL = 0.08
▶️ Run
python music_light.py

Then play music using:

YouTube
Spotify
VLC
games
any other Windows audio source

The program captures the system output through loopback.

Press:

CTRL+C

to stop.

📊 Terminal output

Example:

🔊 0.62
🥁 B:0.81/0.34
🎶 M:0.42
💡 78.3%
🎨 H:217
⏱ 128.0 BPM
Meaning
🔊 Volume
🥁 Bass / Beat hit
🎶 Mid frequencies
💡 Brightness
🎨 Hue
⏱ Estimated BPM
🧩 Project architecture
Audio capture

Uses:

soundcard

to capture Windows system audio through loopback.

Signal processing

Uses:

numpy

for:

RMS volume calculation
FFT
frequency bands
normalization
Network communication

Uses:

requests

to communicate with the Yandex Smart Home API.

Configuration

Uses:

python-dotenv

to load OAuth credentials from .env.

⚠️ Limitations
Requires Windows system audio loopback support.
Requires a Yandex Smart Home account.
Requires an OAuth application with appropriate permissions.
Requires a compatible Yandex/Matter smart bulb.
Network latency can affect lighting response.
The project currently controls one lamp.
🔒 Security

Never upload:

.env

to GitHub.

Never publish:

YANDEX_TOKEN

or any other private credentials.

Use:

.env.example

for documentation.