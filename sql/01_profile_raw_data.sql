-- Step 2: look at the raw data before cleaning it. Nothing here changes any data.

-- Overall profile of the raw table
SELECT
	COUNT(*) AS total_rows,
	SUM(CASE WHEN Quantity < 0 THEN 1 ELSE 0 END) AS negative_quantity_rows,
	SUM(CASE WHEN CustomerID IS NULL THEN 1 ELSE 0 END) AS null_customer_rows,
	SUM(CASE WHEN Price <= 0 THEN 1 ELSE 0 END) AS zero_or_negative_price_rows,
	SUM(CASE WHEN Invoice LIKE 'C%' THEN 1 ELSE 0 END) AS cancellation_rows
FROM raw_transactions;

-- Negative quantity but not a cancellation: what are these rows?
SELECT 
	Invoice,
	StockCode,
	Description,
	Quantity,
	Price,
	CustomerID
FROM raw_transactions
WHERE Quantity < 0
	AND Invoice NOT LIKE 'C%'
LIMIT 20;

-- How many of them are there? (internal stock adjustments)
SELECT COUNT(*) AS negative_not_cancellation
FROM raw_transactions
WHERE Quantity < 0
	AND Invoice NOT LIKE 'C%';

-- Do they all have a zero price?
SELECT 	
	COUNT(*) AS total_rows,
	SUM(CASE WHEN Price = 0 THEN 1 ELSE 0 END) AS zero_price_rows,
	SUM(CASE WHEN Price != 0 THEN 1 ELSE 0 END) AS other_price_rows,
	MIN(Price) AS min_price,
	MAX(Price) AS max_price
FROM raw_transactions
WHERE Quantity < 0
	AND Invoice NOT LIKE 'C%';

-- Rows left with a zero or negative price
SELECT COUNT(*) AS remaining_bad_price_rows
FROM raw_transactions
WHERE Price <= 0 
	AND NOT (Quantity < 0 AND Invoice NOT LIKE 'C%');

-- What are they?
SELECT
	Invoice,
	StockCode,
	Description,
	Quantity,
	Price,
	CustomerID
From raw_transactions
WHERE Price <= 0
	AND NOT (QUANTITY < 0 AND INVOICE NOT LIKE 'C%');

-- Bad debt write-offs (invoice starts with "A")
SELECT COUNT(*) AS bad_debt_rows
FROM raw_transactions
WHERE Invoice LIKE 'A%';

-- Test rows, not counting the stock adjustments above (same rule as clean_transactions)
SELECT COUNT(*) AS test_rows
FROM raw_transactions
WHERE (StockCode IN ('TEST001', 'TEST002') OR Description LIKE '%test%')
	AND NOT (Quantity < 0 AND Invoice NOT LIKE 'C%');

-- Zero-price rows left after the rules above: do they have a customer or a description?
SELECT
	CASE WHEN CustomerID IS NULL THEN 'No customer ID' ELSE 'Has customer ID' END AS customer,
	CASE WHEN Description IS NULL THEN 'No description' ELSE 'Has description' END AS product,
	COUNT(*) AS zero_price_rows
FROM raw_transactions
WHERE Price = 0
	AND NOT (Quantity < 0 AND Invoice NOT LIKE 'C%')
	AND StockCode NOT IN ('TEST001', 'TEST002')
	AND COALESCE(Description, '') NOT LIKE '%test%'
GROUP BY customer, product;

-- Do the two sheets cover the same days? Both contain 1 to 9 December 2010
SELECT
	SourceSheet,
	MIN(InvoiceDate) AS first_date,
	MAX(InvoiceDate) AS last_date,
	SUM(CASE WHEN InvoiceDate >= '2010-12-01' AND InvoiceDate < '2010-12-10' THEN 1 ELSE 0 END) AS rows_1_to_9_dec_2010
FROM raw_transactions
GROUP BY SourceSheet;

-- Are those rows identical in both sheets? 0 means every row of one sheet is in the other
SELECT COUNT(*) AS rows_only_in_first_sheet
FROM (
	SELECT Invoice, StockCode, Description, Quantity, InvoiceDate, Price, CustomerID, Country, COUNT(*) AS copies
	FROM raw_transactions
	WHERE SourceSheet = 'Year 2009-2010' AND InvoiceDate >= '2010-12-01'
	GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
	EXCEPT
	SELECT Invoice, StockCode, Description, Quantity, InvoiceDate, Price, CustomerID, Country, COUNT(*) AS copies
	FROM raw_transactions
	WHERE SourceSheet = 'Year 2010-2011' AND InvoiceDate < '2010-12-10'
	GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
);
