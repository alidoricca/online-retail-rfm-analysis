# Online Retail Customer Analytics: RFM Segmentation, Clustering & Retention Analysis

**A data analyst portfolio project | Tools: SQL (SQLite), Python (pandas, scikit-learn), Power BI**

[![Watch the 63-second video tour](images/video-poster.jpg)](video/retail-dashboard-video.mp4)
*Select the picture for a 63-second video of the main findings.*

**Open the report:** download [RetailDashboard.pbix](powerbi/RetailDashboard.pbix) and open it in Power BI Desktop, which is free and needs no sign-in.

| Folder | What is inside |
|---|---|
| [`powerbi/`](powerbi) | The finished report, and its [source files](powerbi/source/START-HERE.md) |
| [`sql/`](sql) | Data checks, cleaning rules, RFM scores and segments |
| [`notebook/`](notebook) | Data loading, clustering, cohort retention and a check of the published figures |
| [`output/`](output) | Results exported by the notebooks |
| [`video/`](video) | The video tour |

To rerun the analysis from the raw data, follow [HOW-TO-RUN.md](HOW-TO-RUN.md).

---

## Executive Summary

Analysis of 1.04M cleaned transaction lines from a UK online retailer (5,878 customers, Dec 2009–Dec 2011) found that **22.9% of customers ("Champions") generate 70.4% of identified-customer revenue** (61% of all revenue, including guest checkouts) — at ~42x the average value of a "Lost" customer. K-Means clustering on the same three measures also set apart a small, very active, high-value group, and suggested that RFM's 11 labels overstate the differences among mid-value customers: one cluster holds customers with six different RFM labels. Cohort analysis showed only 21% of new customers buy again in the month after their first purchase, despite 72.4% eventually repeat-purchasing — pointing to a specific retention gap right after the first order. Revenue was flat between the two full trading years (+0.3%). These findings translate into the recommendations below.

---

## 1. Business Question

Online retailers generate enormous volumes of transactional data, but raw transactions alone don't tell a business who its most valuable customers are, whether it's retaining them, or where revenue is concentrated. This project analyzes two years of transaction data (Dec 2009–Dec 2011) from a UK-based online retailer to answer three questions:

1. **Who are our most valuable customers, and how much of our revenue do they represent?**
2. **How well do we retain customers over time, and does retention change across acquisition cohorts?**
3. **Does traditional RFM segmentation actually capture meaningful, distinct customer groups — or does it create artificial distinctions?**

---

## 2. Data & Cleaning

**Source:** UCI "Online Retail II" dataset — 1,067,371 raw transaction line items across two sheets (2009–2010, 2010–2011).

Before any analysis, the raw data was profiled and cleaned in SQL. Several categories of non-sale rows were identified and excluded, each verified with targeted queries rather than assumed:

| Issue found | Rows | Action |
|---|---|---|
| Bad debt write-offs (Invoice prefix "A", accounting entries) | 6 | Excluded — not customer transactions |
| Internal stock adjustments (negative quantity, non-cancellation invoice, £0 price — e.g. "damaged", "lost") | 3,457 | Excluded — not customer transactions |
| Test data (product codes TEST001 and TEST002, or "test" in the description) | 19 | Excluded |
| Other zero-price rows (mostly stock notes and blank descriptions; only 69 have a Customer ID) | 2,740 | Excluded from revenue analysis |
| Cancellations (Invoice prefix "C") | 19,494 | **Retained** as negative revenue, but not counted as orders or purchases |
| Sheet overlap (1–9 Dec 2010 appears in both source sheets, so every line is doubled) | 22,345 | One copy removed — it had inflated revenue by £377,488 |
| Guest checkouts (no Customer ID) | 243,007 (~22.8%) | Excluded from customer-level analysis (RFM, cohorts); retained for total revenue figures |

Row counts for all issues except the sheet overlap are from the raw data, before that overlap was removed.

This left **1,038,804 clean transaction rows** and **5,878 identified customers with at least one purchase** as the foundation for all downstream analysis. A further 61 customers only have cancellations in this window, so they are left out of customer counts.

**How the overlap was found:** all 970 invoices dated 1–9 December 2010 had every line repeated an even number of times. With product codes included, that is true of only about 2% of lines on other days.

---

## 3. RFM Segmentation

### Methodology

Each customer was scored on three dimensions, calculated relative to the dataset's final transaction date (2011-12-09):
- **Recency** — days since last purchase
- **Frequency** — number of distinct purchase orders (cancellations are not counted)
- **Monetary** — net total spend (returns/cancellations netted in, not excluded — a customer who orders heavily and returns most of it is not, in fact, a high-value customer)

Each dimension was scored 1–5 using **quintile-based ranking** (the equivalent of `NTILE(5)` in SQL, with ties broken by spend and then customer ID, so scores are reproducible) rather than fixed dollar/day thresholds. This decision was evidence-based: a widely-referenced RFM scoring table (Christy et al., 2021, citing thresholds in USD) was tested against this dataset and rejected, because this dataset's Monetary values range from -£10,954 to £570,381 — several orders of magnitude wider than the reference table's £3,000–£12,000 range, and in a different currency. Applying those fixed thresholds would have placed nearly all customers into a single score bucket. Quintile scoring adapts to the actual distribution of the data and avoids this failure mode.

Combined R/F/M scores were mapped to an 11-segment framework matching common industry convention (Champions, Loyal Customers, At Risk, Lost, etc.), then rolled up into four groups: Core, Growing, At risk and Lapsed.

### Check: does the segmentation mean anything?

Rather than assume the quintile-based segments were meaningful, they were compared with revenue:

| Segment | % of Customers | Revenue (share of identified-customer revenue) | Avg Revenue/Customer |
|---|---|---|---|
| **Champions** | 22.9% | **£11,548,242** (70.4%) | £8,580 |
| Loyal Customers | 19.8% | £2,482,856 (15.1%) | £2,135 |
| ... (8 other segments) | 38.2% | £2,146,993 (13.1%) | varies |
| **Lost** | 19.1% | £226,425 (1.4%) | £202 |

Champions — 22.9% of customers — generate **70.4% of identified-customer revenue**, at an average value **~42x** that of the Lost segment. Revenue in this customer base is highly concentrated. One caveat: spend is one of the three scoring inputs, so some concentration in the top segment is built in. A check that avoids this: the top 23% of customers by year 1 spend alone also made 76% of what year 1 customers spent in year 2.

![Revenue by segment](images/revenue_by_segment.png)
*Share of revenue and share of customers by RFM segment. Champions dominate revenue contribution despite being under a quarter of the customer base.*

---

## 4. Clustering: Comparing RFM With a Second Method

RFM's quintile scoring is inherently *relative* — a score of 5 means "top 20% of this dataset," not "genuinely high value by any absolute standard." To test whether RFM's 11 labels reflect real, distinct customer behavior, **K-Means clustering** was applied to the same R/F/M data (following the methodology in Christy et al., 2021, "RFM ranking – An effective approach to customer segmentation").

Because it uses the same three inputs, this compares two ways of grouping customers. It is not independent proof that the segments are right.

**Process:**
1. **Outlier handling:** 70 customers (1.19%) were flagged via Z-score (|Z| > 3) as extreme outliers — mostly high-volume, wholesale-style buyers (one customer alone: 145 orders, £570,381 spent). These were excluded from clustering only (K-Means is sensitive to extreme values) but retained in all other analysis, since they represent real, valuable customers.
2. **Normalization:** Recency, Frequency, and Monetary were min-max scaled to a 0–1 range, preventing Monetary's larger numeric scale from dominating distance calculations.
3. **Choosing k:** Multiple validity metrics were tested (silhouette score, Davies-Bouldin index, Calinski-Harabasz index) across k=2 through k=10. The metrics did not agree: silhouette and Davies-Bouldin favored 2 clusters, while Calinski-Harabasz favored 6. **k=5 was selected as a judgment call, not because a metric picked it.** It scores reasonably on all three (silhouette 0.503, Davies-Bouldin 0.643) and separates two stages of customer lapse, which is useful for deciding who to contact. k=4 is a close alternative, with a higher silhouette (0.546) and almost the same Davies-Bouldin (0.644). The k=5 result is stable: ten different random starts gave nearly identical clusters (adjusted Rand index 0.99 or higher).

**Resulting clusters:**

| Cluster | Recency (avg) | Frequency (avg) | Monetary (avg) | Interpretation |
|---|---|---|---|---|
| Best Customers (472) | 28.0 days | 22.6 orders | £9,444 | Highly active, high-value |
| Good Customers (2,651) | 41.9 days | 5.1 orders | £1,809 | Engaged, moderate value |
| Cooling Off (950) | 216.0 days | 3.2 orders | £1,025 | Early-stage lapse |
| Lapsing (1,101) | 413.1 days | 2.5 orders | £727 | Late-stage lapse |
| Lost (634) | 622.1 days | 1.5 orders | £490 | Inactive |

### Key finding: RFM's granularity may overstate real distinctions

Cross-tabulating clusters against RFM segments revealed agreement at the extremes: 466 of the 472 "Best Customers" are Champions or Loyal Customers, and 619 of the 634 in the "Lost" cluster are Lost, At Risk or Hibernating. **However, the "Good Customers" cluster — found by an unsupervised method with no prior labels — absorbed customers from six separate RFM labels** (Champions, Loyal Customers, Potential Loyalist, Promising, New Customers, Needs Attention), suggesting these categories are not as behaviorally distinct as their separate names imply. It also holds 867 of the 1,346 Champions, so the Champions label covers both a small, very active group and a larger group that behaves like ordinary good customers.

**Implication:** RFM's 11-label framework is a useful, industry-standard communication tool, but the behavior in this data separates into fewer groups than 11: cluster separation (silhouette) falls steadily as k rises from 2 to 10, and this analysis settles on five. This is a genuine methodological insight, not a criticism of RFM as a concept — it shows the value of comparing a relative scoring method with a second technique before treating its labels as ground truth.

---

## 5. Cohort Retention Analysis

Monthly acquisition cohorts were tracked to measure how many customers from each cohort returned in subsequent months.

**Key metrics:**
- **Month-1 retention: 21.0%** — roughly 1 in 5 new customers buy again in the month after their first purchase month (December 2009 cohort excluded, for the reason below).
- **Overall repeat purchase rate: 72.4%** (4,255 of 5,878 customers made more than one purchase across the full ~2-year period) — indicating strong *eventual* loyalty even where immediate return rates are more modest.
- Retention curves were broadly consistent across cohorts (from month 4 on, most monthly readings fall between about 10% and 25%). Almost all of the drop happens in the first month. There is no sign of early retention worsening: Month-1 retention for January–October cohorts was 20.4% in 2010 and 24.0% in 2011.
- **One notable limitation:** the December 2009 cohort (the dataset's first month) showed unusually high long-term retention (still 26–41% active 20+ months later) — likely because this "cohort" includes pre-existing customers whose earlier purchase history predates the dataset, artificially inflating its apparent loyalty. This cohort's figures should be treated as an artifact of the data window, not a genuine trend.

![Cohort retention heatmap](images/cohort_heatmap_dashboard.png)
*Monthly cohort retention (%). Darker cells indicate higher retention. The Dec 2009 cohort's persistently elevated retention (top row) reflects the left-censoring artifact described above.*

---

## 6. Dashboard

An interactive Power BI report was built to communicate these findings. It has seven pages:

- **Summary:** the main finding, a recommendation, headline KPIs and monthly revenue for two trading years. Year 2 revenue is flat because existing customers spent £1.54M less while new customers added £1.39M.
- **Customers:** revenue and customer share by RFM segment.
- **Retention:** the retention curve and cohort heatmap.
- **Products:** what sells, what is returned and what is bought together. Of 4,706 products sold, 291 make half of all sales.
- **Action list:** 722 customers ranked by the spend that could be lost in the next six months. The first 50 hold 35% of it.
- **What if:** settings that estimate the revenue effect of four options, with the assumptions shown.
- **Notes:** definitions, corrections and limits.

![Summary page of the Power BI report](images/power-bi-summary.png)
*Summary page of the Power BI report: main finding, key figures, what changed between the two years, monthly trend and revenue by customer group.*

---

## 7. Recommendations

1. **Prioritize retention of the Champions segment** (22.9% of customers, 70.4% of identified-customer revenue). Even a small increase in churn among this group would have an outsized revenue impact — losing an average 5% of Champions would put roughly £301,000 of annual revenue at risk, based on the latest full trading year (Dec 2010–Nov 2011). Over the full two-year window that is about £577,000, more than the *entire* contribution of the bottom five segments combined.

2. **Test a follow-up soon after a customer's first purchase.** Month-1 retention (21%, the calendar month after the first purchase) is much lower than the eventual repeat-purchase rate (72.4%), so many customers do return, but later. The data has no record of emails or reminders, so it can't show why. *Illustrative estimate:* if an early campaign (e.g. a follow-up email or second-purchase incentive) lifted Month-1 retention from 21% to 26% — a 5-point gain — that would represent roughly 11 additional retained customers per cohort month, or about 130 a year, based on an average of 213 new customers a month. This is a directional estimate to size the opportunity, not a forecast; actual impact would need to be measured via a controlled test.

3. **Plan retention/upsell campaigns ahead of the November seasonal peak**, when order volume is highest. The data has no campaign costs, so whether this timing pays off better than a quieter period would need a test.

4. **Reconsider mid-tier RFM segment granularity** for operational use (e.g., email campaign targeting). The clustering analysis suggests that Champions, Loyal Customers, Potential Loyalist, Promising, New Customers, and Needs Attention may not warrant six separate treatment strategies; a simplified 3–4 tier structure may be more practical. Whether it targets customers as well would need a test.

---

## 7a. Future Work

Given project scope and timeline, the following were identified as valuable extensions but deliberately not pursued in this iteration:

- **Predictive churn model** (e.g. logistic regression on early-lifecycle behavior) to flag at-risk Champions before they lapse, rather than relying on retrospective segmentation alone.
- **Product-level basket analysis** (market basket / association rules) to identify cross-sell opportunities within the Champions segment.
- **Investigating the December 2009 cohort anomaly** with additional data (if available) predating this dataset's window, to confirm whether its inflated retention is purely a left-censoring artifact or partly genuine.

---

## 8. Methodology Notes & Limitations

- **Scope decision:** a predictive churn model was considered as a natural extension of this analysis but was deliberately scoped out to prioritize a checked, well-documented core analysis within the project timeline. This is noted as future work.
- RFM's Monetary quintiles are *relative* rankings (top 20% of this dataset), not absolute value judgments — a limitation inherent to quantile-based scoring, examined here by comparing the segments with K-Means clusters.
- The December 2009 cohort's retention figures are likely inflated by left-censoring (pre-existing customers whose full history isn't captured in this dataset).
- Guest checkout transactions (~22% of cleaned transaction lines, 14% of revenue) are included in total revenue figures but necessarily excluded from all customer-level analysis (RFM, cohorts, clustering), since no customer identifier exists to track them.

---

## 9. Tools & Techniques

- **SQL (SQLite):** data profiling, cleaning, overlap removal, view-based transformation pipeline, window functions (`NTILE`), RFM scores and segments (`sql/02_create_views.sql`)
- **Python (pandas, scikit-learn, scipy):** Z-score outlier detection, min-max scaling, K-Means clustering, cluster quality metrics (silhouette, Davies-Bouldin, Calinski-Harabasz), cohort retention calculation
- **Power BI:** DAX measures, star-schema model, custom theme, interactive dashboard with KPIs, segment breakdowns, and cohort heatmap

**Reference:** Christy, A.J., Umamakeswari, A., Priyatharsini, L., & Neyaa, A. (2021). RFM ranking – An effective approach to customer segmentation. *Journal of King Saud University – Computer and Information Sciences*, 33, 1251–1257.
