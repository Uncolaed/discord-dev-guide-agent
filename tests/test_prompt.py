import os
import select
import subprocess
import sys
import time

import pytest

try:  # pty does not exist on Windows; the import must not break collection there
    import pty
except ImportError:  # pragma: no cover - Windows only
    pty = None

pytestmark = pytest.mark.skipif(
    pty is None or os.name != "posix", reason="drives a real POSIX pty; Windows uses msvcrt"
)

CODE_TEMPLATE = """
from agent.prompt import masked_input
try:
    value = masked_input("Key: ")
    print("GOT", repr(value))
except EOFError:
    print("GOT EOFError")
"""


def drive(keys: list[bytes], timeout: float = 15) -> str:
    """Run masked_input inside a real pty, typing `keys` one burst at a time."""
    master, slave = pty.openpty()
    env = dict(os.environ, PYTHONPATH="src", PYTHONUNBUFFERED="1")
    process = subprocess.Popen(
        [sys.executable, "-c", CODE_TEMPLATE],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        env=env,
    )
    os.close(slave)
    time.sleep(0.3)
    for burst in keys:
        os.write(master, burst)
        time.sleep(0.05)

    output = b""
    deadline = time.time() + timeout
    while time.time() < deadline:
        ready, _, _ = select.select([master], [], [], 0.3)
        if ready:
            try:
                data = os.read(master, 4096)
            except OSError:
                break
            if not data:
                break
            output += data
        elif process.poll() is not None:
            break
    process.wait(timeout=5)
    return output.decode(errors="replace")


def test_each_character_is_echoed_as_a_star():
    out = drive([b"abc\n"])
    assert "Key: ***" in out
    assert "GOT 'abc'" in out
    assert "abc" not in out.split("GOT")[0], "the key itself must never be echoed"


def test_backspace_edits_the_value_and_the_display():
    out = drive([b"abx", b"\x7f", b"c\n"])
    assert "GOT 'abc'" in out
    assert "\b \b" in out  # the erasing sequence


def test_ctrl_d_exits_cleanly():
    out = drive([b"\x04"])
    assert "GOT EOFError" in out


def test_windows_uses_msvcrt_not_termios():
    """The pre-Windows version imported termios unconditionally and crashed on cmd."""
    import inspect

    from agent import prompt

    assert "_masked_windows" in dir(prompt)
    source = inspect.getsource(prompt._masked_windows)
    assert "msvcrt" in source
    # termios must only be imported inside the POSIX branch.
    module_source = inspect.getsource(prompt)
    assert module_source.index("def _masked_posix") < module_source.index("import termios")


def test_non_terminal_falls_back_to_getpass(monkeypatch):
    import io

    from agent import prompt

    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    monkeypatch.setattr("getpass.getpass", lambda text="": "from-getpass")
    assert prompt.masked_input("Key: ") == "from-getpass"
