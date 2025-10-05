#!/bin/bash

# ----------------------------
# Pi iPod Setup Script
# ----------------------------

echo "Updating system packages..."
sudo apt update -y
sudo apt upgrade -y

echo "Installing required packages..."
sudo apt install -y mpd mpc python3-pip python3-pygame python3-rpi.gpio git

echo "Installing Python MPD client..."
pip3 install --user python-mpd2

# ----------------------------
# Create music directory
# ----------------------------
MUSIC_DIR="$HOME/Music"
if [ ! -d "$MUSIC_DIR" ]; then
    echo "Creating music folder at $MUSIC_DIR"
    mkdir -p "$MUSIC_DIR"
fi

# ----------------------------
# Create project folder
# ----------------------------
PROJECT_DIR="$HOME/pi_ipod"
if [ ! -d "$PROJECT_DIR" ]; then
    echo "Creating project folder at $PROJECT_DIR"
    mkdir -p "$PROJECT_DIR"
fi

cd "$PROJECT_DIR" || exit

# ----------------------------
# Optional: clone git repo (replace URL with your repo)
# ----------------------------
# echo "Cloning Pi iPod project..."
# git clone https://github.com/yourusername/pi_ipod.git .
# cd pi_ipod || exit

# ----------------------------
# MPD configuration
# ----------------------------
MPD_CONF="/etc/mpd.conf"
echo "Configuring MPD..."
sudo sed -i "s|music_directory.*|music_directory \"${MUSIC_DIR}\"|" $MPD_CONF
sudo sed -i "s|user.*|user \"${USER}\"|" $MPD_CONF
sudo systemctl restart mpd

echo "Setup complete!"
echo "Copy your music files to $MUSIC_DIR and run your player with:"
echo "python3 $PROJECT_DIR/pi_pod_headless.py"

