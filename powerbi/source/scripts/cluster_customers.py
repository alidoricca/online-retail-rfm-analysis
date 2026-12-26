"""K-Means check of the RFM segments.

Usage:  python cluster_customers.py <dim_customer.csv> <output folder>
Method: drop |Z| > 3 outliers, min-max scale R/F/M, compare k = 2 to 10, fit k = 5.
"""
import sys
from pathlib import Path

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score, silhouette_score

RFM = ["Recency", "Frequency", "Monetary"]
NAMES = ["Best Customers", "Good Customers", "Cooling Off", "Lapsing", "Lost"]


def fit(x, k, seed=42):
    return KMeans(n_clusters=k, n_init=10, random_state=seed).fit(x)


def main(source, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    c = pd.read_csv(source)
    if "CustomerType" in c:
        c = c[c.CustomerType == "Identified"]
    c = c.dropna(subset=RFM).reset_index(drop=True)
    z = (c[RFM] - c[RFM].mean()) / c[RFM].std(ddof=0)
    keep = c[(z.abs() <= 3).all(axis=1)].copy()
    x = (keep[RFM] - keep[RFM].min()) / (keep[RFM].max() - keep[RFM].min())
    print(f"{len(c):,} customers, {len(c) - len(keep)} outliers left out")

    rows = []
    for k in range(2, 11):
        lab = fit(x, k).labels_
        rows.append((k, silhouette_score(x, lab), davies_bouldin_score(x, lab), calinski_harabasz_score(x, lab)))
    m = pd.DataFrame(rows, columns=["k", "silhouette", "davies_bouldin", "calinski_harabasz"]).round(3)
    print(m.to_string(index=False))
    m.to_csv(out / "cluster_metrics.csv", index=False)

    keep["Label"] = fit(x, 5).labels_
    p = keep.groupby("Label")[RFM].mean()
    p["Customers"] = keep.groupby("Label").size()
    # Best = highest frequency; the rest run from most to least recent
    order = [p.Frequency.idxmax()]
    order += list(p.drop(order).sort_values("Recency").index)
    names = dict(zip(order, NAMES))
    p = p.loc[order].rename(index=names).round(1)
    p.index.name = "Cluster"
    print(p.to_string())
    p.to_csv(out / "cluster_profile.csv")
    keep["Cluster"] = keep.Label.map(names)
    xt = pd.crosstab(keep.Segment, keep.Cluster)[NAMES]
    print(xt.to_string())
    xt.to_csv(out / "cluster_by_segment.csv")
    print("agreement across 10 seeds:", min(round(adjusted_rand_score(keep.Label, fit(x, 5, s).labels_), 3) for s in range(10)))


if __name__ == "__main__":
    main(*sys.argv[1:3])
