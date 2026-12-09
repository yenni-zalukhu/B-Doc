#!/usr/bin/env python
"""Utilitas baris perintah Django untuk tugas administratif B-Doc."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def main() -> None:
    """Jalankan tugas administratif Django."""
    base_dir = Path(__file__).resolve().parent
    load_dotenv(base_dir / ".env")

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Tidak dapat mengimpor Django. Pastikan Django sudah terinstal dan "
            "virtual environment (venv) sudah diaktifkan."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
