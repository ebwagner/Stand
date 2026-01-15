"""Stand Reminder App - Reminds you to stand up during work hours."""
import threading
import time as time_module
from datetime import datetime, timedelta
from typing import Optional
import tkinter as tk
from tkinter import ttk, messagebox
import pystray
from PIL import Image, ImageDraw
import winsound
import sys
import os
import atexit
from pathlib import Path

from config import load_config, save_config, is_within_work_hours, get_config_path, AVAILABLE_SOUNDS


# Single instance lock file
LOCK_FILE = Path.home() / ".stand_reminder" / "app.lock"
_lock_file_handle = None


def acquire_single_instance_lock():
    """Try to acquire single instance lock. Returns True if successful."""
    global _lock_file_handle
    try:
        LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
        _lock_file_handle = open(LOCK_FILE, 'w')
        # Try to get exclusive lock (Windows)
        import msvcrt
        msvcrt.locking(_lock_file_handle.fileno(), msvcrt.LK_NBLCK, 1)
        _lock_file_handle.write(str(os.getpid()))
        _lock_file_handle.flush()
        return True
    except (IOError, OSError):
        # Lock already held by another instance
        if _lock_file_handle:
            _lock_file_handle.close()
            _lock_file_handle = None
        return False


def release_single_instance_lock():
    """Release the single instance lock."""
    global _lock_file_handle
    if _lock_file_handle:
        try:
            import msvcrt
            msvcrt.locking(_lock_file_handle.fileno(), msvcrt.LK_UNLCK, 1)
            _lock_file_handle.close()
        except Exception:
            pass
        _lock_file_handle = None


def get_sounds_dir():
    """Get the path to the sounds directory."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "sounds")


def play_pleasant_chime(level: int = 1, config: dict = None):
    """Play a pleasant chime sound based on config settings."""
    try:
        # Check for custom sound file first
        if config:
            custom_sound = config.get("custom_sound_file", "")
            if custom_sound and os.path.exists(custom_sound):
                winsound.PlaySound(custom_sound, winsound.SND_FILENAME)
                return

            # Use selected built-in sound (validated against whitelist)
            sound_choice = config.get("sound_choice", "soft_chime")
            if sound_choice not in AVAILABLE_SOUNDS:
                sound_choice = "soft_chime"  # Fallback to default if invalid
            sound_file = os.path.join(get_sounds_dir(), f"{sound_choice}.wav")

            if os.path.exists(sound_file):
                winsound.PlaySound(sound_file, winsound.SND_FILENAME)
                return

        # Fallback to default soft_chime
        default_sound = os.path.join(get_sounds_dir(), "soft_chime.wav")
        if os.path.exists(default_sound):
            winsound.PlaySound(default_sound, winsound.SND_FILENAME)
        else:
            # Last resort: simple beep
            winsound.Beep(392, 200)
    except Exception as e:
        print(f"[WARNING] Could not play sound: {e}")


def get_startup_shortcut_path():
    """Get the path to the Windows Startup folder shortcut."""
    startup_folder = os.path.join(
        os.environ.get('APPDATA', ''),
        'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup'
    )
    return os.path.join(startup_folder, 'StandReminder.bat')


def enable_startup():
    """Enable running on Windows startup."""
    try:
        shortcut_path = get_startup_shortcut_path()
        script_path = os.path.abspath(__file__)
        python_path = sys.executable

        # Create a batch file that runs the script hidden
        bat_content = f'''@echo off
start /min "" "{python_path}" "{script_path}"
'''
        with open(shortcut_path, 'w') as f:
            f.write(bat_content)
        print(f"[INFO] Startup enabled: {shortcut_path}")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to enable startup: {e}")
        return False


def disable_startup():
    """Disable running on Windows startup."""
    try:
        shortcut_path = get_startup_shortcut_path()
        if os.path.exists(shortcut_path):
            os.remove(shortcut_path)
            print("[INFO] Startup disabled")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to disable startup: {e}")
        return False


def is_startup_enabled():
    """Check if startup is currently enabled."""
    return os.path.exists(get_startup_shortcut_path())

class StandReminderApp:
    def __init__(self):
        self.config = load_config()
        self.paused = False
        self.reminder_active = False
        self.current_level = 0
        self.reminder_start_time: Optional[datetime] = None
        self.last_stand_time = datetime.now()
        self.current_window: Optional[tk.Toplevel] = None
        self.root: Optional[tk.Tk] = None
        self.icon: Optional[pystray.Icon] = None
        self.running = True
        self.escalation_thread: Optional[threading.Thread] = None
        self.state_lock = threading.Lock()  # Protect shared state
        self.config_lock = threading.Lock()  # Protect config modifications

    def create_tray_icon_image(self, color: str = "green") -> Image.Image:
        """Create a simple icon for the system tray."""
        size = 64
        image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)

        # Draw a standing person icon
        colors = {"green": "#4CAF50", "yellow": "#FFC107", "red": "#F44336"}
        fill_color = colors.get(color, "#4CAF50")

        # Head
        draw.ellipse([24, 4, 40, 20], fill=fill_color)
        # Body
        draw.rectangle([28, 20, 36, 44], fill=fill_color)
        # Legs
        draw.rectangle([28, 44, 32, 60], fill=fill_color)
        draw.rectangle([32, 44, 36, 60], fill=fill_color)
        # Arms
        draw.rectangle([18, 24, 28, 28], fill=fill_color)
        draw.rectangle([36, 24, 46, 28], fill=fill_color)

        return image

    def update_icon_color(self, color: str):
        """Update the tray icon color."""
        if self.icon:
            self.icon.icon = self.create_tray_icon_image(color)

    def create_reminder_window(self, level: int):
        """Create a tkinter reminder window for all levels."""
        if self.current_window:
            try:
                self.current_window.destroy()
            except Exception:
                pass

        if self.root is None:
            return

        window = tk.Toplevel(self.root)
        self.current_window = window

        # Play pleasant chime sound
        if self.config.get("sound_enabled", True):
            # Play in background thread so it doesn't block UI
            threading.Thread(target=play_pleasant_chime, args=(level, self.config), daemon=True).start()

        if level == 1:
            # Level 1: Small popup in corner
            self.update_icon_color("yellow")
            window.title("Stand Reminder")
            window.geometry("300x130")
            window.attributes('-topmost', True)
            window.resizable(False, False)
            # Position in bottom-right corner
            window.update_idletasks()
            screen_w = window.winfo_screenwidth()
            screen_h = window.winfo_screenheight()
            window.geometry(f"300x130+{screen_w - 320}+{screen_h - 180}")
            message = "Time to stand up!"
            font_size = 12
            bg_color = '#E3F2FD'
            fg_color = '#1565C0'
        elif level == 2:
            # Level 2: Slightly larger, with sound
            self.update_icon_color("yellow")
            window.title("Stand Reminder")
            window.geometry("340x140")
            window.attributes('-topmost', True)
            window.resizable(False, False)
            window.update_idletasks()
            screen_w = window.winfo_screenwidth()
            screen_h = window.winfo_screenheight()
            window.geometry(f"340x140+{screen_w - 360}+{screen_h - 190}")
            message = "Please stand up and stretch!"
            font_size = 13
            bg_color = '#FFF3E0'
            fg_color = '#E65100'
        elif level == 3:
            # Level 3: Small always-on-top window, centered
            self.update_icon_color("red")
            window.title("Stand Reminder")
            window.geometry("320x200")
            window.attributes('-topmost', True)
            window.resizable(False, False)
            window.update_idletasks()
            self.center_window(window, 320, 200)
            message = "Time to stand up!"
            font_size = 14
            bg_color = '#FFF3E0'
            fg_color = '#E65100'
        elif level == 4:
            # Level 4: Larger centered window
            self.update_icon_color("red")
            window.title("STAND UP NOW!")
            window.geometry("500x320")
            window.attributes('-topmost', True)
            window.resizable(False, False)
            window.update_idletasks()
            self.center_window(window, 500, 320)
            message = "You really need to stand up!\nYour health is important!"
            font_size = 18
            bg_color = '#FFF3E0'
            fg_color = '#E65100'
        else:
            # Level 5: Fullscreen takeover (no decorations, covers everything)
            self.update_icon_color("red")
            window.title("STAND UP!")
            window.attributes('-topmost', True)
            window.update_idletasks()
            # Get screen dimensions and cover entire screen
            screen_w = window.winfo_screenwidth()
            screen_h = window.winfo_screenheight()
            window.overrideredirect(True)  # Remove window decorations
            window.geometry(f"{screen_w}x{screen_h}+0+0")
            message = "STAND UP NOW!\n\nYou cannot dismiss this until you stand up!"
            font_size = 36
            bg_color = '#D32F2F'
            fg_color = 'white'

        # Prevent closing without clicking button
        window.protocol("WM_DELETE_WINDOW", lambda: None)

        window.configure(bg=bg_color)

        # Main frame - smaller padding for small windows
        pad = 5 if level <= 2 else 20
        frame = tk.Frame(window, bg=bg_color)
        frame.pack(expand=True, fill='both', padx=pad, pady=pad)

        # Message label
        label = tk.Label(
            frame,
            text=message,
            font=("Segoe UI", font_size, "bold"),
            bg=bg_color,
            fg=fg_color,
            wraplength=450 if level < 5 else 800
        )
        label.pack(expand=True, pady=(10 if level <= 2 else 20))

        # Button frame to hold both buttons
        button_frame = tk.Frame(frame, bg=bg_color)
        button_frame.pack(pady=(5 if level <= 2 else 15))

        # "I Stood Up" button (green)
        stood_up_style = {
            "font": ("Segoe UI", 16 if level >= 4 else 11, "bold"),
            "bg": "#4CAF50",
            "fg": "white",
            "activebackground": "#388E3C",
            "activeforeground": "white",
            "relief": "flat",
            "cursor": "hand2"
        }

        stood_up_btn = tk.Button(
            button_frame,
            text="I Stood Up!",
            command=self.on_stood_up,
            padx=20 if level <= 2 else 30,
            pady=8 if level <= 2 else 12,
            **stood_up_style
        )
        stood_up_btn.pack(side=tk.LEFT if level <= 2 else tk.TOP, padx=5, pady=3)

        # "Skip to next hour" button (blue/gray)
        minutes_left = self.get_minutes_until_next_hour()
        skip_style = {
            "font": ("Segoe UI", 14 if level >= 4 else 10),
            "bg": "#607D8B",
            "fg": "white",
            "activebackground": "#455A64",
            "activeforeground": "white",
            "relief": "flat",
            "cursor": "hand2"
        }

        skip_btn = tk.Button(
            button_frame,
            text=f"Skip ({minutes_left}min)",
            command=self.on_pause_until_next_hour,
            padx=15 if level <= 2 else 25,
            pady=6 if level <= 2 else 10,
            **skip_style
        )
        skip_btn.pack(side=tk.LEFT if level <= 2 else tk.TOP, padx=5, pady=3)

        window.focus_force()
        window.lift()

    def center_window(self, window, width: int, height: int):
        """Center a window on the screen."""
        screen_width = window.winfo_screenwidth()
        screen_height = window.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        window.geometry(f"{width}x{height}+{x}+{y}")

    def on_stood_up(self):
        """Handle the 'I Stood Up' button click."""
        with self.state_lock:
            self.reminder_active = False
            self.current_level = 0
            self.last_stand_time = datetime.now()
            self.reminder_start_time = None

        if self.current_window:
            try:
                self.current_window.destroy()
            except Exception:
                pass
            self.current_window = None

        self.update_icon_color("green")

    def get_minutes_until_next_hour(self):
        """Calculate minutes until the start of the next hour."""
        now = datetime.now()
        next_hour = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        return int((next_hour - now).total_seconds() / 60)

    def on_pause_until_next_hour(self):
        """Pause reminders until the start of the next hour."""
        minutes = self.get_minutes_until_next_hour()
        interval = self.config.get("reminder_interval_minutes", 30)

        with self.state_lock:
            self.reminder_active = False
            self.current_level = 0
            self.reminder_start_time = None
            # Set last_stand_time so reminder triggers AT the next hour
            # elapsed = (next_hour - last_stand) >= interval triggers reminder
            # So: last_stand = next_hour - interval = now + minutes - interval
            adjusted_minutes = max(0, minutes - interval)
            self.last_stand_time = datetime.now() + timedelta(minutes=adjusted_minutes)
            self.paused = False  # Not technically paused, just delayed

        if self.current_window:
            try:
                self.current_window.destroy()
            except Exception:
                pass
            self.current_window = None

        self.update_icon_color("green")
        next_hour = (datetime.now().replace(minute=0, second=0) + timedelta(hours=1)).strftime("%I:%M %p")
        print(f"[INFO] Paused until {next_hour} ({minutes} minutes)")

    def check_escalation(self):
        """Check if we need to escalate the reminder level."""
        if not self.reminder_active or not self.reminder_start_time:
            return

        elapsed_min = (datetime.now() - self.reminder_start_time).total_seconds() / 60
        delays = self.config["escalation_delays"]

        new_level = 1
        if elapsed_min >= delays["level_5"]:
            new_level = 5
        elif elapsed_min >= delays["level_4"]:
            new_level = 4
        elif elapsed_min >= delays["level_3"]:
            new_level = 3
        elif elapsed_min >= delays["level_2"]:
            new_level = 2

        if new_level > self.current_level:
            self.current_level = new_level
            self.show_reminder(new_level)

    def show_reminder(self, level: int):
        """Show the appropriate reminder for the given level."""
        # Schedule window creation on main thread
        if self.root:
            self.root.after(0, lambda: self.create_reminder_window(level))

    def start_reminder_sequence(self):
        """Start the reminder escalation sequence."""
        with self.state_lock:
            if self.reminder_active:
                return
            self.reminder_active = True
            self.current_level = 1
            self.reminder_start_time = datetime.now()
        self.show_reminder(1)

    def escalation_loop(self):
        """Background thread for checking escalation."""
        while self.running:
            try:
                with self.state_lock:
                    should_check = self.reminder_active and not self.paused
                if should_check:
                    self.check_escalation()
            except Exception as e:
                print(f"[ERROR] Escalation loop error: {e}")
            time_module.sleep(5)

    def reload_config(self):
        """Reload configuration from file."""
        try:
            with self.config_lock:
                self.config = load_config()
        except Exception as e:
            print(f"[ERROR] Failed to reload config: {e}")

    def timer_loop(self):
        """Background thread for the main stand timer."""
        last_config_check = datetime.now()
        last_loop_time = datetime.now()
        while self.running:
            try:
                now = datetime.now()

                # Detect sleep/wake: if more than 60 seconds between loop iterations,
                # the system likely went to sleep. Reset timers to avoid jarring behavior.
                time_since_last_loop = (now - last_loop_time).total_seconds()
                if time_since_last_loop > 60:
                    print(f"[INFO] System resume detected (gap: {time_since_last_loop:.0f}s), resetting timers")
                    with self.state_lock:
                        self.last_stand_time = now
                        if self.reminder_active:
                            self.reminder_active = False
                            self.current_level = 0
                            self.reminder_start_time = None
                    # Close any open reminder window
                    if self.current_window and self.root:
                        self.root.after(0, self._close_current_window)
                    self.update_icon_color("green")
                last_loop_time = now

                # Reload config every 30 seconds to pick up changes
                if (now - last_config_check).total_seconds() >= 30:
                    self.reload_config()
                    last_config_check = now

                with self.state_lock:
                    paused = self.paused
                    reminder_active = self.reminder_active
                    last_stand = self.last_stand_time

                if not paused and is_within_work_hours(self.config):
                    elapsed = (now - last_stand).total_seconds()
                    interval = max(1, self.config["reminder_interval_minutes"]) * 60  # Min 1 minute

                    if elapsed >= interval and not reminder_active:
                        self.start_reminder_sequence()
            except Exception as e:
                print(f"[ERROR] Timer loop error: {e}")

            time_module.sleep(1)

    def _close_current_window(self):
        """Close the current reminder window (must be called from main thread)."""
        if self.current_window:
            try:
                self.current_window.destroy()
            except Exception:
                pass
            self.current_window = None

    def toggle_pause(self, icon=None, item=None):
        """Toggle pause state."""
        with self.state_lock:
            self.paused = not self.paused
            is_paused = self.paused
            if is_paused:
                self.reminder_active = False
                self.current_level = 0
            else:
                self.last_stand_time = datetime.now()

        if is_paused:
            self.update_icon_color("yellow")
            # Clear any active reminder
            if self.current_window:
                try:
                    self.current_window.destroy()
                except Exception:
                    pass
                self.current_window = None
        else:
            self.update_icon_color("green")

        # Sync settings window pause button if open
        self._sync_settings_window()
        # Update tray menu
        if self.icon:
            self.icon.update_menu()

    def open_settings(self, icon=None, item=None):
        """Open the settings window."""
        if self.root:
            self.root.after(0, self.create_settings_window)

    def create_settings_window(self):
        """Create and show the settings window."""
        # Check if settings window already exists
        if hasattr(self, 'settings_window') and self.settings_window:
            try:
                self.settings_window.lift()
                self.settings_window.focus_force()
                return
            except tk.TclError:
                pass  # Window was destroyed

        window = tk.Toplevel(self.root)
        self.settings_window = window
        window.title("Stand Reminder Settings")
        window.geometry("400x520")
        window.resizable(False, False)
        window.attributes('-topmost', True)
        window.configure(bg='#F5F5F5')

        # Center the window
        window.update_idletasks()
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
        x = (screen_w - 400) // 2
        y = (screen_h - 520) // 2
        window.geometry(f"400x520+{x}+{y}")

        # Main frame with padding
        main_frame = tk.Frame(window, bg='#F5F5F5')
        main_frame.pack(fill='both', expand=True, padx=20, pady=20)

        # Title
        title_label = tk.Label(
            main_frame,
            text="Settings",
            font=("Segoe UI", 16, "bold"),
            bg='#F5F5F5',
            fg='#333333'
        )
        title_label.pack(anchor='w', pady=(0, 15))

        # --- Reminder Interval ---
        interval_frame = tk.Frame(main_frame, bg='#F5F5F5')
        interval_frame.pack(fill='x', pady=5)

        tk.Label(
            interval_frame,
            text="Reminder Interval (minutes):",
            font=("Segoe UI", 10),
            bg='#F5F5F5'
        ).pack(side='left')

        self.interval_var = tk.StringVar(value=str(self.config.get("reminder_interval_minutes", 30)))
        interval_spinbox = tk.Spinbox(
            interval_frame,
            from_=1,
            to=120,
            width=5,
            textvariable=self.interval_var,
            font=("Segoe UI", 10)
        )
        interval_spinbox.pack(side='right')

        # --- Work Hours Start ---
        start_frame = tk.Frame(main_frame, bg='#F5F5F5')
        start_frame.pack(fill='x', pady=5)

        tk.Label(
            start_frame,
            text="Work Hours Start (HH:MM):",
            font=("Segoe UI", 10),
            bg='#F5F5F5'
        ).pack(side='left')

        self.start_var = tk.StringVar(value=self.config.get("work_hours_start", "07:30"))
        start_entry = tk.Entry(
            start_frame,
            textvariable=self.start_var,
            width=8,
            font=("Segoe UI", 10)
        )
        start_entry.pack(side='right')

        # --- Work Hours End ---
        end_frame = tk.Frame(main_frame, bg='#F5F5F5')
        end_frame.pack(fill='x', pady=5)

        tk.Label(
            end_frame,
            text="Work Hours End (HH:MM):",
            font=("Segoe UI", 10),
            bg='#F5F5F5'
        ).pack(side='left')

        self.end_var = tk.StringVar(value=self.config.get("work_hours_end", "16:00"))
        end_entry = tk.Entry(
            end_frame,
            textvariable=self.end_var,
            width=8,
            font=("Segoe UI", 10)
        )
        end_entry.pack(side='right')

        # --- Sound Selection ---
        sound_frame = tk.Frame(main_frame, bg='#F5F5F5')
        sound_frame.pack(fill='x', pady=5)

        tk.Label(
            sound_frame,
            text="Notification Sound:",
            font=("Segoe UI", 10),
            bg='#F5F5F5'
        ).pack(side='left')

        self.sound_var = tk.StringVar(value=self.config.get("sound_choice", "soft_chime"))
        sound_combo = ttk.Combobox(
            sound_frame,
            textvariable=self.sound_var,
            values=AVAILABLE_SOUNDS,
            state='readonly',
            width=15
        )
        sound_combo.pack(side='right')

        # --- Test Sound Button ---
        test_frame = tk.Frame(main_frame, bg='#F5F5F5')
        test_frame.pack(fill='x', pady=5)

        test_btn = tk.Button(
            test_frame,
            text="Test Sound",
            command=self.test_sound,
            font=("Segoe UI", 9),
            bg='#2196F3',
            fg='white',
            relief='flat',
            cursor='hand2',
            padx=10,
            pady=3
        )
        test_btn.pack(side='right')

        # --- Sound Enabled Checkbox ---
        self.sound_enabled_var = tk.BooleanVar(value=self.config.get("sound_enabled", True))
        sound_check = tk.Checkbutton(
            main_frame,
            text="Enable notification sounds",
            variable=self.sound_enabled_var,
            font=("Segoe UI", 10),
            bg='#F5F5F5',
            activebackground='#F5F5F5'
        )
        sound_check.pack(anchor='w', pady=10)

        # --- Run on Startup Checkbox ---
        self.startup_var = tk.BooleanVar(value=is_startup_enabled())
        startup_check = tk.Checkbutton(
            main_frame,
            text="Run on Windows startup",
            variable=self.startup_var,
            font=("Segoe UI", 10),
            bg='#F5F5F5',
            activebackground='#F5F5F5'
        )
        startup_check.pack(anchor='w', pady=5)

        # --- Separator ---
        separator = tk.Frame(main_frame, height=1, bg='#CCCCCC')
        separator.pack(fill='x', pady=15)

        # --- Pause/Resume Button ---
        self.pause_btn = tk.Button(
            main_frame,
            text="Resume Reminders" if self.paused else "Pause Reminders",
            command=self.toggle_pause_from_settings,
            font=("Segoe UI", 10),
            bg='#FF9800' if not self.paused else '#4CAF50',
            fg='white',
            relief='flat',
            cursor='hand2',
            padx=15,
            pady=5
        )
        self.pause_btn.pack(anchor='w', pady=10)

        # --- Separator ---
        separator2 = tk.Frame(main_frame, height=1, bg='#CCCCCC')
        separator2.pack(fill='x', pady=10)

        # --- Buttons ---
        button_frame = tk.Frame(main_frame, bg='#F5F5F5')
        button_frame.pack(fill='x', pady=10)

        cancel_btn = tk.Button(
            button_frame,
            text="Cancel",
            command=lambda: window.destroy(),
            font=("Segoe UI", 10),
            bg='#9E9E9E',
            fg='white',
            relief='flat',
            cursor='hand2',
            padx=20,
            pady=5
        )
        cancel_btn.pack(side='right', padx=5)

        save_btn = tk.Button(
            button_frame,
            text="Save",
            command=self.save_settings,
            font=("Segoe UI", 10, "bold"),
            bg='#4CAF50',
            fg='white',
            relief='flat',
            cursor='hand2',
            padx=20,
            pady=5
        )
        save_btn.pack(side='right', padx=5)

        # Handle window close
        window.protocol("WM_DELETE_WINDOW", lambda: self.close_settings_window())

    def test_sound(self):
        """Play the currently selected sound for testing."""
        sound_choice = self.sound_var.get()
        if sound_choice not in AVAILABLE_SOUNDS:
            sound_choice = "soft_chime"
        test_config = {"sound_choice": sound_choice, "sound_enabled": True}
        threading.Thread(target=play_pleasant_chime, args=(1, test_config), daemon=True).start()

    def toggle_pause_from_settings(self):
        """Toggle pause state from the settings window."""
        # toggle_pause() handles all syncing (settings window, menu, icon color)
        self.toggle_pause()

    def validate_time_format(self, time_str: str) -> bool:
        """Validate time string is in HH:MM format."""
        import re
        if not re.match(r'^\d{1,2}:\d{2}$', time_str):
            return False
        try:
            parts = time_str.split(':')
            hours, minutes = int(parts[0]), int(parts[1])
            return 0 <= hours <= 23 and 0 <= minutes <= 59
        except (ValueError, IndexError):
            return False

    def save_settings(self):
        """Save settings and close the window."""
        try:
            # Validate and update config
            interval = int(self.interval_var.get())
            if interval < 1:
                interval = 1
            elif interval > 120:
                interval = 120

            # Validate time formats
            start_time = self.start_var.get().strip()
            end_time = self.end_var.get().strip()

            if not self.validate_time_format(start_time):
                messagebox.showerror("Invalid Time", "Work Hours Start must be in HH:MM format (e.g., 07:30)")
                return

            if not self.validate_time_format(end_time):
                messagebox.showerror("Invalid Time", "Work Hours End must be in HH:MM format (e.g., 16:00)")
                return

            # Update config with lock
            with self.config_lock:
                self.config["reminder_interval_minutes"] = interval
                self.config["work_hours_start"] = start_time
                self.config["work_hours_end"] = end_time
                self.config["sound_choice"] = self.sound_var.get()
                self.config["sound_enabled"] = self.sound_enabled_var.get()

                # Save to file
                save_config(self.config)

            # Handle startup toggle (outside lock - file operations)
            if self.startup_var.get() and not is_startup_enabled():
                enable_startup()
            elif not self.startup_var.get() and is_startup_enabled():
                disable_startup()

            # Update tray menu to reflect changes
            if self.icon:
                self.icon.update_menu()

            # Close window
            self.close_settings_window()

        except ValueError as e:
            # Show error for invalid input
            messagebox.showerror("Invalid Input", f"Please check your input values.\n{e}")

    def close_settings_window(self):
        """Close the settings window."""
        if hasattr(self, 'settings_window') and self.settings_window:
            try:
                self.settings_window.destroy()
            except Exception:
                pass
            self.settings_window = None

    def _sync_settings_window(self):
        """Sync settings window controls with current state (if window is open)."""
        if not hasattr(self, 'settings_window') or not self.settings_window:
            return
        try:
            # Sync pause button
            if hasattr(self, 'pause_btn') and self.pause_btn:
                if self.paused:
                    self.pause_btn.config(text="Resume Reminders", bg='#4CAF50')
                else:
                    self.pause_btn.config(text="Pause Reminders", bg='#FF9800')
            # Sync startup checkbox
            if hasattr(self, 'startup_var') and self.startup_var:
                self.startup_var.set(is_startup_enabled())
        except tk.TclError:
            pass  # Window was destroyed

    def show_startup_notification(self):
        """Show a brief startup notification window."""
        try:
            from PIL import ImageTk

            notif = tk.Toplevel(self.root)
            notif.title("Stand Reminder")
            notif.overrideredirect(True)  # No window decorations
            notif.attributes('-topmost', True)
            notif.configure(bg='#4CAF50')

            # Position in bottom-right corner
            notif.update_idletasks()
            screen_w = notif.winfo_screenwidth()
            screen_h = notif.winfo_screenheight()
            width, height = 300, 80
            x = screen_w - width - 20
            y = screen_h - height - 60
            notif.geometry(f"{width}x{height}+{x}+{y}")

            # Content frame with horizontal layout
            frame = tk.Frame(notif, bg='#4CAF50')
            frame.pack(expand=True, fill='both', padx=10, pady=10)

            # Create and display the tray icon image
            icon_image = self.create_tray_icon_image("green")
            # Resize to fit nicely in notification (48x48)
            icon_image = icon_image.resize((48, 48), Image.Resampling.LANCZOS)
            # Keep reference to prevent garbage collection
            notif.icon_photo = ImageTk.PhotoImage(icon_image)

            # White background frame for the icon so it's visible
            icon_frame = tk.Frame(frame, bg='white', padx=4, pady=4)
            icon_frame.pack(side='left', padx=(0, 10))
            icon_label = tk.Label(icon_frame, image=notif.icon_photo, bg='white')
            icon_label.pack()

            # Text frame
            text_frame = tk.Frame(frame, bg='#4CAF50')
            text_frame.pack(side='left', fill='both', expand=True)

            tk.Label(
                text_frame,
                text="Stand Reminder is running",
                font=("Segoe UI", 11, "bold"),
                bg='#4CAF50',
                fg='white',
                anchor='w'
            ).pack(anchor='w')

            tk.Label(
                text_frame,
                text="Look for this icon in your tray",
                font=("Segoe UI", 9),
                bg='#4CAF50',
                fg='white',
                anchor='w'
            ).pack(anchor='w')

            # Auto-close after 4 seconds (slightly longer to notice the icon)
            notif.after(4000, notif.destroy)

            # Also allow clicking to dismiss
            notif.bind('<Button-1>', lambda e: notif.destroy())

        except Exception as e:
            print(f"[WARNING] Could not show startup notification: {e}")

    def quit_app(self, icon=None, item=None):
        """Quit the application."""
        self.running = False

        if self.current_window:
            try:
                self.current_window.destroy()
            except Exception:
                pass

        if self.icon:
            self.icon.stop()

        if self.root:
            try:
                self.root.quit()
                self.root.destroy()
            except Exception:
                pass

    def toggle_startup(self, icon=None, item=None):
        """Toggle run on startup."""
        if is_startup_enabled():
            disable_startup()
        else:
            enable_startup()
        # Refresh menu to update checkmark
        if self.icon:
            self.icon.update_menu()
        # Sync settings window checkbox if open
        self._sync_settings_window()

    def create_menu(self):
        """Create the system tray menu."""
        return pystray.Menu(
            pystray.MenuItem(
                "Settings",
                self.open_settings,
                default=True  # Left-click opens settings
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                lambda item: "Resume" if self.paused else "Pause",
                self.toggle_pause
            ),
            pystray.MenuItem(
                lambda item: "✓ Run on Startup" if is_startup_enabled() else "Run on Startup",
                self.toggle_startup
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self.quit_app)
        )

    def run(self):
        """Run the application."""
        # Create hidden root window for tkinter
        self.root = tk.Tk()
        self.root.withdraw()

        # Create system tray icon
        self.icon = pystray.Icon(
            "stand_reminder",
            self.create_tray_icon_image("green"),
            "Stand Reminder",
            self.create_menu()
        )

        # Start background threads
        timer_thread = threading.Thread(target=self.timer_loop, daemon=True)
        timer_thread.start()

        escalation_thread = threading.Thread(target=self.escalation_loop, daemon=True)
        escalation_thread.start()

        # Run tray icon in separate thread
        def run_tray():
            self.icon.run()

        tray_thread = threading.Thread(target=run_tray, daemon=True)
        tray_thread.start()

        # Show startup notification after a brief delay
        self.root.after(500, self.show_startup_notification)

        # Main tkinter loop
        def check_running():
            if self.running:
                self.root.after(100, check_running)
            else:
                self.root.quit()

        self.root.after(100, check_running)
        self.root.mainloop()


if __name__ == "__main__":
    # Check for single instance
    if not acquire_single_instance_lock():
        # Another instance is already running - show message and exit
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("Stand Reminder", "Stand Reminder is already running.\n\nLook for the icon in your system tray.")
        root.destroy()
        sys.exit(0)

    # Register cleanup on exit
    atexit.register(release_single_instance_lock)

    app = StandReminderApp()
    app.run()
