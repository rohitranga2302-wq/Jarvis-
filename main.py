#!/usr/bin/env python3
"""
Jarvis - Personal AI Assistant
Main entry point with CLI and voice mode support.
"""

import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.assistant import Jarvis
from voice.loop import run_voice_mode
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


def main():
    parser = argparse.ArgumentParser(description="Jarvis Personal AI Assistant")
    parser.add_argument(
        "--mode",
        "-m",
        choices=["cli", "voice"],
        default="cli",
        help="Run mode: cli (text) or voice (speech)",
    )
    parser.add_argument("--config", "-c", help="Path to config file", default=None)
    parser.add_argument(
        "--setup-auth", action="store_true", help="Run owner passphrase setup"
    )

    args = parser.parse_args()

    config = Config.load(args.config)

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
    else:
        run_cli_mode(jarvis, config)


if __name__ == "__main__":
    main()
