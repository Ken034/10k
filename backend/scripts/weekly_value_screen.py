#!/usr/bin/env python3
"""Run the weekly value screen (P/E <= 3, almost no debt) and store the results.

Yahoo and Sina reject production's egress IP, so this runs from a host where those
sources answer and writes to the shared database; the API serves the stored rows.

    python backend/scripts/weekly_value_screen.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.value_screen_service import run_screen  # noqa: E402


def main():
    summary = run_screen()
    print(f"screened at {summary['ran_at']}")
    for market in ("US", "HK", "CN"):
        print(f"{market}: {summary['band'][market]} listings under the P/E ceiling, {summary['matches'][market]} with almost no debt")
    for row in summary["results"]:
        print(
            f"  {row['ticker']:<12} {row['market']:<3} P/E {row['pe']:<6} "
            f"debt/assets {row['debt_to_assets'] * 100:>5.2f}%  {row['name'][:40]}"
        )
    return 0 if summary["results"] else 1


if __name__ == "__main__":
    sys.exit(main())
