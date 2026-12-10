from core.assistant import Jarvis
import subprocess

jarvis = Jarvis()

print("JARVIS VOICE MODE: ONLINE")

while jarvis.running:
    try:
        print("\nListening...")

        result = subprocess.run(
            ["termux-speech-to-text"],
            capture_output=True,
            text=True
        )

        command = (result.stdout + "\n" + result.stderr).strip()

        if not command or "ERROR" in command:
            print("Jarvis: I didn't catch that. Please try again.")
            continue

        print("You:", command)

        response = jarvis.process(command)

        print("Jarvis:", response)

        if response:
            subprocess.run([
                "termux-tts-speak",
                "-p", "0.85",
                "-r", "0.90",
                response
            ])

    except KeyboardInterrupt:
        print("\nJarvis stopped.")
        break

print("JARVIS OFFLINE")
