"""Phase A terminal smoke script: fetch and print real Adzuna postings."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.tools.adzuna import AdzunaAPIError, AdzunaConfigError, search_jobs


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test Adzuna search_jobs tool.")
    parser.add_argument("--what", default="Data Analyst", help="Role or keywords.")
    parser.add_argument("--where", default="Bangalore", help="City, state, or country.")
    parser.add_argument("--country", default=None, help="Optional country code (in, us, gb).")
    parser.add_argument("--days", type=int, default=30, help="Max days old.")
    parser.add_argument("--limit", type=int, default=5, help="Results per page (max 50).")
    args = parser.parse_args()

    try:
        result = search_jobs.invoke(
            {
                "what": args.what,
                "where": args.where,
                "country": args.country,
                "max_days_old": args.days,
                "results_per_page": args.limit,
            }
        )
    except (AdzunaConfigError, AdzunaAPIError) as exc:
        print(f"[Adzuna Error] {exc}", file=sys.stderr)
        return 1

    print(
        f"Source: {result['source']} | Country: {result['country']} | "
        f"Total matches: {result['total_matching_count']} | "
        f"Returned: {result['returned_count']} | Cached: {result['from_cache']}"
    )
    print("-" * 72)
    for idx, job in enumerate(result["postings"], start=1):
        sal = (
            f"{job['currency']} {job['salary_min']} - {job['salary_max']} "
            f"(predicted={job['salary_is_predicted']})"
            if job["salary_min"] is not None or job["salary_max"] is not None
            else "No salary disclosed"
        )
        print(f"{idx}. [{job['id']}] {job['title']} — {job['company']} ({job['location']})")
        print(f"   Pay: {sal}")
        print(f"   Snippet: {job['description'][:140]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
