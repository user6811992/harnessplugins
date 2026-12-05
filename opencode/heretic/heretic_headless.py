"""Run Heretic non-interactively by stubbing questionary prompts.

On Windows, questionary builds a Win32 console object even when the answer is
already supplied in settings. In a detached background process that raises
NoConsoleScreenBufferError. Stubbing the prompt factories prevents the console
object from being created; if Heretic actually needs an answer, it fails with a
clear error instead of hanging.
"""

from __future__ import annotations

import sys

import questionary


class NoPrompt:
    def __init__(self, name: str) -> None:
        self.name = name

    def ask(self):
        raise RuntimeError(
            f"Heretic requested an interactive prompt ({self.name}) but this run is headless. "
            "Set the corresponding setting (model_action, save_directory, export_strategy, "
            "trial_index, checkpoint_action, ...) before starting."
        )

    def unsafe_ask(self):
        return self.ask()


def _stub(name: str):
    def factory(*_args, **_kwargs):
        return NoPrompt(name)

    return factory


for _name in ("select", "text", "path", "password", "checkbox", "confirm"):
    setattr(questionary, _name, _stub(_name))


def main() -> None:
    from heretic.main import main as heretic_main

    sys.argv[0] = "heretic"
    heretic_main()


if __name__ == "__main__":
    main()
