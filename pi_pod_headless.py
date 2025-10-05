"""
pi_pod_headless.py
Headless Pi Pod Zero-like music player for Raspberry Pi Zero 2W
Backend: MPD (Music Player Daemon)
Frontend: pygame framebuffer / optional small LCD or OLED
Controls: GPIO buttons (Up, Down, Select, Back, Play/Pause) + keyboard arrows
"""

import os
import time
import threading
import subprocess
import socket
import sys

# Try to import pygame
try:
    import pygame
except ImportError:
    print("[ERROR] Pygame not installed.")
    sys.exit(1)

# Try to import RPi.GPIO
try:
    import RPi.GPIO as GPIO
    GPIO_AVAILABLE = True
except ImportError:
    GPIO_AVAILABLE = False
    print("[INFO] GPIO not available, running in desktop mode")

# Try MPD
try:
    from mpd import MPDClient, CommandError
    MPD_AVAILABLE = True
except ImportError:
    MPD_AVAILABLE = False
    print("[INFO] MPD library not installed, will use mock data")

# ------------------- Configuration -------------------
MPD_HOST = 'localhost'
MPD_PORT = 6600

RESOLUTION = (320, 240)
FONT_SIZE = 18
LINE_HEIGHT = 22

# GPIO pins (BCM)
BTN_UP = 5
BTN_DOWN = 6
BTN_SELECT = 13
BTN_BACK = 19
BTN_PLAYPAUSE = 26
DEBOUNCE_MS = 200
SCROLL_DELAY = 0.2

# ------------------- MPD Controller -------------------
class MPDController:
    def __init__(self, host='localhost', port=6600):
        self.lock = threading.Lock()
        if MPD_AVAILABLE:
            self.client = MPDClient()
            self.host = host
            self.port = port
            self.connect()
        else:
            self.client = None
            print("[INFO] Using mock MPD controller")

    def connect(self):
        try:
            self.client.connect(self.host, self.port)
            self.client.timeout = 10
            self.client.idletimeout = None
        except Exception as e:
            print('MPD connect failed:', e)
            self.client = None

    def safe_call(self, fn, *a, **k):
        if not self.client:
            return None
        with self.lock:
            try:
                return fn(*a, **k)
            except (BrokenPipeError, ConnectionResetError, OSError) as e:
                print('MPD error, reconnecting:', e)
                try:
                    self.client.disconnect()
                except Exception:
                    pass
                time.sleep(1)
                try:
                    self.connect()
                except Exception:
                    pass
                return None
            except CommandError as ce:
                print('MPD command error:', ce)
                return None

    def status(self):
        if self.client:
            return self.safe_call(self.client.status) or {}
        return {'state': 'stop'}

    def current_song(self):
        if self.client:
            return self.safe_call(self.client.currentsong) or {}
        return {'title': 'Demo Song', 'artist': 'Demo Artist', 'file': 'demo.mp3'}

    def play(self):
        if self.client:
            self.safe_call(self.client.play)

    def pause(self):
        if self.client:
            self.safe_call(self.client.pause)

    def toggle(self):
        st = self.status()
        if st.get('state') == 'play':
            self.pause()
        else:
            self.play()

    def next(self):
        if self.client:
            self.safe_call(self.client.next)

    def previous(self):
        if self.client:
            self.safe_call(self.client.previous)

    def listallinfo(self, path=''):
        if self.client:
            return self.safe_call(self.client.listallinfo, path) or []
        # Mock library
        return [
            {'file': 'song1.mp3', 'title': 'Song One', 'artist': 'Artist A'},
            {'file': 'song2.mp3', 'title': 'Song Two', 'artist': 'Artist B'},
        ]

    def playlists(self):
        if self.client:
            return self.safe_call(self.client.listplaylists) or []
        return [{'playlist': 'Favorites'}, {'playlist': 'Rock'}]

    def add_and_play(self, uri):
        if self.client:
            self.safe_call(self.client.clear)
            self.safe_call(self.client.add, uri)
            self.safe_call(self.client.play)

    def load_playlist(self, name):
        if self.client:
            self.safe_call(self.client.clear)
            self.safe_call(self.client.load, name)
            self.safe_call(self.client.play)

# ------------------- Pi Pod Zero App -------------------
class PiIPodApp:
    def __init__(self):
        pygame.init()
        os.putenv('SDL_VIDEODRIVER', 'fbcon')
        os.putenv('SDL_FBDEV', '/dev/fb0')
        pygame.mouse.set_visible(False)
        self.screen = pygame.display.set_mode(RESOLUTION)
        pygame.display.set_caption('Pi Pod Zero')
        self.font = pygame.font.Font(None, FONT_SIZE)
        self.clock = pygame.time.Clock()
        self.mpd = MPDController(MPD_HOST, MPD_PORT)

        # UI state
        self.menu = ['Now Playing', 'Library', 'Playlists', 'Settings']
        self.menu_index = 0
        self.state = 'menu'
        self.library_list = []
        self.library_index = 0
        self.playlist_list = []
        self.playlist_index = 0
        self.settings_options = ['Show IP', 'Connect to WiFi', 'Update Library']
        self.settings_index = 0
        self.running = True
        self.last_button = 0

        # Input state
        self.charset = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()_+-=[]{}|;:,.<>?/`~ '
        self.current_char_index = self.charset.index('a')
        self.input_text = ''
        self.max_input_len = 64
        self.ssid = ''
        self.password = ''

        if GPIO_AVAILABLE:
            self.setup_gpio()

        self.refresh_library()
        self.refresh_playlists()

    # ------------------- GPIO -------------------
    def setup_gpio(self):
        GPIO.setmode(GPIO.BCM)
        pins = [BTN_UP, BTN_DOWN, BTN_SELECT, BTN_BACK, BTN_PLAYPAUSE]
        for p in pins:
            GPIO.setup(p, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.add_event_detect(p, GPIO.FALLING, callback=self.gpio_callback, bouncetime=DEBOUNCE_MS)

    def gpio_callback(self, channel):
        now = time.time() * 1000
        if now - self.last_button < DEBOUNCE_MS:
            return
        self.last_button = now
        if channel == BTN_UP:
            self.on_up()
        elif channel == BTN_DOWN:
            self.on_down()
        elif channel == BTN_SELECT:
            self.on_select()
        elif channel == BTN_BACK:
            self.on_back()
        elif channel == BTN_PLAYPAUSE:
            self.on_playpause()

    # ------------------- Input Helpers -------------------
    def on_input_up(self):
        self.current_char_index = (self.current_char_index - 1) % len(self.charset)

    def on_input_down(self):
        self.current_char_index = (self.current_char_index + 1) % len(self.charset)

    def on_input_select(self):
        if len(self.input_text) < self.max_input_len:
            self.input_text += self.charset[self.current_char_index]

    def on_input_back(self):
        if self.input_text:
            self.input_text = self.input_text[:-1]

    def on_input_confirm(self):
        if self.state == 'enter_ssid':
            text = self.input_text.strip()
            if not text:
                self.show_temp_message('SSID cannot be empty')
                return
            self.ssid = text
            self.input_text = ''
            self.current_char_index = self.charset.index('a')
            self.state = 'enter_password'
        elif self.state == 'enter_password':
            text = self.input_text
            if not text:
                self.show_temp_message('Password cannot be empty')
                return
            self.password = text
            self.set_wifi_with_creds(self.ssid, self.password)
            self.input_text = ''
            self.state = 'settings'

    # ------------------- Input -------------------
    def on_up(self):
        if self.state in ['enter_ssid', 'enter_password']:
            self.on_input_up()
        elif self.state == 'menu':
           self.menu_index = max(0, self.menu_index - 1)
        elif self.state == 'library':
            self.library_index = max(0, self.library_index - 1)
        elif self.state == 'playlists':
            self.playlist_index = max(0, self.playlist_index - 1)
        elif self.state == 'settings':
            self.settings_index = max(0, self.settings_index - 1)
            
    def on_down(self):
        if self.state in ['enter_ssid', 'enter_password']:
            self.on_input_down()
        elif self.state == 'menu':
            self.menu_index = min(len(self.menu) - 1, self.menu_index + 1)
        elif self.state == 'library':
            self.library_index = min(len(self.library_list) - 1, self.library_index + 1)
        elif self.state == 'playlists':
            self.playlist_index = min(len(self.playlist_list) - 1, self.playlist_index + 1)
        elif self.state == 'settings':
            self.settings_index = min(len(self.settings_options) - 1, self.settings_index + 1)

    def on_select(self):
        if self.state in ['enter_ssid', 'enter_password']:
            self.on_input_select()
        elif self.state == 'menu':
            choice = self.menu[self.menu_index]
            if choice == 'Now Playing':
                self.state = 'nowplaying'
            elif choice == 'Library':
                self.state = 'library'
                self.library_index = 0
            elif choice == 'Playlists':
                self.state = 'playlists'
                self.playlist_index = 0
            elif choice == 'Settings':
                self.state = 'settings'
                self.settings_index = 0
        elif self.state == 'library':
            if not self.library_list:
                return
            t = self.library_list[self.library_index]
            self.mpd.add_and_play(t['file'])
        elif self.state == 'playlists':
            if not self.playlist_list:
                return
            pl = self.playlist_list[self.playlist_index]
            self.mpd.load_playlist(pl['playlist'])
            self.state = 'nowplaying'
        elif self.state == 'settings':
            choice = self.settings_options[self.settings_index]
            
            if choice == 'Show IP':
                    ip = self.get_ip_address()
                    self.show_temp_message(f"IP: {ip}")
                    
            elif choice == 'Connect to WiFi':
                self.state = 'enter_ssid'
                self.input_text = ''
                self.current_char_index = self.charset.index('a')
   
            elif choice == 'Update Library':
                    os.system('mpc update')
                    self.show_temp_message("Library Updated")
   
    def get_ip_address(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "Not connected"

    def show_temp_message(self, msg, duration=2):
        # temporarily display a message on screen
        self.screen.fill((0, 0, 0))
        self.draw_text(msg, 10, RESOLUTION[1]//2 - 10)
        pygame.display.flip()
        time.sleep(duration)

    def set_wifi_with_creds(self, ssid, psk):
        self.show_temp_message("Setting up Wi-Fi...")
        wpa_file = '/etc/wpa_supplicant/wpa_supplicant.conf'

        # Backup existing file
        os.system(f'sudo cp {wpa_file} {wpa_file}.bak')

        # Write new config
        wpa_config = f"""ctrl_interface=DIR=/var/run/wpa_supplicant GROUP=netdev
update_config=1
country=IN

network={{
    ssid="{ssid}"
    psk="{psk}"
    key_mgmt=WPA-PSK
}}
"""
        try:
            with open('wpa_supplicant.tmp', 'w') as f:
                f.write(wpa_config)

            os.system(f'sudo mv wpa_supplicant.tmp {wpa_file}')
            print("Wi-Fi settings updated. Restarting networking...")
            os.system('sudo wpa_cli -i wlan0 reconfigure')
            time.sleep(10)  # Wait longer for connection to establish

            # Check connection success
            ip = self.get_ip_address()
            if ip != "Not connected" and not ip.startswith("127."):
                self.show_temp_message(f"Wi-Fi Connected! IP: {ip}")
            else:
                self.show_temp_message("Wi-Fi Connection Failed")
        except Exception as e:
            self.show_temp_message(f"Error setting Wi-Fi: {e}")
           
    def on_back(self):
        if self.state in ['enter_ssid', 'enter_password']:
            self.on_input_back()
            if not self.input_text:
                self.state = 'settings'
        elif self.state in ['library', 'playlists', 'nowplaying', 'settings']:
            self.state = 'menu'

    def on_playpause(self):
        if self.state in ['enter_ssid', 'enter_password']:
            self.on_input_confirm()
        else:
            self.mpd.toggle()

    # ------------------- Data -------------------
    def refresh_library(self):
        info = self.mpd.listallinfo()
        songs = []
        for item in info:
            if 'file' in item:
                title = item.get('title') or os.path.basename(item.get('file'))
                artist = item.get('artist') or ''
                uri = item.get('file')
                songs.append({'title': title, 'artist': artist, 'file': uri})
        self.library_list = songs

    def refresh_playlists(self):
        self.playlist_list = self.mpd.playlists()

    def update_library(self):
        print("[INFO] Updating MPD library...")
        try:
            subprocess.run(['mpc', 'update'], check=True)
            print("[INFO] Library update triggered.")
        except Exception as e:
            print("[ERROR] Failed to update library:", e)
        self.refresh_library()

    # ------------------- Rendering -------------------
    def draw_text(self, text, x, y):
        surf = self.font.render(text, True, (255, 255, 255))
        self.screen.blit(surf, (x, y))

    def render(self):
        self.screen.fill((0, 0, 0))
        if self.state == 'menu':
            self.draw_text('Pi Pod Zero', 10, 10)
            for i, item in enumerate(self.menu):
                prefix = '>' if i == self.menu_index else ' '
                self.draw_text(f"{prefix} {item}", 10, 40 + i * LINE_HEIGHT)
        elif self.state == 'library':
            self.draw_text('Library', 10, 10)
            start = max(0, self.library_index - 4)
            end = min(len(self.library_list), start + 8)
            for i, idx in enumerate(range(start, end)):
                s = self.library_list[idx]
                sel = idx == self.library_index
                prefix = '>' if sel else ' '
                display = s['title'][:28] if len(s['title']) <= 28 else s['title'][:25]+'...'
                self.draw_text(f"{prefix} {display}", 10, 40 + i * LINE_HEIGHT)
        elif self.state == 'playlists':
            self.draw_text('Playlists', 10, 10)
            for i, pl in enumerate(self.playlist_list[:8]):
                sel = i == self.playlist_index
                prefix = '>' if sel else ' '
                self.draw_text(f"{prefix} {pl.get('playlist')}", 10, 40 + i * LINE_HEIGHT)
        elif self.state == 'nowplaying':
            song = self.mpd.current_song()
            status = self.mpd.status()
            title = song.get('title') or song.get('file') or 'No track'
            artist = song.get('artist', '')
            state = status.get('state', 'stop')
            self.draw_text('Now Playing', 10, 10)
            self.draw_text(title, 10, 50)
            self.draw_text(artist, 10, 80)
            self.draw_text(f"State: {state}", 10, 110)
        elif self.state in ['enter_ssid', 'enter_password']:
            title = 'Enter SSID:' if self.state == 'enter_ssid' else 'Enter Password:'
            display_text = self.input_text if self.state == 'enter_ssid' else '*' * len(self.input_text)
            self.draw_text(f'{title} {display_text}_', 10, 10)
            self.draw_text(f'Next: {self.charset[self.current_char_index]}', 10, 40)
            self.draw_text('Up/Dn:char Sel:add Bk:del P/P:done', 10, 70)
        elif self.state == 'settings':
            self.draw_text('Settings', 10, 10)
            for i, item in enumerate(self.settings_options):
                prefix = '>' if i == self.settings_index else ' '
                self.draw_text(f"{prefix} {item}", 10, 40 + i * LINE_HEIGHT)
                        
        pygame.display.flip()

    # ------------------- Main Loop -------------------
    def run(self):
        try:
            while self.running:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.running = False
                    elif event.type == pygame.KEYDOWN:
                        if self.state in ['enter_ssid', 'enter_password']:
                            if event.key == pygame.K_UP:
                                self.on_input_up()
                            elif event.key == pygame.K_DOWN:
                                self.on_input_down()
                            elif event.key == pygame.K_RETURN:
                                self.on_input_select()
                            elif event.key == pygame.K_BACKSPACE:
                                self.on_input_back()
                                if not self.input_text:
                                    self.state = 'settings'
                            elif event.key == pygame.K_SPACE:
                                self.on_input_confirm()
                            else:
                                char = event.unicode
                                if char and len(char) == 1 and char.isprintable() and char != '\n' and len(self.input_text) < self.max_input_len:
                                    self.input_text += char
                        else:
                            if event.key == pygame.K_UP:
                                self.on_up()
                            elif event.key == pygame.K_DOWN:
                                self.on_down()
                            elif event.key == pygame.K_RETURN:
                                self.on_select()
                            elif event.key == pygame.K_BACKSPACE:
                                self.on_back()
                            elif event.key == pygame.K_SPACE:
                                self.on_playpause()
                self.render()
                time.sleep(SCROLL_DELAY)
        except KeyboardInterrupt:
            pass
        finally:
            if GPIO_AVAILABLE:
                GPIO.cleanup()
            pygame.quit()

# ------------------- MAIN -------------------
if __name__ == "__main__":
    app = PiIPodApp()
    app.run()