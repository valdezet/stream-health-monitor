from pathlib import Path
import sys


def main() -> None:
    root = Path(__file__).resolve().parent
    src = root / "src"

    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

    from cli import main as cli_main

    cli_main()


if __name__ == "__main__":
    main()