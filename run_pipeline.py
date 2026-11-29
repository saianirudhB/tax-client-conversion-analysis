# Runs everything in order: create data, clean, analysis
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import analysis  # noqa: E402
import clean  # noqa: E402
import generate_data  # noqa: E402

if __name__ == "__main__":
    generate_data.main()
    clean.main()
    analysis.main()
