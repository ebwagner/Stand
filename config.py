"""Configuration management for Stand Reminder app."""
import json
import os
from pathlib import Path
from datetime import time

DEFAULT_CONFIG = {
    "reminder_interval_minutes": 30,
    "work_hours_start": "07:30",
    "work_hours_end": "16:00",
    "escalation_delays": {
        "level_2": 2,  # minutes after initial reminder
        "level_3": 5,
        "level_4": 10,
        "level_5": 20
    },
    "run_on_startup": False,
    "sound_enabled": True,
    "sound_choice": "soft_chime",  # Options: soft_chime, singing_bowl, meditation_bell, whisper_ding, warm_pulse
    "custom_sound_file": ""  # Optional: path to custom .wav file (overrides sound_choice)
}

# Available built-in sounds
AVAILABLE_SOUNDS = [
    "soft_chime",      # Two-note G-B major third (default)
    "singing_bowl",    # Warm 320Hz with gentle harmonics
    "meditation_bell", # Low 280Hz, longest fade
    "whisper_ding",    # Quietest, barely there
    "warm_pulse",      # Two gentle pulses
]

def get_config_path() -> Path:
    """Get the path to the config file in user's home directory."""
    return Path.home() / ".stand_reminder" / "config.json"

def deep_merge(base: dict, override: dict) -> dict:
    """Deep merge two dictionaries, recursively merging nested dicts."""
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result

def load_config() -> dict:
    """Load configuration from file, creating default if not exists."""
    config_path = get_config_path()

    if config_path.exists():
        try:
            with open(config_path, 'r') as f:
                user_config = json.load(f)
                # Deep merge with defaults to handle missing keys (including nested dicts)
                config = deep_merge(DEFAULT_CONFIG, user_config)
                return config
        except (json.JSONDecodeError, IOError):
            pass

    # Create default config
    save_config(DEFAULT_CONFIG)
    return DEFAULT_CONFIG.copy()

def save_config(config: dict) -> None:
    """Save configuration to file."""
    config_path = get_config_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)

    with open(config_path, 'w') as f:
        json.dump(config, f, indent=2)

def parse_time(time_str: str) -> time:
    """Parse a time string (HH:MM) into a time object."""
    try:
        parts = time_str.split(':')
        if len(parts) != 2:
            raise ValueError(f"Invalid time format: {time_str}")
        hours, minutes = int(parts[0]), int(parts[1])
        return time(hours, minutes)
    except (ValueError, AttributeError) as e:
        print(f"[WARNING] Invalid time format '{time_str}', using 00:00")
        return time(0, 0)

def is_within_work_hours(config: dict) -> bool:
    """Check if current time is within configured work hours."""
    from datetime import datetime

    try:
        now = datetime.now().time()
        start = parse_time(config.get("work_hours_start", "07:00"))
        end = parse_time(config.get("work_hours_end", "16:00"))

        # Handle overnight shifts (e.g., 22:00 to 06:00)
        if start > end:
            return now >= start or now <= end
        return start <= now <= end
    except Exception as e:
        print(f"[WARNING] Error checking work hours: {e}")
        return True  # Default to active if error
