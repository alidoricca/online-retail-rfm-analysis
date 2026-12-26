"""Build the product, action list and what-if data files.

Usage:  python build_products_and_actions.py <online_retail_II.xlsx> <data folder>

Run build_data.py first: this script reads the customer segments it writes.
The input is the original UCI "Online Retail II" workbook, because product codes
are not in the cleaned transaction export. It gets the same cleaning, so the
totals match the rest of the dashboard.

Output: fact_products.csv, dim_product.csv, product_pairs.csv, action_list.csv, options.csv
Also adds a ProductAmount column to fact_orders.csv.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from build_data import OVERLAP_END, OVERLAP_START, YEAR_2, YEAR_2_END, quintile, segment

HALF_YEAR = pd.Timedelta(days=183)
# Past dates used to check how many customers came back without being contacted
BACKTEST_DATES = [pd.Timestamp("2011-03-09"), pd.Timestamp("2011-06-09")]
# Two very large orders that were cancelled within minutes
CANCELLED_AT_ONCE = ["581483", "C581484", "541431", "C541433"]

# The first group with a matching word wins
PRODUCT_GROUPS = [
    ("Christmas", r"CHRISTMAS|XMAS|ADVENT|REINDEER|SNOW|SANTA|NOEL|PAPER CHAIN|ANGEL"),
    ("Candles and lights", r"T-LIGHT|TLIGHT|CANDLE|LIGHT|LANTERN|LAMP|INCENSE"),
    ("Bags", r"\bBAG|BAGS|SHOPPER|PURSE|RUCKSACK|TOTE"),
    ("Baking and kitchen", r"CAKE|BAKING|JAM|KITCHEN|TIN\b|TINS|COOK|SPOON|RECIPE|APRON|OVEN|CUTLERY|POPCORN"
                           r"|PANTRY|JAR|MOULD|TEA TOWEL|BOWL|LADLE|JELLY"),
    ("Tea and tableware", r"\bTEA|MUG|CUP|PLATE|TEAPOT|NAPKIN|GLASS|JUG|COASTER|TRAY|DOILY|BOTTLE|LUNCH BOX|SNACK"),
    ("Party and paper", r"BUNTING|PARTY|WRAP|CARD|PAPER|GARLAND|BALLOON|STICKER|TISSUE|RIBBON|GIFT TAPE"),
    ("Home and decor", r"HEART|SIGN|FRAME|CLOCK|MIRROR|HOOK|CUSHION|DOORMAT|ORNAMENT|DRAWER|CABINET|KNOB|WICKER"
                       r"|METAL|WALL|HANGER|HOLDER|BASKET|BOX|QUILT|THROW|CHAIR|STOOL|SHELF|RACK|DOOR|VASE|FLOWER"
                       r"|POT|THERMOMETER"),
    ("Toys and stationery", r"DOLL|TOY|GAME|PENCIL|PEN\b|NOTEBOOK|CHILD|PLAY|DOMINOES|SKITTLES|PUZZLE|BOOK|CRAFT"
                            r"|KIT|ERASER|RABBIT|SOLDIER|JOURNAL|MAGNET"),
    ("Jewellery and accessories", r"NECKLACE|BRACELET|EARRING|RING\b|HAIR|BROOCH|UMBRELLA|PARASOL|SCARF|GLOVE"
                                  r"|BANGLE|KEY"),
]


def load(workbook):
    """Read both sheets and apply the cleaning used for the cleaned export."""
    sheets = pd.read_excel(workbook, sheet_name=None,
                           dtype={"Invoice": str, "StockCode": str, "Description": str})
    t = pd.concat(sheets.values(), ignore_index=True).rename(columns={"Customer ID": "CustomerID"})
    t["Invoice"] = t.Invoice.str.strip()
    t["Code"] = t.StockCode.str.upper().str.strip()
    # Unpriced lines, bad-debt adjustments (invoice "A...") and test products
    t = t[(t.Price > 0) & ~t.Invoice.str.startswith("A") & ~t.Code.str.startswith("TEST")]

    # 1-9 December 2010 is in both sheets: keep half the copies of each line
    window = t[(t.InvoiceDate >= OVERLAP_START) & (t.InvoiceDate < OVERLAP_END)]
    keys = ["Invoice", "StockCode", "Description", "InvoiceDate", "CustomerID", "Quantity", "Price", "Country"]
    same = window.groupby(keys, dropna=False)
    copies, position = same.Invoice.transform("size"), same.cumcount()
    t = t.drop(window.index[position >= copies // 2])

    t["Amount"] = t.Quantity * t.Price
    t["IsReturn"] = t.Invoice.str.startswith("C")
    t["Day"] = t.InvoiceDate.dt.normalize()
    return t


def tidy(name):
    name = re.sub(r"\s+", " ", name.replace(" ,", ",").rstrip(". ")).capitalize()
    return name.replace("union flag", "Union Flag")


def product_group(name):
    return next((g for g, words in PRODUCT_GROUPS if re.search(words, name.upper())), "Other")


def build_products(t, customers):
    """Monthly sales and returns by product. Postage, fees and manual entries are left out."""
    p = t[t.Code.str.match(r"\d{5}") & ~t.Invoice.isin(CANCELLED_AT_ONCE)].copy()
    names = (p[~p.IsReturn].groupby(["Code", "Description"]).size().reset_index(name="n")
             .sort_values("n").drop_duplicates("Code", keep="last").set_index("Code").Description.str.strip())
    dim = pd.DataFrame({"ProductCode": sorted(p.Code.unique())})
    dim["Product"] = dim.ProductCode.map(names).fillna("Unnamed product").map(tidy)
    # Some codes share a name, so the code is added to keep each product separate
    shared = dim.Product.duplicated(keep=False)
    dim.loc[shared, "Product"] += " (" + dim.ProductCode + ")"
    dim["ProductGroup"] = dim.ProductCode.map(names).fillna("").map(product_group)

    p["ProductGroup"] = p.Code.map(dim.set_index("ProductCode").ProductGroup)
    p["CustomerGroup"] = p.CustomerID.map(customers.SegmentGroup).fillna("Guest checkout")
    p["Champion"] = p.CustomerID.map(customers.Segment).eq("Champions").astype(int)
    p["SalesMonth"] = p.Day.dt.to_period("M").dt.to_timestamp()
    p["Sales"] = p.Amount.where(~p.IsReturn, 0)
    p["Returned"] = -p.Amount.where(p.IsReturn, 0)
    fact = p.rename(columns={"Code": "ProductCode"}).groupby(
        ["ProductCode", "SalesMonth", "CustomerGroup", "Champion"], as_index=False)[["Sales", "Returned"]].sum()
    fact[["Sales", "Returned"]] = fact[["Sales", "Returned"]].round(2)
    return p, names, dim, fact


def add_product_amount(orders, p):
    """Value of the products on each invoice, so return rates can leave out fees and postage."""
    orders["ProductAmount"] = orders.Invoice.map(p.groupby("Invoice").Amount.sum()).fillna(0).round(2)
    return orders


def build_pairs(p, names, top=200, min_orders=400, keep=8):
    """Products most often bought in the same order, ranked by lift."""
    sales = p[~p.IsReturn]
    best = sales.groupby("Code").Amount.sum().nlargest(top).index
    basket = sales[sales.Code.isin(best)][["Invoice", "Code"]].drop_duplicates()
    m = pd.crosstab(basket.Invoice, basket.Code).astype("int32")
    together, codes, orders = m.T.to_numpy() @ m.to_numpy(), list(m.columns), sales.Invoice.nunique()
    found = [(together[i, j] * orders / together[i, i] / together[j, j], i, j)
             for i in range(len(codes)) for j in range(i + 1, len(codes)) if together[i, j] >= min_orders]
    seen, rows = set(), []
    for _, i, j in sorted(found, reverse=True):
        if together[j, j] < together[i, i]:
            i, j = j, i
        # One pair per product family, or a single teacup range would fill the table
        family = frozenset(names[codes[i]].split()) & frozenset(names[codes[j]].split())
        if family in seen:
            continue
        seen.add(family)
        rows.append((tidy(names[codes[i]]), tidy(names[codes[j]]), together[i, j],
                     round(together[i, j] / together[i, i], 4)))
        if len(rows) == keep:
            break
    return pd.DataFrame(rows, columns=["FirstProduct", "AlsoBought", "OrdersTogether", "ShareTogether"])


def typical_gap(first, last, orders):
    """Average days between orders, never below a week."""
    return ((last - first).dt.days / (orders - 1).clip(lower=1)).clip(lower=7)


def backtest(known, orders):
    """Score customers as of past dates, then see who bought in the next six months."""
    results = []
    for cut in BACKTEST_DATES:
        c = orders[orders.Day <= cut].groupby("CustomerID").agg(
            First=("Day", "min"), Last=("Day", "max"), Frequency=("Invoice", "nunique"))
        c["Monetary"] = known[known.Day <= cut].groupby("CustomerID").Amount.sum()
        c["Recency"] = (cut - c.Last).dt.days
        c["Segment"] = [segment(*s) for s in zip(
            quintile(c, ["Recency", "Monetary"], [False, True]),
            quintile(c, ["Frequency", "Monetary"]), quintile(c, ["Monetary"]))]
        after = orders[(orders.Day > cut) & (orders.Day <= cut + HALF_YEAR)].groupby("CustomerID").Amount.sum()
        c["Back"], c["SpentAfter"] = c.index.isin(after.index), after
        c["Overdue"] = c.Recency / typical_gap(c.First, c.Last, c.Frequency)
        results.append(c.assign(Cut=cut))
    r = pd.concat(results)
    core = r.Segment.isin(["Champions", "Loyal Customers"]) & (r.Frequency >= 3)
    recent = r.Recency <= 365
    rate = lambda who: r[who].groupby("Cut").Back.mean().mean()
    rates = {
        "Cannot Lose Them": rate((r.Segment == "Cannot Lose Them") & recent),
        "At Risk": rate((r.Segment == "At Risk") & recent),
        "Check in": rate(core & (r.Overdue > 2)),
        "Second order": rate((r.Frequency == 1) & (r.Recency <= 90)),
        "All Cannot Lose Them": rate(r.Segment == "Cannot Lose Them"),
    }
    spent = sorted(r[r.Segment == "Cannot Lose Them"].groupby("Cut").SpentAfter.mean())
    return rates, spent


def build_actions(known, orders, customers, rates, p):
    """Rank customers by spend at risk: usual six-month spend x chance they won't return alone."""
    end = known.Day.max()
    c = orders.groupby("CustomerID").agg(First=("Day", "min"), Last=("Day", "max"),
                                         Orders=("Invoice", "nunique"), LastAmount=("Amount", "last"))
    c["Segment"] = customers.Segment
    c["DaysSince"] = (end - c.Last).dt.days
    c["Gap"] = typical_gap(c.First, c.Last, c.Orders)

    # Usual six months: half of the last active year, or the total for shorter histories
    last_year = (known[known.Day > known.CustomerID.map(c.Last) - pd.Timedelta(days=365)]
                 .groupby("CustomerID").Amount.sum())
    short = (c.Last - c.First).dt.days < 183
    c["Usual"] = last_year.where(short, last_year / 2).clip(lower=0)

    core = c.Segment.isin(["Champions", "Loyal Customers"])
    c["Action"] = np.select(
        [(c.Orders == 1) & (c.DaysSince <= 90),
         core & (c.Orders >= 3) & (c.DaysSince / c.Gap > 2) & (c.DaysSince >= 14),
         c.Segment.isin(["Cannot Lose Them", "At Risk"]) & (c.DaysSince <= 365)],
        ["Second order", "Check in", "Win back"], "")
    c = c[c.Action != ""].copy()
    second = c.Action == "Second order"
    c.loc[second, "Usual"] = c.LastAmount
    c["ReturnChance"] = c.Action.where(c.Action != "Win back", c.Segment).map(rates)
    c["SpendAtRisk"] = c.Usual * (1 - c.ReturnChance)
    c = c[c.SpendAtRisk > 0].sort_values("SpendAtRisk", ascending=False)

    favourite = (p[~p.IsReturn & p.CustomerID.notna()].groupby(["CustomerID", "ProductGroup"]).Amount.sum()
                 .reset_index().sort_values("Amount").drop_duplicates("CustomerID", keep="last")
                 .set_index("CustomerID").ProductGroup)
    gap = c.Gap.round().astype(int)
    usual = np.where(gap <= 7, "at least weekly", "every " + gap.astype(str) + " days")
    why = np.where(c.Action == "Second order", "First order " + c.DaysSince.astype(str) + " days ago",
                   "Quiet for " + c.DaysSince.astype(str) + " days"
                   + np.where(c.Orders > 1, ", usually buys " + pd.Series(usual, index=c.index), ""))
    return pd.DataFrame({
        "Rank": range(1, len(c) + 1), "CustomerKey": c.index.astype(int), "Customer": c.index.astype(int),
        "Action": c.Action, "Why": why, "MostlyBuys": favourite.reindex(c.index).fillna("Other"),
        "UsualSixMonths": c.Usual.round(2), "ReturnChance": c.ReturnChance.round(4),
        "SpendAtRisk": c.SpendAtRisk.round(2)})


def build_options(known, orders, customers, rates, spent):
    """The four what-if options: how many customers or pounds, and a low and high value for each."""
    first = orders.groupby("CustomerID").Day.min()
    new = int(((first >= YEAR_2) & (first < YEAR_2_END)).sum())
    second = orders[orders.groupby("CustomerID").cumcount() == 1].Amount

    in_year = lambda x, a, b: x[(x.Day >= a) & (x.Day < b)]
    y1 = in_year(known, pd.Timestamp("2009-12-01"), YEAR_2).groupby("CustomerID").Amount.sum()
    y2 = in_year(known, YEAR_2, YEAR_2_END).groupby("CustomerID").Amount.sum()
    buyers_1 = in_year(orders, pd.Timestamp("2009-12-01"), YEAR_2).CustomerID.unique()
    buyers_2 = in_year(orders, YEAR_2, YEAR_2_END).CustomerID.unique()
    top_1 = y1[y1.index.isin(buyers_1)].nlargest(int(len(buyers_1) * .2))
    top_2 = y2[y2.index.isin(buyers_2)].nlargest(int(len(buyers_2) * .2))
    stopped = top_1[~top_1.index.isin(buyers_2)].sum() / top_1.sum()
    fell = 1 - y2.reindex(top_1.index).fillna(0).sum() / top_1.sum()

    cohort = first[(first >= "2010-06-01") & (first < YEAR_2)]
    k = known[known.CustomerID.isin(cohort.index)]
    year_one = k[k.Day < k.CustomerID.map(cohort) + pd.Timedelta(days=365)].groupby("CustomerID").Amount.sum()

    quiet = int((customers.Segment == "Cannot Lose Them").sum())
    back = rates["All Cannot Lose Them"]
    gbp = lambda v: f"£{v:,.0f}"
    rows = [
        (1, "First-month retention", "getting earlier second orders", new, second.median(), second.mean(),
         f"{new:,} new customers a year. One extra order each, worth {gbp(second.median())} (median) to "
         f"{gbp(second.mean())} (average)."),
        (2, "Keep top customers spending", "keeping top customers", top_2.sum(), stopped, fell,
         f"The top {len(top_2):,} customers spent £{top_2.sum() / 1e6:.2f}M. Usual yearly drop: {stopped:.1%} (only those "
         f"who stop) to {fell:.1%} (all)."),
        (3, "Win back quiet big spenders", "winning back quiet customers", quiet * (1 - back), spent[0], spent[-1],
         f"{quiet} Cannot Lose Them customers, less the {back:.0%} who return anyway. Spend: "
         f"{gbp(spent[0])} to {gbp(spent[-1])}."),
        (4, "Bring in more new customers", "finding new customers", new, year_one.median(), year_one.mean(),
         f"{new:,} new customers a year. First-year spend: {gbp(year_one.median())} (median) to "
         f"{gbp(year_one.mean())} (average)."),
    ]
    columns = ["OptionOrder", "Option", "Phrase", "Base", "LowValue", "HighValue", "Assumption"]
    return pd.DataFrame(rows, columns=columns).round(4)


def main(workbook, data):
    data = Path(data)
    customers = pd.read_csv(data / "dim_customer.csv").set_index("CustomerKey")
    t = load(workbook)
    print(f"{len(t):,} lines, net revenue £{t.Amount.sum():,.2f}")

    known = t[t.CustomerID.notna()]
    orders = (known[~known.IsReturn].groupby(["CustomerID", "Invoice"])
              .agg(Day=("Day", "min"), Amount=("Amount", "sum"))
              .reset_index().sort_values(["CustomerID", "Day", "Invoice"]))

    p, names, dim, fact = build_products(t, customers)
    rates, spent = backtest(known, orders)
    invoices = pd.read_csv(data / "fact_orders.csv", dtype={"Invoice": str})
    files = {
        "fact_orders": add_product_amount(invoices, p),
        "dim_product": dim, "fact_products": fact, "product_pairs": build_pairs(p, names),
        "action_list": build_actions(known, orders, customers, rates, p),
        "options": build_options(known, orders, customers, rates, spent),
    }
    for name, frame in files.items():
        frame.to_csv(data / f"{name}.csv", index=False, encoding="utf-8", date_format="%Y-%m-%d")
        print(f"{name}.csv: {len(frame):,} rows")
    print("Share who came back without contact:", {k: round(float(v), 3) for k, v in rates.items()})


if __name__ == "__main__":
    main(*sys.argv[1:3])
