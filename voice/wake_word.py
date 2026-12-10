#!/usr/bin/env python3
"""
Simple wake-word detection for Jarvis.
Uses basic keyword spotting without heavy ML dependencies.
"""

import subprocess
import threading
import time
from typing import Callable


class WakeWordDetector:
    def __init__(
        self,
        wake_words: list[str] = None,
        callback: Callable[[], None] = None,
        config: object = None,
    ):
        self.wake_words = wake_words or ["jarvis", "hey jarvis", "ok jarvis"]
        self.callback = callback
        self.config = config
        self.running = False
        self.listen_thread = None
        self._last_detection = 0
        self._cooldown = 2.0  # seconds between detections

    def _check_wake_word(self, text: str) -> bool:
        """Check if wake word is in text."""
        text_lower = text.lower()
        for wake_word in self.wake_words:
            if wake_word in text_lower:
                return True
        return False

    def _listen_loop(self):
        """Background listening loop."""
        while self.running:
            try:
                result = subprocess.run(
                    ["termux-speech-to-text"], capture_output=True, text=True, timeout=5
                )
                command = (result.stdout + "\n" + result.stderr).strip()

                if command and "ERROR" not in command:
                    if self._check_wake_word(command):
                        now = time.time()
                        if now - self._last_detection > self._cooldown:
                            self._last_detection = now
                            print(f"Wake word detected: {command}")
                            if self.callback:
                                self.callback()

            except subprocess.TimeoutExpired:
                continue
            except Exception as e:
                print(f"Wake word listener error: {e}")
                time.sleep(1)

    def start(self):
        """Start wake word detection."""
        if self.running:
            return
        self.running = True
        self.listen_thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.listen_thread.start()
        print(
            f"Wake word detection started. Listening for: {', '.join(self.wake_words)}"
        )

    def stop(self):
        """Stop wake word detection."""
        self.running = False
        if self.listen_thread:
            self.listen_thread.join(timeout=2)
        print("Wake word detection stopped.")


def create_wake_word_detector(
    callback: Callable[[], None], config: object = None
) -> WakeWordDetector:
    """Factory function to create wake word detector."""
    return WakeWordDetector(callback=callback, config=config)


if __name__ == "__main__":

    def on_wake():
        print("WAKE WORD DETECTED!")

    detector = create_wake_word_detector(on_wake)
    detector.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        detector.stop()
