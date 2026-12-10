#!/usr/bin/env python3
"""
Jarvis Voice Loop with async support, interruption handling, and continuous listening.
"""

import asyncio
import subprocess
import threading
import time
from core.assistant import Jarvis
from config import DEFAULT_CONFIG

# Import optional modules
try:
    from voice.audio_analysis import AudioAnalyzer, start_analysis, stop_analysis

    AUDIO_ANALYSIS_AVAILABLE = True
except ImportError:
    AUDIO_ANALYSIS_AVAILABLE = False

try:
    from tools.awareness import AwarenessEngine, start_awareness, stop_awareness

    AWARENESS_AVAILABLE = True
except ImportError:
    AWARENESS_AVAILABLE = False


class VoiceLoop:
    def __init__(self, jarvis: Jarvis, config: DEFAULT_CONFIG):
        self.jarvis = jarvis
        self.config = config
        self.running = False
        self.tts_process = None
        self.tts_lock = threading.Lock()
        self.interrupt_flag = threading.Event()

        # Continuous listening
        self.continuous_listening = getattr(config, "continuous_listening", True)
        self.listening_interval = getattr(config, "listening_interval", 2.0)
        self.last_listen_time = 0
        self.wake_word_detected = False

        # Audio analysis for pattern detection
        self.audio_analyzer = None
        self.awareness_engine = None
        self._init_background_services()

    def _init_background_services(self):
        """Initialize audio analysis and awareness engine."""
        if AUDIO_ANALYSIS_AVAILABLE and getattr(
            self.config, "pattern_detection_enabled", True
        ):
            try:
                self.audio_analyzer = AudioAnalyzer(self.config)
                self.audio_analyzer.on_pattern_detected = self._on_audio_pattern
                self.audio_analyzer.start()
            except Exception as e:
                print(f"Audio analysis init failed: {e}")

        if AWARENESS_AVAILABLE:
            try:
                self.awareness_engine = AwarenessEngine(self.config, self.jarvis)
                self.awareness_engine.on_suggestion = self._on_awareness_suggestion
                self.awareness_engine.start()
            except Exception as e:
                print(f"Awareness engine init failed: {e}")

    def _on_audio_pattern(self, pattern_match):
        """Callback for detected audio patterns."""
        print(
            f"\n[Pattern detected: {pattern_match.pattern_type} x{pattern_match.count}]"
        )
        if pattern_match.suggested_action:
            print(f"Jarvis: {pattern_match.suggested_action}")
            # Could auto-execute or wait for user response
            # For now, just notify

    def _on_awareness_suggestion(self, suggestion):
        """Callback for proactive suggestions."""
        print(f"\n[Suggestion] {suggestion.message}")
        # Could speak the suggestion
        # self.speak(suggestion.message)

    def speak(self, text: str):
        """Speak text with interruption support."""
        if not text:
            return

        self.interrupt_flag.clear()

        def _speak():
            with self.tts_lock:
                if self.interrupt_flag.is_set():
                    return
                self.tts_process = subprocess.Popen(
                    [
                        "termux-tts-speak",
                        "-p",
                        str(self.config.tts_pitch),
                        "-r",
                        str(self.config.tts_rate),
                        text,
                    ]
                )
                self.tts_process.wait()
                self.tts_process = None

        tts_thread = threading.Thread(target=_speak, daemon=True)
        tts_thread.start()
        return tts_thread

    def interrupt(self):
        """Interrupt current TTS."""
        self.interrupt_flag.set()
        with self.tts_lock:
            if self.tts_process:
                self.tts_process.terminate()
                self.tts_process = None

    def listen(self) -> str:
        """Listen for speech input."""
        try:
            result = subprocess.run(
                ["termux-speech-to-text"],
                capture_output=True,
                text=True,
                timeout=self.config.stt_timeout,
            )
            command = (result.stdout + "\n" + result.stderr).strip()
            return command
        except subprocess.TimeoutExpired:
            return ""

    def listen_continuous(self) -> str:
        """Quick listen for continuous mode (shorter timeout)."""
        try:
            result = subprocess.run(
                ["termux-speech-to-text"],
                capture_output=True,
                text=True,
                timeout=3,  # Shorter timeout for continuous
            )
            command = (result.stdout + "\n" + result.stderr).strip()
            return command
        except subprocess.TimeoutExpired:
            return ""

    async def run(self):
        """Main voice loop with continuous listening support."""
        self.running = True
        print("JARVIS VOICE MODE: ONLINE")

        if self.continuous_listening:
            print(
                "Continuous listening ENABLED - Say 'Jarvis' or 'Hey Jarvis' to activate"
            )
        else:
            print("Press Enter to listen, or say wake word")

        while self.running and self.jarvis.running:
            try:
                # Check battery-aware pause
                if (
                    getattr(self.config, "battery_aware", True)
                    and self._should_pause_for_battery()
                ):
                    print("\n[Battery low - pausing heavy operations]")
                    await asyncio.sleep(30)
                    continue

                if self.continuous_listening:
                    # Continuous listening mode
                    await self._continuous_listen_loop()
                else:
                    # Manual listening mode
                    await self._manual_listen_loop()

            except KeyboardInterrupt:
                print("\nJarvis stopped.")
                break
            except Exception as e:
                print(f"Voice loop error: {e}")
                await asyncio.sleep(1)

        self._cleanup()
        print("JARVIS OFFLINE")

    async def _continuous_listen_loop(self):
        """Continuous listening loop - periodically checks for wake word."""
        # Quick listen for wake word
        command = await asyncio.get_event_loop().run_in_executor(
            None, self.listen_continuous
        )

        if command:
            # Check for wake words
            wake_words = ["jarvis", "hey jarvis", "ok jarvis", "jarvis wake"]
            command_lower = command.lower()

            if any(ww in command_lower for ww in wake_words):
                self.wake_word_detected = True
                print("\nWake word detected!")
                self.speak("Yes?")

                # Now listen for actual command
                command = await asyncio.get_event_loop().run_in_executor(
                    None, self.listen
                )

                if command and "ERROR" not in command:
                    print("You:", command)
                    response = await self.jarvis.process_async(command)
                    print("Jarvis:", response)
                    if response:
                        tts_thread = self.speak(response)
                        if tts_thread:
                            tts_thread.join()
                self.wake_word_detected = False
            else:
                # Not a wake word - could be background humming, register for pattern detection
                if self.audio_analyzer:
                    # The audio analyzer runs in background, but we can also
                    # feed it commands for phrase repetition detection
                    pass

        else:
            # No speech detected - respect interval
            await asyncio.sleep(self.listening_interval)

    async def _manual_listen_loop(self):
        """Manual listening loop (original behavior)."""
        print("\nListening...")

        command = await asyncio.get_event_loop().run_in_executor(None, self.listen)

        if not command or "ERROR" in command:
            print("Jarvis: I didn't catch that. Please try again.")
            return

        print("You:", command)

        # Check for interrupt command during processing
        if self.interrupt_flag.is_set():
            print("Jarvis: Interrupted.")
            return

        response = await self.jarvis.process_async(command)

        print("Jarvis:", response)

        if response:
            tts_thread = self.speak(response)
            if tts_thread:
                tts_thread.join()

    def _should_pause_for_battery(self) -> bool:
        """Check if we should pause for battery."""
        try:
            result = subprocess.run(
                ["termux-battery-status"], capture_output=True, text=True, timeout=5
            )
            import json

            data = json.loads(result.stdout)
            percentage = data.get("percentage", 100)
            threshold = getattr(self.config, "low_battery_threshold", 20)
            return percentage <= threshold
        except:
            return False

    def _cleanup(self):
        """Cleanup background services."""
        if self.audio_analyzer:
            self.audio_analyzer.stop()
        if self.awareness_engine:
            self.awareness_engine.stop()


def run_voice_mode(jarvis: Jarvis, config: DEFAULT_CONFIG):
    """Entry point for voice mode."""
    loop = VoiceLoop(jarvis, config)
    asyncio.run(loop.run())


if __name__ == "__main__":
    jarvis = Jarvis()
    run_voice_mode(jarvis, DEFAULT_CONFIG)
