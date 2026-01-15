# Stand Reminder

A Windows system tray application that reminds you to stand up and stretch during work hours. Features gentle, escalating reminders that become more insistent if ignored.

## Features

- **Customizable reminder interval** (default: 30 minutes)
- **Work hours aware** - Only active during configured hours (default 7:30am-4pm)
- **Escalating notifications** - Reminders become more insistent if ignored:
  - Level 1: Small popup in corner with chime
  - Level 2: Slightly larger popup (after 2 min)
  - Level 3: Centered always-on-top window (after 5 min)
  - Level 4: Large centered window (after 10 min)
  - Level 5: Fullscreen takeover (after 20 min) - must acknowledge to dismiss
- **Pleasant notification sounds** - 5 calming sound options
- **Settings window** - Easy configuration via GUI (click tray icon)
- **Skip button** - Snooze until the top of the next hour
- **System tray integration** - Runs quietly in background
- **Run on startup** - Optional Windows startup integration
- **Sleep/wake aware** - Resets timers after system resume

## Installation

### Option 1: Download the Executable (Recommended)

1. Download `StandReminder.exe` from the [Releases](../../releases) page
2. Run it - the app will appear in your system tray
3. (Optional) Enable "Run on Startup" from the settings

### Option 2: Run from Source

1. Ensure Python 3.10+ is installed
2. Clone this repository
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Run:
   ```bash
   python stand_reminder.py
   ```

## Usage

- **Left-click** the tray icon to open Settings
- **Right-click** the tray icon for quick options (Pause/Resume, Run on Startup, Quit)
- When a reminder appears:
  - Click **"I Stood Up!"** to acknowledge and reset the timer
  - Click **"Skip"** to snooze until the next hour

## Configuration

Settings can be configured via the Settings window (click the tray icon) or by editing `~/.stand_reminder/config.json`:

| Setting | Default | Description |
|---------|---------|-------------|
| Reminder Interval | 30 min | How often to remind you to stand |
| Work Hours Start | 07:30 | When reminders begin |
| Work Hours End | 16:00 | When reminders stop |
| Sound Enabled | Yes | Play sound with notifications |
| Sound Choice | soft_chime | Which notification sound to use |
| Run on Startup | No | Start automatically with Windows |

### Available Sounds

| Sound | Description |
|-------|-------------|
| `soft_chime` | Two-note G-B major third (default) |
| `singing_bowl` | Warm 320Hz with gentle harmonics |
| `meditation_bell` | Low 280Hz, longest fade |
| `whisper_ding` | Quietest, barely there |
| `warm_pulse` | Two gentle pulses |

## Building from Source

To create a standalone executable:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --add-data "sounds;sounds" --name StandReminder stand_reminder.py
```

The executable will be created in the `dist/` folder.

## License

MIT License - see [LICENSE](LICENSE) for details.
