-- Step 3: build the views used by the notebooks and the dashboard.

DROP VIEW IF EXISTS rfm_segments;
DROP VIEW IF EXISTS rfm_scored;
DROP VIEW IF EXISTS rfm_base;
DROP VIEW IF EXISTS clean_transactions;

-- Sales and cancellations, without accounting entries, stock adjustments, test rows and zero prices
CREATE VIEW clean_transactions AS
SELECT *,
	CASE WHEN Invoice LIKE 'C%' THEN 1 ELSE 0 END AS IsCancellation,
	Quantity * Price AS LineTotal
FROM raw_transactions
WHERE
	Invoice NOT LIKE 'A%'
	AND NOT (Quantity < 0 AND Invoice NOT LIKE 'C%')
	AND StockCode NOT IN ('TEST001', 'TEST002')
	AND Description NOT LIKE '%test%'
	AND Price > 0
	-- Both Excel sheets contain 1 to 9 December 2010, so keep those days from the second sheet only
	AND NOT (SourceSheet = 'Year 2009-2010' AND InvoiceDate >= '2010-12-01');

-- Recency, frequency and monetary value per customer
CREATE VIEW rfm_base AS
SELECT
	CustomerID,
	-- Days between the last purchase and the last day in the data
	CAST(julianday('2011-12-09') - julianday(DATE(MAX(CASE WHEN IsCancellation = 0 THEN InvoiceDate END))) AS INTEGER) AS Recency,
	-- Purchases only: a cancellation has its own invoice number but is not an order
	COUNT(DISTINCT CASE WHEN IsCancellation = 0 THEN Invoice END) AS Frequency,
	-- Net spend: cancellations have negative quantities, so they reduce it
	ROUND(SUM(LineTotal), 2) AS Monetary
FROM clean_transactions
WHERE CustomerID IS NOT NULL
GROUP BY CustomerID
-- Leave out customers who only have cancellations
HAVING Frequency > 0;

-- Scores from 1 to 5: each score holds a fifth of customers
CREATE VIEW rfm_scored AS
SELECT	
	CustomerID,
	Recency,
	Frequency,
	Monetary,
	-- Ties go to the higher spender, then by customer ID, so scores are the same on every run
	NTILE(5) OVER (ORDER BY Recency DESC, Monetary, CustomerID) AS R_Score,
	NTILE(5) OVER (ORDER BY Frequency ASC, Monetary, CustomerID) AS F_Score,
	NTILE(5) OVER (ORDER BY Monetary ASC, CustomerID) AS M_Score
FROM rfm_base;

-- Segment names. The first rule that matches wins, so the order matters
CREATE VIEW rfm_segments AS
SELECT *,
	CASE
		WHEN R_Score >= 4 AND F_Score >= 4 AND M_Score >= 4 THEN 'Champions'
		WHEN R_Score >= 3 AND F_Score >= 3 AND M_Score >= 3 THEN 'Loyal Customers'
        WHEN R_Score >= 4 AND F_Score BETWEEN 2 AND 3 THEN 'Potential Loyalist'
        WHEN R_Score >= 4 AND F_Score >= 4 THEN 'Potential Loyalist'
        WHEN R_Score >= 4 AND F_Score <= 1 THEN 'New Customers'
        WHEN R_Score = 3 AND F_Score <= 2 AND M_Score <= 2 THEN 'Promising'
        WHEN R_Score = 3 THEN 'Needs Attention'
        WHEN R_Score = 2 AND F_Score BETWEEN 2 AND 3 THEN 'About to Sleep'
        WHEN R_Score <= 2 AND F_Score >= 4 AND M_Score >= 4 THEN 'Cannot Lose Them'
        WHEN R_Score <= 2 AND F_Score >= 3 THEN 'At Risk'
        WHEN R_Score <= 2 AND F_Score <= 2 AND M_Score >= 3 THEN 'Hibernating'
        WHEN R_Score <= 2 AND F_Score <= 2 AND M_Score <= 2 THEN 'Lost'
        ELSE 'Uncategorized'
    END AS Segment
FROM rfm_scored;
