"""Module-safe entrypoint for the optional pinned cfn-lint application."""
from importlib import import_module
from typing import Callable, cast


def main() -> None:
    """Load cfn-lint only in scanner environments where it is installed."""
    runner = import_module("cfnlint.runner")
    cast(Callable[[], None], runner.main)()


if __name__ == '__main__':
    main()
