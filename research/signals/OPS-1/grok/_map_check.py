"""Day counts and the purchase map, before any price is read."""

from collections import Counter

import study


def main() -> None:
    """Print the operation account and one day's sector dates."""
    loaded = study.load_market()
    _contracts, fronts, _sessions, operations, exclusions, raw_n, purchases, covers, skips = loaded
    dev, val = study.require_day_counts(operations)
    roots = Counter(p.root for p in purchases)
    print(f"raw {raw_n} eligible {len(operations)} exclusions_so_far {len(exclusions)}")
    print(f"days {len(dev)} {len(val)} purchases {len(purchases)} covers {len(covers)}")
    print(f"future_skips {len(skips)} by_root {dict(sorted(roots.items()))}")
    day = dev[len(dev) // 2]
    sectors = study._sector_dates(day, fronts, study.load_contracts())
    rendered = {root: sectors[root].isoformat() for root in sorted(sectors)}
    print(f"sample {day.isoformat()} {rendered}")


if __name__ == "__main__":
    main()
