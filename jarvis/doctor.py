#!/usr/bin/env python3
"""
Jarvis Doctor - Health check and diagnostics
"""

import sys
import os
import subprocess
import json
import platform
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from memory.store import get_memory_stats


def check_python():
    """Check Python version."""
    version = sys.version_info
    if version.major >= 3 and version.minor >= 10:
        return True, f"Python {version.major}.{version.minor}.{version.micro}"
    return False, f"Python {version.major}.{version.minor}.{version.micro} (need 3.10+)"


def check_dependencies():
    """Check required Python packages."""
    required = [
        "aiohttp",
        "sqlite3",
        "numpy",
        "requests",
        "bs4",
    ]
    missing = []
    for pkg in required:
        try:
            __import__(pkg.replace("-", "_"))
        except ImportError:
            missing.append(pkg)
    if missing:
        return False, f"Missing: {', '.join(missing)}"
    return True, "All core dependencies installed"


def check_ollama():
    """Check Ollama availability."""
    try:
        result = subprocess.run(
            ["ollama", "list"], capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            lines = result.stdout.strip().split("\n")
            models = [l.split()[0] for l in lines[1:] if l.strip()]
            return (
                True,
                f"Ollama running, models: {', '.join(models) if models else 'none'}",
            )
        return False, "Ollama command failed"
    except FileNotFoundError:
        return False, "Ollama not installed"
    except subprocess.TimeoutExpired:
        return False, "Ollama timeout"
    except Exception as e:
        return False, f"Ollama error: {e}"


def check_termux_api():
    """Check Termux:API availability (Android only)."""
    if "ANDROID_ROOT" not in os.environ and "TERMUX_VERSION" not in os.environ:
        return True, "Not on Android (skipped)"
    try:
        # Check if termux-api-start exists (it's a simple script that starts the service)
        result = subprocess.run(
            ["which", "termux-api-start"], capture_output=True, timeout=5
        )
        if result.returncode == 0:
            return True, "Termux:API available"
        return False, "Termux:API not installed (install from F-Droid)"
    except FileNotFoundError:
        return False, "Termux:API not installed (install from F-Droid)"
    except Exception:
        return False, "Termux:API error"


def check_memory_db():
    """Check memory database."""
    try:
        stats = get_memory_stats()
        return (
            True,
            f"Memory DB OK: {stats.get('total_memories', 0)} memories, {stats.get('db_size_mb', 0)} MB",
        )
    except Exception as e:
        return False, f"Memory DB error: {e}"


def check_config():
    """Check configuration."""
    try:
        config = Config.load()
        config.ensure_directories()
        return True, f"Config OK (model: {config.ollama_model})"
    except Exception as e:
        return False, f"Config error: {e}"


def check_disk_space(path="."):
    """Check available disk space."""
    try:
        stat = os.statvfs(path)
        free_gb = (stat.f_bavail * stat.f_frsize) / (1024**3)
        if free_gb > 1:
            return True, f"Disk space: {free_gb:.1f} GB free"
        return False, f"Low disk space: {free_gb:.1f} GB free"
    except Exception:
        return True, "Disk space check skipped"


def check_git_repo():
    """Check git repository status."""
    try:
        repo_root = Path(__file__).parent.parent
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            changes = result.stdout.strip().split("\n") if result.stdout.strip() else []
            return True, f"Git repo clean ({len(changes)} uncommitted changes)"
        return False, "Not a git repo or git error"
    except Exception as e:
        return False, f"Git check error: {e}"


def check_network():
    """Check network connectivity."""
    try:
        import urllib.request

        urllib.request.urlopen("http://127.0.0.1:11434", timeout=3)
        return True, "Local Ollama reachable"
    except Exception:
        return False, "Local Ollama not reachable (is it running?)"


def main():
    print("============================================")
    print("  JARVIS DOCTOR - Health Check")
    print("============================================")
    print(f"Platform: {platform.system()} {platform.release()}")
    print(f"Python: {sys.version}")
    print("")

    checks = [
        ("Python Version", check_python),
        ("Dependencies", check_dependencies),
        ("Configuration", check_config),
        ("Memory Database", check_memory_db),
        ("Ollama", check_ollama),
        ("Network (Ollama)", check_network),
        ("Termux:API", check_termux_api),
        ("Disk Space", check_disk_space),
        ("Git Repository", check_git_repo),
    ]

    passed = 0
    failed = 0
    warnings = 0

    for name, check_fn in checks:
        try:
            ok, msg = check_fn()
            if ok:
                print(f"  [PASS] {name}: {msg}")
                passed += 1
            else:
                print(f"  [FAIL] {name}: {msg}")
                failed += 1
        except Exception as e:
            print(f"  [WARN] {name}: Check error - {e}")
            warnings += 1

    print("")
    print("============================================")
    print(f"  Results: {passed} passed, {failed} failed, {warnings} warnings")
    print("============================================")

    if failed > 0:
        print("")
        print("Fix the failures above, then run doctor again.")
        sys.exit(1)
    else:
        print("")
        print("All checks passed! Jarvis is ready to run.")
        sys.exit(0)


if __name__ == "__main__":
    main()
