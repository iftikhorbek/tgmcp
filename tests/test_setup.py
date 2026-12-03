from __future__ import annotations

import io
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


if __name__ == "__main__":
    unittest.main()
