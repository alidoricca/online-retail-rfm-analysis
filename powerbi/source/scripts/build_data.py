"""Rebuild the dashboard's data files from the cleaned transaction export.

Usage:  python build_data.py <transaction_detail.csv> <output folder>

Input columns: Invoice, InvoiceDate, CustomerID, Quantity, Price, Country
Output:        dim_date.csv, dim_customer.csv, fact_orders.csv, fact_customer_month.csv

Corrections made to the first version of the analysis
1. UCI "Online Retail II" ships as two sheets that both contain 1-9 Dec 2010, so
   every line in that window appears twice. One copy is removed.
2. Invoices starting with "C" are cancellations. They still reduce revenue, but
   they no longer count as orders, purchases or repeat visits.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OVERLAP_START, OVERLAP_END = pd.Timestamp("2010-12-01"), pd.Timestamp("2010-12-10")
YEAR_2, YEAR_2_END = pd.Timestamp("2010-12-01"), pd.Timestamp("2011-12-01")
LAST_FULL_MONTH = pd.Period("2011-11", "M")   # December 2011 stops on the 9th

GROUPS = {
    "Champions": "Core", "Loyal Customers": "Core",
    "Potential Loyalist": "Growing", "New Customers": "Growing",
    "Promising": "Growing", "Needs Attention": "Growing",
    "Cannot Lose Them": "At risk", "At Risk": "At risk", "About to Sleep": "At risk",
    "Hibernating": "Lapsed", "Lost": "Lapsed",
}


def drop_sheet_overlap(t):
    """Keep half the copies of each identical line inside the overlap window."""
    window = (t.InvoiceDate >= OVERLAP_START) & (t.InvoiceDate < OVERLAP_END)
    keys = ["Invoice", "InvoiceDate", "CustomerID", "Quantity", "Price", "Country"]
    w = t[window]
    copies = w.groupby(keys, dropna=False)["Invoice"].transform("size")
    if (copies % 2).any():
        print("Overlap already removed, nothing to drop")
        return t
    position = w.groupby(keys, dropna=False).cumcount()
    return t.drop(w.index[position >= copies // 2])


def quintile(frame, by, ascending=True):
    """NTILE(5) with a fixed tie-break, so scores are the same on every run."""
    order = frame.sort_values(by, ascending=ascending, kind="stable").index
    n, extra = divmod(len(frame), 5)
    scores = np.repeat(np.arange(1, 6), [n + (i < extra) for i in range(5)])
    return pd.Series(scores, index=order).reindex(frame.index)


def segment(r, f, m):
    if r <= 2:
        if f == 1 or (r == 1 and f == 2):
            return "Lost" if m <= 2 else "Hibernating"
        if f >= 4:
            return "At Risk" if m <= 3 else "Cannot Lose Them"
        return "At Risk" if r == 1 else "About to Sleep"
    if r == 3:
        if f <= 2:
            return "Promising" if m <= 2 else "Needs Attention"
        return "Needs Attention" if m <= 2 else "Loyal Customers"
    if f == 1:
        return "New Customers"
    if f == 2 or m <= 2:
        return "Potential Loyalist"
    return "Champions" if f >= 4 and m >= 4 else "Loyal Customers"


def main(source, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    t = pd.read_csv(source, dtype={"Invoice": str}, parse_dates=["InvoiceDate"])
    t["InvoiceDate"] = t.InvoiceDate.dt.round("s")
    rows = len(t)
    t = drop_sheet_overlap(t)
    print(f"{rows:,} rows in, {rows - len(t):,} overlap copies removed")

    t["Amount"] = t.Quantity * t.Price
    t["IsReturn"] = t.Invoice.str.startswith("C").astype(int)

    # Guests get one key per country so every order still joins to the customer table
    countries = sorted(t.Country.unique())
    guest_key = {c: -(i + 1) for i, c in enumerate(countries)}
    guest = t.CustomerID.isna()
    t["CustomerKey"] = t.CustomerID.where(~guest, t.Country.map(guest_key)).astype(int)

    orders = (t.groupby(["Invoice", "CustomerKey"], as_index=False)
                .agg(OrderDate=("InvoiceDate", "min"), IsReturn=("IsReturn", "max"),
                     Amount=("Amount", "sum")))
    orders["OrderDate"] = orders.OrderDate.dt.normalize()
    orders["Amount"] = orders.Amount.round(2)

    known = orders[orders.CustomerKey > 0]
    bought = known[known.IsReturn == 0]
    end = t.InvoiceDate.max().normalize()

    # RFM: only customers with at least one real purchase
    c = bought.groupby("CustomerKey").agg(
        First=("OrderDate", "min"), Last=("OrderDate", "max"), Frequency=("Invoice", "nunique"))
    c["Recency"] = (end - c.Last).dt.days
    c["Monetary"] = known.groupby("CustomerKey").Amount.sum().round(2)
    c["Country"] = (t[t.CustomerKey > 0].groupby(["CustomerKey", "Country"]).size()
                    .reset_index(name="n").sort_values(["n", "Country"], ascending=[False, True])
                    .drop_duplicates("CustomerKey").set_index("CustomerKey").Country)
    c = c.sort_index()
    c["R_Score"] = quintile(c, ["Recency", "Monetary"], ascending=[False, True])
    c["F_Score"] = quintile(c, ["Frequency", "Monetary"])
    c["M_Score"] = quintile(c, ["Monetary"])
    c["Segment"] = [segment(*s) for s in zip(c.R_Score, c.F_Score, c.M_Score)]
    c["SegmentGroup"] = c.Segment.map(GROUPS)
    c["CustomerType"] = "Identified"

    # How each customer moved between the two full trading years
    in_1 = c.index.isin(bought[bought.OrderDate < YEAR_2].CustomerKey)
    in_2 = c.index.isin(bought[(bought.OrderDate >= YEAR_2) & (bought.OrderDate < YEAR_2_END)].CustomerKey)
    c["YearStatus"] = np.select([in_1 & ~in_2, in_1 & in_2, ~in_1 & in_2],
                                ["Stopped", "Stayed", "New"], "Other")

    returns_only = sorted(set(known.CustomerKey) - set(c.index))
    extra = pd.DataFrame({"Country": t[t.CustomerKey.isin(returns_only)]
                          .drop_duplicates("CustomerKey").set_index("CustomerKey").Country})
    extra[["Segment", "SegmentGroup", "CustomerType"]] = ["Returns only"] * 3
    guests = pd.DataFrame({"Country": countries}, index=[guest_key[x] for x in countries])
    guests[["Segment", "SegmentGroup", "CustomerType"]] = ["Guest checkout"] * 3
    customers = pd.concat([c, extra, guests])
    customers["YearStatus"] = customers.YearStatus.fillna("Other")
    customers.index.name = "CustomerKey"
    customers["CohortMonth"] = customers.First.dt.to_period("M").dt.to_timestamp()
    cols = ["Country", "CustomerType", "SegmentGroup", "Segment", "CohortMonth", "Recency",
            "Frequency", "Monetary", "R_Score", "F_Score", "M_Score", "YearStatus"]
    for col in ["Recency", "Frequency", "R_Score", "F_Score", "M_Score"]:
        customers[col] = customers[col].astype("Int64")
    customers[cols].sort_index().to_csv(out / "dim_customer.csv", date_format="%Y-%m-%d")

    orders[["Invoice", "OrderDate", "CustomerKey", "IsReturn", "Amount"]].to_csv(
        out / "fact_orders.csv", index=False, date_format="%Y-%m-%d")

    # One row per customer per month we could observe: did they buy? (1/0)
    b = bought.assign(m=bought.OrderDate.dt.to_period("M"))
    active = set(zip(b.CustomerKey, b.m.dt.year * 12 + b.m.dt.month))
    last = LAST_FULL_MONTH.year * 12 + LAST_FULL_MONTH.month
    rows = []
    for key, first in c.First.items():
        base = first.year * 12 + first.month
        for n in range(last - base + 1):
            rows.append((key, first.strftime("%Y-%m-01"), n, int((key, base + n) in active)))
    pd.DataFrame(rows, columns=["CustomerKey", "CohortMonth", "MonthNumber", "Active"]).to_csv(
        out / "fact_customer_month.csv", index=False)

    d = pd.DataFrame({"Date": pd.date_range("2009-12-01", "2011-12-31")})
    d["MonthStart"] = d.Date.dt.to_period("M").dt.to_timestamp()
    d["MonthName"] = d.Date.dt.strftime("%b")
    d["TradingMonth"] = d.Date.dt.month % 12 + 1            # December = 1 ... November = 12
    idx = (d.Date.dt.year - 2009) * 12 + d.Date.dt.month - 12
    d["TradingYear"] = (idx // 12).map({0: "Dec 2009 - Nov 2010", 1: "Dec 2010 - Nov 2011",
                                        2: "Dec 2011 (9 days)"})
    d.to_csv(out / "dim_date.csv", index=False, date_format="%Y-%m-%d")
    print(f"{len(orders):,} orders, {len(c):,} customers with a purchase")


if __name__ == "__main__":
    main(*sys.argv[1:3])
