"""
main.py — CLI entry point for BTD6 Voice Commander.

Usage:
  python main.py [--config CONFIG] [--log-level LEVEL]
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys

from orchestrator import Orchestrator


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="BTD6 Voice Commander — voice control for Bloons TD 6 on macOS"
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Path to config.yaml (default: config.yaml)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity (default: INFO)",
    )
    return parser.parse_args()


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("logs/voice_commander.log", encoding="utf-8"),
        ],
    )


def main() -> None:
    args = parse_args()
    setup_logging(args.log_level)

    logger = logging.getLogger("main")
    logger.info("BTD6 Voice Commander starting up...")

    orchestrator = Orchestrator(config_path=args.config)

    # Graceful shutdown on Ctrl+C or SIGTERM.
    # Don't sys.exit() here — let run_mainloop() return naturally so Tk cleans up.
    def shutdown(signum, frame):  # type: ignore[no-untyped-def]
        logger.info("Shutdown signal received.")
        orchestrator.stop()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    orchestrator.start()
    orchestrator.run_mainloop()  # blocks on main thread (macOS NSWindow requirement)
    sys.exit(0)


if __name__ == "__main__":
    main()
