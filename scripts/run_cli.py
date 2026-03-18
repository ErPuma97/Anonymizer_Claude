#!/usr/bin/env python3
"""CLI launch script for PDF Anonymizer."""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from app.main import main_cli

if __name__ == "__main__":
    main_cli()
