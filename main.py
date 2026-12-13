#!/usr/bin/env python3
"""
Jarvis - Personal AI Assistant
Main entry point with CLI, voice, wake-word, and API modes.
"""

import argparse
import sys
import os
import signal
import asyncio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.assistant import Jarvis
from voice.loop import run_voice_mode
from voice.wake_word import create_wake_word_detector
from config import Config


def run_cli_mode(jarvis: Jarvis, config: Config):
    """Run interactive text-based CLI mode."""
    print("JARVIS INITIALISED")
    print("Memory system: ONLINE")
    print(f"AI Model: {config.ollama_model}")
    print("Type 'help' for commands, 'exit' to quit.\n")

    while jarvis.running:
        try:
            user_input = input("You: ").strip()
            if not user_input:
                continue

            response = jarvis.process(user_input)
            print(f"Jarvis: {response}\n")

        except KeyboardInterrupt:
            print("\nJarvis stopped.")
            break
        except EOFError:
            print("\nGoodbye!")
            break


def run_wake_word_mode(jarvis: Jarvis, config: Config):
    """Run wake-word activated mode."""
    print("JARVIS WAKE-WORD MODE: ONLINE")
    print("Listening for wake words...")

    detector = None

    def on_wake():
        print("\n[Wake word detected]")
        if detector:
            detector.stop()
        try:
            run_voice_mode(jarvis, config)
        finally:
            if detector and jarvis.running:
                print("Restarting wake word detection...")
                detector.start()

    detector = create_wake_word_detector(on_wake, config)
    detector.start()

    try:
        while jarvis.running:
            import time

            time.sleep(1)
    except KeyboardInterrupt:
        print("\nJarvis stopped.")
    finally:
        if detector:
            detector.stop()


async def run_api_mode(jarvis: Jarvis, config: Config):
    """Run REST API server mode."""
    from core.api import JarvisAPI

    host = getattr(config, "api_host", "0.0.0.0")
    port = getattr(config, "api_port", 8080)

    print(f"JARVIS API MODE: ONLINE")
    print(f"Server: http://{host}:{port}")
    print(f"Web UI: http://{host}:{port}/ui")
    print("Press Ctrl+C to stop\n")

    api = JarvisAPI(jarvis, host, port)
    runner = await api.start()

    # Set up signal handlers for graceful shutdown
    shutdown_event = asyncio.Event()

    def signal_handler():
        print("\nShutdown signal received...")
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass

    try:
        await shutdown_event.wait()
    except KeyboardInterrupt:
        print("\nJarvis stopped.")
    finally:
        print("Shutting down API server...")
        await api.stop(runner)
        print("Shutdown complete.")


def main():
    parser = argparse.ArgumentParser(description="Jarvis Personal AI Assistant")
    parser.add_argument(
        "--mode",
        "-m",
        choices=["cli", "voice", "wake", "api"],
        default="cli",
        help="Run mode: cli (text), voice (speech), wake (wake-word), or api (REST server)",
    )
    parser.add_argument("--config", "-c", help="Path to config file", default=None)
    parser.add_argument(
        "--setup-auth", action="store_true", help="Run owner passphrase setup"
    )
    parser.add_argument(
        "--enable-api", action="store_true", help="Enable API server (overrides config)"
    )

    args = parser.parse_args()

    config = Config.load(args.config)
    config.ensure_directories()

    # Override API setting from command line
    if args.enable_api:
        config.api_enabled = True

    if args.setup_auth:
        from security.auth import setup_passphrase

        if setup_passphrase():
            print("Authentication setup complete.")
        else:
            print("Authentication setup failed.")
            sys.exit(1)
        return

    jarvis = Jarvis()

    if args.mode == "voice":
        run_voice_mode(jarvis, config)
    elif args.mode == "wake":
        run_wake_word_mode(jarvis, config)
    elif args.mode == "api":
        asyncio.run(run_api_mode(jarvis, config))
    else:
        run_cli_mode(jarvis, config)


if __name__ == "__main__":
    main()
