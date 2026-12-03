from __future__ import annotations

import io
import os
import re
import unittest
from contextlib import redirect_stdout
from importlib import import_module
from unittest.mock import patch

from terminaltexteffects.engine.terminal import Terminal

# The package attribute `setup` is the CLI command, so import the module by name.
setup = import_module("xerxes_tg.setup")

_ANSI = re.compile(r"\x1b(?:\[[0-9;?]*[A-Za-z]|[78])")


class BannerTests(unittest.TestCase):
    def _play(self, play) -> str:
        """Run an animation and return its last frame without colors."""
        frames: list[str] = []
        with (
            patch.object(Terminal, "print", lambda _self, frame: frames.append(frame)),
            redirect_stdout(io.StringIO()),
        ):
            play()
        self.assertTrue(frames, "animation fell back to plain text")
        return _ANSI.sub("", frames[-1])

    def _assert_box_aligned(self, frame: str) -> None:
        lines = [line.rstrip() for line in frame.splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 3)
        self.assertEqual(len({len(line) - len(line.lstrip()) for line in lines}), 1)
        self.assertEqual(len({len(line) for line in lines}), 1)

    def test_setup_banner_animates_with_aligned_borders(self) -> None:
        async def stop_after_banner() -> None:
            with patch.object(setup.time, "sleep"), patch.object(
                setup, "_load_config", side_effect=KeyboardInterrupt,
            ):
                await setup._run_setup()

        def play() -> None:
            # Drive the coroutine by hand: it stops before its first await.
            with self.assertRaises(KeyboardInterrupt):
                stop_after_banner().send(None)

        self._assert_box_aligned(self._play(play))

    def test_finish_banner_animates_with_aligned_borders(self) -> None:
        self._assert_box_aligned(self._play(setup._finish_animation))


def _screen(output: str, height: int, width: int) -> list[str]:
    """Replay terminal output and return the visible lines."""
    rows = [""]
    row = col = 0
    wrap = True
    for params, command, char in re.findall(r"\x1b\[([0-9;?]*)([A-Za-z])|([^\x1b])", output):
        if command == "A":
            top = max(0, len(rows) - height)
            row = max(top, row - int(params or 1))
        elif command == "J":
            rows[row:] = [rows[row][:col]]
        elif params == "?7" and command in "lh":
            wrap = command == "h"
        elif char == "\r":
            col = 0
        elif char:
            if char == "\n" or (col == width and wrap):
                row, col = row + 1, 0
                if row == len(rows):
                    rows.append("")
            if char != "\n":
                col = min(col, width - 1)
                rows[row] = rows[row][:col].ljust(col) + char + rows[row][col + 1 :]
                col += 1
    return rows[-height:]


class SelectorTests(unittest.TestCase):
    def _screens(self, keys: list[str], height: int) -> list[list[str]]:
        """Return the screen as seen before each keypress, then after finishing."""
        out = io.StringIO()
        out.write("\n" * height + "INSTRUCTIONS\n")
        screens = []
        pending = iter([*keys, "enter"])

        def readkey() -> str:
            screens.append(_screen(out.getvalue(), height, 80))
            return next(pending)

        items = [(f"chat {i} " + "long name " * (i % 12), str(i)) for i in range(100)]
        with (
            patch.object(setup, "_readkey", readkey),
            patch("shutil.get_terminal_size", return_value=os.terminal_size((80, height))),
            redirect_stdout(out),
        ):
            setup._interactive_select(items, noun="chats")
        screens.append(_screen(out.getvalue(), height, 80))
        return screens

    def test_list_stays_in_place_while_navigating(self) -> None:
        keys = ["down"] * 30 + ["up"] * 10 + ["right", "left", "space", "/", "4", "enter", "esc", "down"]
        for height in (54, 24):
            with self.subTest(height=height):
                for screen in self._screens(keys, height):
                    self.assertEqual(screen.count("INSTRUCTIONS"), 1)
                    below = screen[screen.index("INSTRUCTIONS") + 1 :]
                    if any(below):
                        self.assertIn("page", below[0])
                        self.assertEqual(sum("page" in line and "│" in line for line in screen), 1)

    def _select_access(self, keys: list[str]) -> tuple[tuple, str]:
        out = io.StringIO()
        with patch.object(setup, "_readkey", side_effect=keys), redirect_stdout(out):
            result = setup._select_chats([(10, "one"), (20, "two")], [], [])
        return result, out.getvalue()

    def test_enter_without_selected_chats_does_not_grant_access(self) -> None:
        result, output = self._select_access(["enter", "enter", "space", "enter"])
        self.assertEqual(result, ([10], []))
        self.assertIn("Select at least one", output)

    def test_write_only_selection_is_accepted(self) -> None:
        self.assertEqual(self._select_access(["w", "enter"])[0], ([], [10]))

    def test_allow_all_needs_confirmation(self) -> None:
        self.assertEqual(self._select_access(["a", "y"])[0], (None, None))
        self.assertEqual(self._select_access(["a", "n", "space", "enter"])[0], ([10], []))
        self.assertEqual(self._select_access(["a", "enter", "space", "enter"])[0], ([10], []))

    def test_agent_selection_may_be_empty(self) -> None:
        with patch.object(setup, "_readkey", side_effect=["enter"]), redirect_stdout(io.StringIO()):
            self.assertEqual(setup._select_agents(), [])


if __name__ == "__main__":
    unittest.main()
