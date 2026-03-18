"""Application entry point."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from app.models.config import AppConfig


def setup_logging(config: AppConfig) -> None:
    """Configure application logging."""
    log_level = getattr(logging, config.logging.level.upper(), logging.INFO)

    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]

    if config.logging.file_enabled:
        log_path = Path(config.logging.file_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(str(log_path), encoding="utf-8"))

    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


def main() -> None:
    """Launch the PDF Anonymizer GUI."""
    config = AppConfig.load()
    setup_logging(config)

    from app.gui.main_window import run_gui

    run_gui(config)


def main_cli() -> None:
    """CLI entry point for batch processing."""
    import argparse

    parser = argparse.ArgumentParser(
        description="PDF Sensitive Data Anonymizer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="+", help="PDF files to process")
    parser.add_argument(
        "-o", "--output", default=None, help="Output directory"
    )
    parser.add_argument(
        "-m", "--mode",
        choices=["strict", "balanced", "conservative"],
        default="balanced",
        help="Policy mode (default: balanced)",
    )
    parser.add_argument(
        "-c", "--config", default=None, help="Config file path"
    )
    parser.add_argument(
        "--no-ocr", action="store_true", help="Disable OCR"
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="Verbose output"
    )

    args = parser.parse_args()

    config = AppConfig.load(args.config)
    config.policy_mode = args.mode
    if args.no_ocr:
        config.ocr.enabled = False
    if args.verbose:
        config.logging.level = "DEBUG"

    setup_logging(config)

    from app.services.pipeline import AnonymizationPipeline

    pipeline = AnonymizationPipeline(config)

    def progress(stage: str, file_idx: int, total: int, pct: float) -> None:
        print(f"  [{file_idx + 1}/{total}] {stage} ({pct:.0%})", end="\r")

    print(f"Processing {len(args.files)} file(s) in '{args.mode}' mode...")
    results = pipeline.process_batch(args.files, args.output, progress_callback=progress)

    print("\n" + "=" * 60)
    for r in results:
        status = "OK" if r.success else f"FAILED: {r.error}"
        print(f"  {Path(r.input_path).name}: {status}")
        if r.success:
            print(f"    Entities: {r.entities_detected} detected, {r.entities_redacted} redacted")
            print(f"    Verification: {'PASSED' if r.verification_passed else 'FAILED'}")
            print(f"    Output: {r.output_path}")

    failed = sum(1 for r in results if not r.success)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        main_cli()
    else:
        main()
