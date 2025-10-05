# Pi Pod Zero (Headless)

Minimal iPod-like music player for Raspberry Pi OS Lite using MPD.

## Features

- Runs **without X11 / desktop environment** (headless)
- Uses **MPD** for audio playback
- **GPIO buttons** for Up/Down/Select/Back/PlayPause
- Pygame framebuffer UI
- Auto-start on boot with systemd

## Requirements

- Raspberry Pi Zero 2W / any Pi
- Raspberry Pi OS Lite
- Python 3.11
- MPD installed and configured

```bash
git clone https://github.com/deb151292/pi-pod-zero.git
cd pi-pod-zero
chmod +x setup_pi_ipod.sh
./setup_pi_ipod.sh
```


