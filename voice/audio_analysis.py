"""
Lightweight audio analysis for pattern detection (humming, repeated phrases).
Uses only numpy/stdlib - no heavy ML dependencies.
Designed for Snapdragon 695 / Termux environment.
"""

import math
import time
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable
import subprocess
import json


@dataclass
class AudioFeatures:
    """Extracted audio features from a short clip."""

    rms_energy: float
    zero_crossing_rate: float
    spectral_centroid: float
    dominant_frequency: float
    pitch_stability: float
    duration: float
    timestamp: float


@dataclass
class PatternMatch:
    """A detected pattern (humming, repeated phrase, etc.)."""

    pattern_type: str  # "humming", "repeated_phrase", "song_fragment"
    confidence: float
    features: AudioFeatures
    count: int
    first_heard: float
    last_heard: float
    suggested_action: str = ""


class AudioAnalyzer:
    """
    Lightweight audio analyzer using termux-microphone-record + numpy.
    Detects humming patterns and repeated phrases without heavy ML.
    """

    def __init__(self, config=None):
        self.config = config
        self.enabled = True
        self.running = False
        self.thread = None

        # Pattern tracking
        self.recent_features: deque = deque(maxlen=50)
        self.pattern_counts: Dict[str, int] = {}
        self.pattern_first_seen: Dict[str, float] = {}
        self.pattern_last_seen: Dict[str, float] = {}
        self.last_notification: Dict[str, float] = {}

        # Callbacks
        self.on_pattern_detected: Optional[Callable[[PatternMatch], None]] = None

        # Thresholds (tuned for humming detection)
        self.humming_min_duration = 1.0
        self.humming_max_duration = 10.0
        self.humming_pitch_stability_threshold = 0.7
        self.humming_energy_threshold = 0.02
        self.phrase_similarity_threshold = 0.8

    def start(self):
        """Start background audio analysis."""
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._analysis_loop, daemon=True)
        self.thread.start()

    def stop(self):
        """Stop background audio analysis."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)

    def _analysis_loop(self):
        """Main analysis loop - records short clips and analyzes them."""
        while self.running:
            try:
                if not self.enabled:
                    time.sleep(5)
                    continue

                # Record 2-second clip via termux-microphone-record
                features = self._record_and_analyze(2.0)
                if features:
                    self._process_features(features)

            except Exception as e:
                print(f"Audio analysis error: {e}")
            finally:
                # Respect configured interval
                interval = (
                    getattr(self.config, "listening_interval", 2.0)
                    if self.config
                    else 2.0
                )
                time.sleep(interval)

    def _record_and_analyze(self, duration: float) -> Optional[AudioFeatures]:
        """Record audio via termux-microphone-record and extract features."""
        try:
            # Use termux-microphone-record to capture audio
            # Output to temporary file
            import tempfile

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            # Record: termux-microphone-record -f <file> -l <duration_seconds> -r <sample_rate>
            result = subprocess.run(
                [
                    "termux-microphone-record",
                    "-f",
                    tmp_path,
                    "-l",
                    str(int(duration)),
                    "-r",
                    "16000",  # 16kHz is enough for voice/humming
                ],
                capture_output=True,
                timeout=duration + 5,
            )

            if result.returncode != 0:
                return None

            # Read and analyze the WAV file
            features = self._analyze_wav(tmp_path, duration)

            # Cleanup
            try:
                import os

                os.unlink(tmp_path)
            except:
                pass

            return features

        except subprocess.TimeoutExpired:
            return None
        except FileNotFoundError:
            # termux-microphone-record not available
            return None
        except Exception as e:
            print(f"Recording error: {e}")
            return None

    def _analyze_wav(self, filepath: str, duration: float) -> Optional[AudioFeatures]:
        """Analyze WAV file for audio features using pure Python (no numpy dependency)."""
        try:
            import wave
            import struct

            with wave.open(filepath, "rb") as wav:
                n_channels = wav.getnchannels()
                sample_width = wav.getsampwidth()
                frame_rate = wav.getframerate()
                n_frames = wav.getnframes()

                # Read all frames
                raw_data = wav.readframes(n_frames)

                # Convert to samples (assuming 16-bit mono)
                if sample_width == 2:
                    fmt = f"<{n_frames}h"  # little-endian signed short
                    samples = struct.unpack(fmt, raw_data)
                    # Convert to mono if stereo
                    if n_channels == 2:
                        samples = [
                            (samples[i] + samples[i + 1]) / 2
                            for i in range(0, len(samples), 2)
                        ]
                else:
                    return None

            if not samples:
                return None

            # Normalize to [-1, 1]
            samples = [s / 32768.0 for s in samples]

            # Compute features
            return self._compute_features(samples, frame_rate, duration)

        except Exception as e:
            print(f"WAV analysis error: {e}")
            return None

    def _compute_features(
        self, samples: List[float], sample_rate: int, duration: float
    ) -> AudioFeatures:
        """Compute audio features from samples."""
        n = len(samples)

        # RMS Energy
        rms = math.sqrt(sum(s * s for s in samples) / n)

        # Zero Crossing Rate
        zero_crossings = sum(1 for i in range(1, n) if samples[i] * samples[i - 1] < 0)
        zcr = zero_crossings / n

        # Autocorrelation for pitch detection (simplified)
        # Find fundamental frequency using autocorrelation
        max_lag = min(sample_rate // 50, n // 2)  # Max 50Hz
        min_lag = max(sample_rate // 500, 1)  # Min 500Hz

        best_lag = 0
        best_corr = -1

        for lag in range(min_lag, max_lag):
            corr = sum(samples[i] * samples[i + lag] for i in range(n - lag)) / (
                n - lag
            )
            if corr > best_corr:
                best_corr = corr
                best_lag = lag

        dominant_freq = sample_rate / best_lag if best_lag > 0 else 0

        # Pitch stability (how consistent the frequency is)
        # Split into chunks and check frequency consistency
        chunk_size = sample_rate // 10  # 100ms chunks
        chunk_freqs = []
        for i in range(0, n - chunk_size, chunk_size):
            chunk = samples[i : i + chunk_size]
            # Simple peak detection for this chunk
            # (simplified - in practice would use autocorrelation per chunk)
            chunk_freqs.append(dominant_freq)  # Placeholder

        # Spectral centroid (brightness) - weighted average of frequencies
        # Simplified: use dominant frequency as proxy
        spectral_centroid = dominant_freq

        # Pitch stability: 1.0 = perfectly stable, 0.0 = unstable
        pitch_stability = best_corr if best_corr > 0 else 0

        return AudioFeatures(
            rms_energy=rms,
            zero_crossing_rate=zcr,
            spectral_centroid=spectral_centroid,
            dominant_frequency=dominant_freq,
            pitch_stability=pitch_stability,
            duration=duration,
            timestamp=time.time(),
        )

    def _process_features(self, features: AudioFeatures):
        """Process extracted features to detect patterns."""
        self.recent_features.append(features)

        # Detect humming: stable pitch, moderate energy, low ZCR (tonal)
        is_humming = self._is_humming(features)

        if is_humming:
            self._register_pattern("humming", features)

        # Detect repeated phrases (simplified - would need speech-to-text for real implementation)
        # For now, detect repeated similar audio patterns
        self._detect_repeated_patterns(features)

    def _is_humming(self, features: AudioFeatures) -> bool:
        """Check if features match humming profile."""
        # Humming characteristics:
        # - Stable pitch (high pitch_stability)
        # - Moderate energy (not silence, not shouting)
        # - Low zero-crossing rate (tonal, not noisy)
        # - Frequency in vocal range (80-400 Hz for humming)

        if features.duration < self.humming_min_duration:
            return False
        if features.duration > self.humming_max_duration:
            return False
        if features.pitch_stability < self.humming_pitch_stability_threshold:
            return False
        if features.rms_energy < self.humming_energy_threshold:
            return False
        if features.dominant_frequency < 80 or features.dominant_frequency > 400:
            return False
        if features.zero_crossing_rate > 0.3:  # Too noisy
            return False

        return True

    def _register_pattern(self, pattern_type: str, features: AudioFeatures):
        """Register a pattern occurrence."""
        now = time.time()
        key = pattern_type

        if key not in self.pattern_counts:
            self.pattern_counts[key] = 0
            self.pattern_first_seen[key] = now

        self.pattern_counts[key] += 1
        self.pattern_last_seen[key] = now

        # Check if we should notify
        threshold = (
            getattr(self.config, "humming_detection_threshold", 3) if self.config else 3
        )
        cooldown = (
            getattr(self.config, "pattern_cooldown_seconds", 300)
            if self.config
            else 300
        )

        if self.pattern_counts[key] >= threshold:
            last_notify = self.last_notification.get(key, 0)
            if now - last_notify > cooldown:
                self._notify_pattern(pattern_type, features)
                self.last_notification[key] = now

    def _detect_repeated_patterns(self, features: AudioFeatures):
        """Detect repeated similar audio patterns (simplified)."""
        if len(self.recent_features) < 5:
            return

        # Compare recent features for similarity
        recent = list(self.recent_features)[-10:]
        similar_count = 0

        for f in recent[:-1]:
            # Simple similarity: compare dominant frequency and energy
            freq_diff = abs(f.dominant_frequency - features.dominant_frequency) / max(
                f.dominant_frequency, 1
            )
            energy_diff = abs(f.rms_energy - features.rms_energy) / max(
                f.rms_energy, 0.001
            )

            if freq_diff < 0.1 and energy_diff < 0.3:
                similar_count += 1

        threshold = (
            getattr(self.config, "phrase_repetition_threshold", 3) if self.config else 3
        )
        if similar_count >= threshold:
            key = "repeated_audio"
            now = time.time()
            if key not in self.pattern_counts:
                self.pattern_counts[key] = 0
            self.pattern_counts[key] += 1

            cooldown = (
                getattr(self.config, "pattern_cooldown_seconds", 300)
                if self.config
                else 300
            )
            last_notify = self.last_notification.get(key, 0)
            if now - last_notify > cooldown:
                self._notify_pattern("repeated_audio", features)
                self.last_notification[key] = now

    def _notify_pattern(self, pattern_type: str, features: AudioFeatures):
        """Notify callback of detected pattern."""
        if self.on_pattern_detected:
            count = self.pattern_counts.get(pattern_type, 0)
            match = PatternMatch(
                pattern_type=pattern_type,
                confidence=min(features.pitch_stability, 1.0),
                features=features,
                count=count,
                first_heard=self.pattern_first_seen.get(pattern_type, time.time()),
                last_heard=time.time(),
                suggested_action=self._get_suggested_action(pattern_type),
            )
            self.on_pattern_detected(match)

    def _get_suggested_action(self, pattern_type: str) -> str:
        """Get suggested action for pattern type."""
        actions = {
            "humming": "Want me to identify the song or play it?",
            "repeated_audio": "You've repeated that sound - want me to do something with it?",
            "repeated_phrase": "You've said that a few times - should I set a reminder?",
        }
        return actions.get(pattern_type, "")

    def get_stats(self) -> Dict:
        """Get analysis statistics."""
        return {
            "enabled": self.enabled,
            "running": self.running,
            "patterns_detected": dict(self.pattern_counts),
            "recent_features_count": len(self.recent_features),
        }


# Global instance
_analyzer: Optional[AudioAnalyzer] = None


def get_analyzer(config=None) -> AudioAnalyzer:
    """Get or create global analyzer instance."""
    global _analyzer
    if _analyzer is None:
        _analyzer = AudioAnalyzer(config)
    return _analyzer


def start_analysis(config=None):
    """Start global audio analysis."""
    get_analyzer(config).start()


def stop_analysis():
    """Stop global audio analysis."""
    global _analyzer
    if _analyzer:
        _analyzer.stop()


if __name__ == "__main__":
    # Test
    analyzer = AudioAnalyzer()
    print("Testing audio analyzer...")
    print("Features:", analyzer._compute_features([0.1] * 16000, 16000, 1.0))
