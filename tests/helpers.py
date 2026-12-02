"""Helpers shared by the tests of the installation scripts.

make_jail() builds a folder of programs to use as the ONLY PATH of a script: the ordinary tools are real (links), the programs
whose presence the test wants to control (git, unzip, claude, node...) exist only if the test asks for them, as fakes.
So the result does not depend on what is installed on the computer that runs the tests.
"""
import shutil
import sys
from pathlib import Path

# ordinary tools every script needs; the ones that are not on this computer are simply left out
COMMON_TOOLS = ("bash env sed grep egrep cat head tail tr wc sort uniq mktemp rm mkdir ls chmod cp mv dirname basename uname id date awk "
                "find touch ln readlink cut tee sleep stat realpath ps pgrep df xargs tput stty").split()


def write_stub(path: Path, body: str = "exit 0") -> None:
    path.write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
    path.chmod(0o755)


def make_jail(base: Path, fakes=(), real=(), stubs=None, name: str = "jail-bin") -> Path:
    """fakes: names that exist and do nothing (exit 0). real: names to link to the real program, if there is one.
    stubs: {name: shell body} for fakes with a behaviour. name: folder name (use another one for a second jail).
    Returns the folder to use as PATH."""
    jail = base / name
    jail.mkdir(parents=True, exist_ok=True)
    for name in COMMON_TOOLS + list(real):
        found = shutil.which(name)
        if found and not (jail / name).exists():
            (jail / name).symlink_to(found)
    if not (jail / "python3").exists():
        (jail / "python3").symlink_to(sys.executable)
    for name in fakes:
        write_stub(jail / name)
    for name, body in (stubs or {}).items():
        write_stub(jail / name, body)
    return jail


def run_in_terminal(cmd, cwd, env, answers, timeout=120):
    """Runs cmd in a real (pseudo) terminal, like a person at the keyboard. `answers` is a list of (text, reply):
    when `text` appears in the output, `reply` is typed; a reply that is a function is called first (it can change things on disk,
    like the person who runs a command in another window) and returns the text to type. Returns (exit code, all the output)."""
    import os
    import pty
    import select
    import subprocess
    import time
    master, slave = pty.openpty()
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=slave, stdout=slave, stderr=slave, close_fds=True)
    os.close(slave)
    seen = ""
    handled = 0
    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            ready, _, _ = select.select([master], [], [], 0.2)
            if ready:
                try:
                    data = os.read(master, 4096)
                except OSError:
                    break
                if not data:
                    break
                seen += data.decode("utf-8", errors="replace")
                while True:
                    hits = [(seen.find(text, handled), text, reply) for text, reply in answers if seen.find(text, handled) >= 0]
                    if not hits:
                        break
                    index, text, reply = min(hits, key=lambda h: h[0])
                    handled = index + len(text)
                    typed = reply() if callable(reply) else reply
                    os.write(master, typed.encode("utf-8"))
            elif proc.poll() is not None:
                break
        else:
            proc.kill()
            raise TimeoutError("the script did not finish in time; output so far:\n" + seen)
        code = proc.wait(timeout=30)
    finally:
        os.close(master)
        if proc.poll() is None:
            proc.kill()
    return code, seen


def have_ensurepip() -> bool:
    try:
        import ensurepip  # noqa: F401
        return True
    except ImportError:
        return False
