#!/usr/bin/env python3
"""One-command launcher for the intake assistant (backend + frontend).

    python start.py                 first run: asks for your OpenAI key, installs everything, starts the app
    python start.py --reset-key     replace the saved key
    python start.py --no-browser    don't open a browser tab

Uses only the Python standard library, so it runs before any dependency is installed.
Press Ctrl+C to stop both servers.
"""
import argparse
import getpass
import hashlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
KEY_FILE = ROOT / "api.txt"
KEY_LOOKUP = [KEY_FILE, ROOT.parent / "api.txt"]  # same order as intake/llm.py
PLACEHOLDER_KEY = "sk-your-key-here"

MIN_PYTHON = (3, 10)
MIN_NODE = (20, 9)
IS_WINDOWS = os.name == "nt"
VENV_PYTHON = VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")
DEPS_MARKER = ".intake-bot-deps"

# Talks to OpenAI only to confirm the key works; listing models is free. Reads the key from
# api.txt through the app's own loader, so the key never appears on a command line.
VERIFY_KEY_CODE = """
import sys
import openai
from intake.llm import load_api_key
try:
    openai.OpenAI(api_key=load_api_key(), timeout=15, max_retries=0).models.list()
except openai.AuthenticationError:
    sys.exit(3)
except Exception:
    sys.exit(4)
"""


class SetupError(Exception):
    """A problem the user can fix; shown without a traceback."""


def say(message=""):
    print(message, flush=True)


def step(message):
    say(f"\n==> {message}")


def run(cmd, cwd=ROOT, failure=""):
    try:
        subprocess.run([str(c) for c in cmd], cwd=str(cwd), check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SetupError(f"{failure}\n    Command: {' '.join(str(c) for c in cmd)}\n    Error: {exc}")


# ---------------- environment checks ----------------

def check_python():
    if sys.version_info < MIN_PYTHON:
        found = ".".join(str(n) for n in sys.version_info[:3])
        need = ".".join(str(n) for n in MIN_PYTHON)
        raise SetupError(f"Python {need}+ is required, but this is Python {found}.\n"
                         "    Install it from https://www.python.org/downloads/ and run this script again.")


def find_node_tools():
    hint = ("Install the LTS version from https://nodejs.org/ , then open a NEW terminal and run this script again.\n"
            "    Windows: winget install OpenJS.NodeJS.LTS\n"
            "    macOS:   brew install node")
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise SetupError(f"Node.js was not found.\n    {hint}")
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    try:
        version = tuple(int(n) for n in out.lstrip("v").split(".")[:2])
    except ValueError:
        raise SetupError(f"Could not read the Node.js version (got {out!r}).\n    {hint}")
    if version < MIN_NODE:
        need = ".".join(str(n) for n in MIN_NODE)
        raise SetupError(f"Node.js {need}+ is required, but you have {out}.\n    {hint}")
    return npm, out


# ---------------- API key ----------------

def read_saved_key():
    for path in KEY_LOOKUP:
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith("#"):
                continue
            if line.startswith("OPENAI_API_KEY="):
                line = line.split("=", 1)[1].strip().strip("\"'")
            if line:
                return (None if line == PLACEHOLDER_KEY else line), path
    return None, None


def mask(key):
    return f"sk-...{key[-4:]}"


def prompt_key():
    """Returns a saved key, or None if the user chose to continue without one."""
    say("Paste your OpenAI API key and press Enter. Nothing shows while you paste; that is normal.")
    say("Create a key at https://platform.openai.com/api-keys . Leave it blank to run without AI (rule-based replies).")
    while True:
        try:
            if sys.stdin.isatty():
                key = getpass.getpass("OpenAI API key: ").strip()
            else:
                key = input().strip()
        except EOFError:
            key = ""
        if not key:
            return None
        if key.startswith("sk-") and not any(ch.isspace() for ch in key) and key != PLACEHOLDER_KEY:
            KEY_FILE.write_text(key + "\n", encoding="utf-8")
            if not IS_WINDOWS:
                KEY_FILE.chmod(0o600)
            say(f"Saved {mask(key)} to api.txt (this file is git-ignored, so it won't be uploaded).")
            return key
        say("That doesn't look like an OpenAI key (it should start with sk- and contain no spaces). Try again.")


def ensure_key(reset):
    if not reset:
        key, path = read_saved_key()
        if key:
            say(f"Using the key {mask(key)} from {path}.")
            return key
    return prompt_key()


def verify_key():
    """Confirms the saved key with OpenAI; offers another try if OpenAI rejects it."""
    while True:
        code = subprocess.run([str(VENV_PYTHON), "-c", VERIFY_KEY_CODE], cwd=str(ROOT)).returncode
        if code == 0:
            say("OpenAI accepted the key.")
            return
        if code != 3:
            say("WARNING: Could not check the key with OpenAI (network problem?). Starting anyway.")
            return
        say("OpenAI rejected this key.")
        if prompt_key() is None:
            if KEY_FILE.exists():
                KEY_FILE.unlink()   # don't leave a key we know is bad in this project
            say("Continuing without a working key.")
            return


# ---------------- dependencies ----------------

def fingerprint(*paths):
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.read_bytes())
    return digest.hexdigest()


def is_current(marker, value):
    return marker.exists() and marker.read_text(encoding="utf-8").strip() == value


def venv_works():
    if not VENV_PYTHON.exists():
        return False
    try:
        return subprocess.run([str(VENV_PYTHON), "-c", "import pip"], capture_output=True).returncode == 0
    except OSError:
        return False


def install_backend():
    if not venv_works():
        say("Creating a Python virtual environment in .venv ...")
        run([sys.executable, "-m", "venv", "--clear", VENV],
            failure="Could not create the virtual environment. On Debian/Ubuntu, run: sudo apt install python3-venv")
    requirements = ROOT / "requirements.txt"
    marker = VENV / DEPS_MARKER
    value = fingerprint(requirements)
    if is_current(marker, value):
        say("Python packages are up to date.")
        return
    say("Installing Python packages (this can take a few minutes the first time) ...")
    run([VENV_PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-r", requirements],
        failure="Could not install the Python packages. Check your internet connection and try again.")
    marker.write_text(value, encoding="utf-8")


def install_frontend(npm):
    lockfile, package = FRONTEND / "package-lock.json", FRONTEND / "package.json"
    marker = FRONTEND / "node_modules" / DEPS_MARKER
    if (FRONTEND / "node_modules" / "next").exists() and is_current(marker, fingerprint(lockfile, package)):
        say("Frontend packages are up to date.")
        return
    say("Installing frontend packages (this can take a few minutes the first time) ...")
    run([npm, "install", "--no-audit", "--no-fund"], cwd=FRONTEND,
        failure="Could not install the frontend packages. Check your internet connection and try again.")
    marker.write_text(fingerprint(lockfile, package), encoding="utf-8")   # npm may have rewritten the lockfile


# ---------------- servers ----------------

def free_port(start):
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise SetupError(f"No free port found in {start}-{start + 49}.")


def launch(cmd, cwd, env):
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if IS_WINDOWS else {"start_new_session": True}
    return subprocess.Popen([str(c) for c in cmd], cwd=str(cwd), env=env, **options)


def stop(proc):
    if proc.poll() is not None:
        return
    if IS_WINDOWS:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if not IS_WINDOWS:
            os.killpg(proc.pid, signal.SIGKILL)


def wait_until_up(url, servers, timeout):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never send localhost through a proxy
    deadline = time.time() + timeout
    while time.time() < deadline:
        for name, proc in servers.items():
            if proc.poll() is not None:
                raise SetupError(f"The {name} stopped during startup (exit code {proc.returncode}). "
                                 "See the messages above.")
        try:
            with opener.open(url, timeout=5):
                return
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    raise SetupError(f"{url} did not respond within {timeout} seconds. See the messages above.")


def serve(npm, open_browser):
    backend_port, frontend_port = free_port(8000), free_port(3000)
    backend_url = f"http://localhost:{backend_port}"
    frontend_url = f"http://localhost:{frontend_port}"
    env = dict(os.environ, PYTHONUTF8="1", NEXT_PUBLIC_API_URL=backend_url)

    servers = {}
    try:
        servers["backend"] = launch([VENV_PYTHON, "-m", "uvicorn", "backend.main:app", "--port", backend_port], ROOT, env)
        wait_until_up(f"http://127.0.0.1:{backend_port}/api/samples", servers, 60)
        servers["frontend"] = launch([npm, "run", "dev", "--", "--port", frontend_port], FRONTEND, env)
        wait_until_up(frontend_url, servers, 180)

        say(f"\n  The app is running:  {frontend_url}\n  API docs:            {backend_url}/docs\n  Press Ctrl+C to stop.\n")
        if open_browser:
            webbrowser.open(frontend_url)
        while True:
            for name, proc in servers.items():
                if proc.poll() is not None:
                    raise SetupError(f"The {name} stopped unexpectedly (exit code {proc.returncode}). "
                                     "See the messages above.")
            time.sleep(1)
    finally:
        for proc in servers.values():
            stop(proc)


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description="Set up and start the intake assistant.")
    parser.add_argument("--reset-key", action="store_true", help="ask for a new OpenAI API key")
    parser.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, _interrupt)
    if IS_WINDOWS:
        signal.signal(signal.SIGBREAK, _interrupt)   # Ctrl+Break must still stop the servers

    try:
        step("Checking Python and Node.js")
        check_python()
        npm, node_version = find_node_tools()
        say(f"Python {sys.version.split()[0]}, Node.js {node_version}")

        step("OpenAI API key")
        key = ensure_key(args.reset_key)

        step("Installing dependencies")
        install_backend()
        install_frontend(npm)

        if key:
            step("Checking the API key")
            verify_key()

        step("Starting the servers")
        serve(npm, not args.no_browser)
    except KeyboardInterrupt:
        say("\nStopped.")
        return 0
    except SetupError as exc:
        say(f"\nERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
