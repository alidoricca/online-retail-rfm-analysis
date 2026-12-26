-- Step 4: check the views and read the results.

-- Rows after cleaning
SELECT COUNT(*) FROM clean_transactions;

-- Last date in the data (used for Recency)
SELECT MAX(InvoiceDate) AS last_date 
FROM clean_transactions;

-- First look at the RFM base
SELECT * FROM rfm_base LIMIT 10;

-- Customers whose returns are worth more than their purchases in this period
SELECT COUNT(*) AS customers_with_negative_monetary
FROM rfm_base
WHERE Monetary < 0;

-- Customers with at least one purchase
SELECT COUNT(*) AS total_customers FROM rfm_base;

-- First look at the scores
SELECT * 
FROM rfm_scored
LIMIT 10;

-- Range of each measure
SELECT
	MIN(Recency) AS min_recency,
	MAX(Recency) AS max_recency,
	AVG(Recency) AS avg_recency,
	MIN(Frequency) AS min_frequency,
	MAX(Frequency) AS max_frequency,
	AVG(Frequency) AS avg_frequency,
	MIN(Monetary) AS min_monetary,
	MAX(Monetary) AS max_monetary,
	AVG(Monetary) AS avg_monetary
FROM rfm_base;

-- Monetary distribution
SELECT 
    Recency,
    Frequency,
    Monetary
FROM rfm_base
ORDER BY Monetary;

-- Quintile limits: Monetary
SELECT 
    ntile_group,
    MIN(Monetary) AS min_in_group,
    MAX(Monetary) AS max_in_group,
    COUNT(*) AS customers_in_group
FROM (
    SELECT Monetary, NTILE(5) OVER (ORDER BY Monetary) AS ntile_group
    FROM rfm_base
)
GROUP BY ntile_group
ORDER BY ntile_group;

-- Quintile limits: Recency
SELECT 
    ntile_group,
    MIN(Recency) AS min_in_group,
    MAX(Recency) AS max_in_group,
    COUNT(*) AS customers_in_group
FROM (
    SELECT Recency, NTILE(5) OVER (ORDER BY Recency) AS ntile_group
    FROM rfm_base
)
GROUP BY ntile_group
ORDER BY ntile_group;

-- Quintile limits: Frequency
SELECT 
    ntile_group,
    MIN(Frequency) AS min_in_group,
    MAX(Frequency) AS max_in_group,
    COUNT(*) AS customers_in_group
FROM (
    SELECT Frequency, NTILE(5) OVER (ORDER BY Frequency) AS ntile_group
    FROM rfm_base
)
GROUP BY ntile_group
ORDER BY ntile_group;

-- Customers per segment
SELECT 
	Segment,
	COUNT(*) AS customer_count
FROM rfm_segments
GROUP BY Segment
ORDER BY customer_count DESC;

-- Revenue per segment
SELECT
	Segment,
	COUNT(*) AS customer_count,
	SUM(Monetary) AS total_revenue,
	ROUND(AVG(Monetary), 2) AS revenue_per_customer
FROM rfm_segments
GROUP BY Segment
ORDER BY total_revenue DESC;

-- Every customer should have a segment, so this should return 0
SELECT COUNT(*) AS customers_without_segment
FROM rfm_segments
WHERE Segment = 'Uncategorized';
