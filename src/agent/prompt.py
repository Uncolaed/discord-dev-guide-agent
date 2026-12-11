"""Masked terminal input: echo `*` per character instead of hiding everything.

`getpass` gives no feedback at all, so a typo is invisible. This shows progress
without showing the secret. Windows has no termios/tty, so it reads keys through
msvcrt instead; a piped stdin falls back to getpass on both platforms.
"""

from __future__ import annotations

import os
import sys


def _echo(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def _masked_posix(prompt: str, mask: str) -> str:
    import select
    import termios
    import tty

    _echo(prompt)
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    chars: list[str] = []
    try:
        tty.setcbreak(fd)
        while True:
            char = sys.stdin.read(1)
            if char in ("\n", "\r", ""):
                break
            if char == "\x03":
                raise KeyboardInterrupt
            if char == "\x04":
                raise EOFError
            if char in ("\x7f", "\b"):
                if chars:
                    chars.pop()
                    _echo("\b \b")
                continue
            if char == "\x1b":
                # Arrow keys and other escape sequences arrive as ESC [ ...;
                # swallow them so they never land inside the key.
                while select.select([sys.stdin], [], [], 0.01)[0]:
                    if sys.stdin.read(1).isalpha():
                        break
                continue
            if char.isprintable():
                chars.append(char)
                _echo(mask)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)

    _echo("\n")
    return "".join(chars)


def _masked_windows(prompt: str, mask: str) -> str:
    import msvcrt

    _echo(prompt)
    chars: list[str] = []
    while True:
        char = msvcrt.getwch()
        if char in ("\r", "\n"):
            break
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\x1a":  # Ctrl-Z
            raise EOFError
        if char in ("\x08", "\x7f"):
            if chars:
                chars.pop()
                _echo("\b \b")
            continue
        if char == "\x00" or char == "\xe0":
            msvcrt.getwch()  # arrow keys and function keys arrive as two codes
            continue
        if char.isprintable():
            chars.append(char)
            _echo(mask)
    _echo("\n")
    return "".join(chars)


def masked_input(prompt: str, mask: str = "*") -> str:
    """Read a line from the terminal, echoing `mask` per character.

    Raises EOFError on Ctrl-D (Ctrl-Z on Windows) and KeyboardInterrupt on Ctrl-C,
    like input().
    """
    if not sys.stdin.isatty():
        from getpass import getpass

        return getpass(prompt)
    if os.name == "nt":
        return _masked_windows(prompt, mask)
    return _masked_posix(prompt, mask)
