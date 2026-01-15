"""Generate pleasant, gentle notification sounds based on psychoacoustic research."""
import wave
import struct
import math
import os

def generate_singing_bowl(filename: str, base_freq: float = 320, duration: float = 1.5):
    """
    Generate a gentle singing bowl sound.
    - Low frequency (320 Hz) for warmth
    - Moderate attack (150ms) to avoid startle
    - Faster decay for quicker fade-out
    - Pure sine with subtle harmonics below 2kHz
    """
    sample_rate = 44100
    num_samples = int(sample_rate * duration)

    # Gentle harmonics - all staying well below 2kHz
    harmonics = [
        (1.0, 1.0),      # 320 Hz fundamental
        (2.0, 0.3),      # 640 Hz octave (subtle)
        (3.0, 0.1),      # 960 Hz (very subtle)
    ]

    samples = []
    attack_time = 0.15  # 150ms fade in (faster)

    for i in range(num_samples):
        t = i / sample_rate

        # Quicker attack (still smooth)
        if t < attack_time:
            attack = (t / attack_time) ** 0.5  # Square root curve = gentle
        else:
            attack = 1.0

        # Faster exponential decay
        decay = math.exp(-1.5 * t)

        envelope = attack * decay

        # Sum harmonics (all pure sine waves)
        sample = 0
        for freq_mult, amplitude in harmonics:
            freq = base_freq * freq_mult
            sample += amplitude * math.sin(2 * math.pi * freq * t)

        # Apply envelope and LOW amplitude (0.15 = quiet)
        sample = sample * envelope * 0.15
        sample = max(-1.0, min(1.0, sample))
        samples.append(sample)

    write_wav(filename, samples, sample_rate)


def generate_soft_chime(filename: str):
    """
    Generate a very soft two-note chime (major third interval).
    - Base: 392 Hz (G4) - warm, not too high
    - Second: 494 Hz (B4) - major third above
    - Faster attack and release
    """
    sample_rate = 44100

    # G4 and B4 - major third interval (pleasant)
    notes = [
        (392, 0.6),   # G4 - warm fundamental (faster)
        (494, 0.8),   # B4 - major third
    ]

    all_samples = []

    for freq, duration in notes:
        num_samples = int(sample_rate * duration)
        attack_time = 0.1  # 100ms attack (faster)

        for i in range(num_samples):
            t = i / sample_rate

            # Gentle S-curve attack
            if t < attack_time:
                attack = math.sin((t / attack_time) * math.pi / 2)
            else:
                attack = 1.0

            # Faster decay
            decay = math.exp(-2.5 * t)
            envelope = attack * decay

            # Pure sine wave only (smoothest possible)
            sample = math.sin(2 * math.pi * freq * t)

            # Very low amplitude
            sample = sample * envelope * 0.12
            sample = max(-1.0, min(1.0, sample))
            all_samples.append(sample)

        # Shorter gap between notes
        gap_samples = int(sample_rate * 0.05)
        for i in range(gap_samples):
            all_samples.append(all_samples[-1] * 0.95 if all_samples else 0)

    write_wav(filename, all_samples, sample_rate)


def generate_meditation_bell(filename: str):
    """
    Generate the gentlest possible meditation bell.
    - Very low frequency (280 Hz)
    - Moderate attack (200ms)
    - Faster release (2 seconds)
    - Nearly pure sine
    """
    sample_rate = 44100
    duration = 2.0
    num_samples = int(sample_rate * duration)

    base_freq = 280  # Low, warm frequency
    attack_time = 0.2  # 200ms - faster

    samples = []

    for i in range(num_samples):
        t = i / sample_rate

        # Gradual S-curve attack
        if t < attack_time:
            attack = (1 - math.cos((t / attack_time) * math.pi)) / 2
        else:
            attack = 1.0

        # Faster decay
        decay = math.exp(-1.2 * t)

        envelope = attack * decay

        # Almost pure sine with tiny warmth from sub-harmonic
        sample = (
            math.sin(2 * math.pi * base_freq * t) * 0.9 +
            math.sin(2 * math.pi * base_freq * 0.5 * t) * 0.1  # Sub-harmonic for warmth
        )

        # Quiet amplitude
        sample = sample * envelope * 0.12
        sample = max(-1.0, min(1.0, sample))
        samples.append(sample)

    write_wav(filename, samples, sample_rate)


def generate_whisper_ding(filename: str):
    """
    The softest possible notification - barely there.
    Like a distant wind chime.
    """
    sample_rate = 44100
    duration = 1.2
    num_samples = int(sample_rate * duration)

    base_freq = 350  # Warm mid-range
    attack_time = 0.12  # Faster attack

    samples = []

    for i in range(num_samples):
        t = i / sample_rate

        # Gentle fade in
        if t < attack_time:
            attack = math.sin((t / attack_time) * math.pi / 2)
        else:
            attack = 1.0

        # Faster decay
        decay = math.exp(-2.0 * t)
        envelope = attack * decay

        # Pure sine only
        sample = math.sin(2 * math.pi * base_freq * t)

        # VERY quiet - whisper level
        sample = sample * envelope * 0.08
        sample = max(-1.0, min(1.0, sample))
        samples.append(sample)

    write_wav(filename, samples, sample_rate)


def generate_warm_pulse(filename: str):
    """
    A warm, pulsing tone - like a gentle heartbeat notification.
    Two soft pulses.
    """
    sample_rate = 44100

    base_freq = 300  # Low and warm
    pulse_duration = 0.35  # Faster pulses
    gap_duration = 0.15  # Shorter gap

    all_samples = []

    for pulse in range(2):
        num_samples = int(sample_rate * pulse_duration)
        attack_time = 0.08  # Faster attack
        release_start = 0.15

        for i in range(num_samples):
            t = i / sample_rate

            # Smooth attack
            if t < attack_time:
                envelope = math.sin((t / attack_time) * math.pi / 2)
            elif t > release_start:
                # Smooth release
                release_t = (t - release_start) / (pulse_duration - release_start)
                envelope = math.cos(release_t * math.pi / 2)
            else:
                envelope = 1.0

            # Pure sine
            sample = math.sin(2 * math.pi * base_freq * t)
            sample = sample * envelope * 0.1
            sample = max(-1.0, min(1.0, sample))
            all_samples.append(sample)

        # Gap between pulses (silence)
        if pulse == 0:
            gap_samples = int(sample_rate * gap_duration)
            all_samples.extend([0] * gap_samples)

    write_wav(filename, all_samples, sample_rate)


def write_wav(filename: str, samples: list, sample_rate: int):
    """Write samples to a WAV file."""
    with wave.open(filename, 'w') as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)

        for sample in samples:
            packed = struct.pack('<h', int(sample * 32767))
            wav_file.writeframes(packed)

    print(f"Generated: {filename}")


if __name__ == "__main__":
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sounds_dir = os.path.join(script_dir, "sounds")
    os.makedirs(sounds_dir, exist_ok=True)

    print("Generating gentle notification sounds...\n")

    generate_singing_bowl(os.path.join(sounds_dir, "singing_bowl.wav"))
    generate_soft_chime(os.path.join(sounds_dir, "soft_chime.wav"))
    generate_meditation_bell(os.path.join(sounds_dir, "meditation_bell.wav"))
    generate_whisper_ding(os.path.join(sounds_dir, "whisper_ding.wav"))
    generate_warm_pulse(os.path.join(sounds_dir, "warm_pulse.wav"))

    print("\n✓ All sounds generated in 'sounds' folder")
