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

        if "ERROR_NO_MATCH" in command or command.startswith("ERROR:"):
            print("Jarvis: I didn't catch that. Please try again.")
            continue

        if "ERROR_NO_MATCH" in command or "ERROR:" in command:
            print("Jarvis: I didn't catch that. Please try again.")
            continue

        if not command:
            continue

        print("You:", command)

        response = jarvis.process(command)

        print("Jarvis:", response)

        subprocess.run([
            "termux-tts-speak",
            "-p", "0.85",
            "-r", "0.90",
            response
        ])
    except KeyboardInterrupt:
        print("\nJarvis stopped.")
        break
