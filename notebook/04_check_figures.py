"""Step 5: compare the results with the figures published in the README and dashboard.

Run from the notebook folder, after 01_load_data.py. Prints one line per figure and stops with an error if any differ.
"""

import sqlite3
import sys

DB_PATH = "../data/online_retail.db"

# Figure, query, published value, decimals to compare
CHECKS = [
    ("Transaction rows", "SELECT COUNT(*) FROM clean_transactions", 1038804, 0),
    ("Net revenue", "SELECT SUM(LineTotal) FROM clean_transactions", 19057173, 0),
    ("Orders", "SELECT COUNT(DISTINCT Invoice) FROM clean_transactions WHERE IsCancellation = 0", 40066, 0),
    ("Average order value",
     "SELECT SUM(LineTotal) / COUNT(DISTINCT CASE WHEN IsCancellation = 0 THEN Invoice END) FROM clean_transactions", 475.64, 2),
    ("Customers", "SELECT COUNT(*) FROM rfm_segments", 5878, 0),
    ("Repeat purchase rate, %", "SELECT 100.0 * SUM(Frequency > 1) / COUNT(*) FROM rfm_segments", 72.4, 1),
    ("Segments", "SELECT COUNT(DISTINCT Segment) FROM rfm_segments", 11, 0),
    ("Champions", "SELECT COUNT(*) FROM rfm_segments WHERE Segment = 'Champions'", 1346, 0),
    ("Champions revenue", "SELECT SUM(Monetary) FROM rfm_segments WHERE Segment = 'Champions'", 11548242, 0),
    ("Champions, % of known customers' revenue",
     "SELECT 100.0 * SUM(CASE WHEN Segment = 'Champions' THEN Monetary END) / SUM(Monetary) FROM rfm_segments", 70.4, 1),
]


def main():
    conn = sqlite3.connect(DB_PATH)
    failed = 0
    for name, query, published, decimals in CHECKS:
        value = round(conn.execute(query).fetchone()[0], decimals)
        ok = value == published
        failed += not ok
        print(f"{'OK  ' if ok else 'DIFF'} {name}: {value:,} (published {published:,})")
    conn.close()
    if failed:
        sys.exit(f"{failed} figure(s) do not match")
    print("All figures match.")


if __name__ == "__main__":
    main()
