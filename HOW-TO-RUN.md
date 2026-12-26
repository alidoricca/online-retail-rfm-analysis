# How to run this analysis

1. Download `online_retail_II.xlsx` from the [UCI Machine Learning Repository](https://archive.ics.uci.edu/dataset/502/online+retail+ii) and put it in `data/`.
2. Install the packages: `pip install -r requirements.txt`
3. Go to the `notebook` folder and run `python 01_load_data.py`. It loads both Excel sheets into a SQLite database and creates the views.
4. Open and run `02_clustering.ipynb`, then `03_cohort.ipynb`.
5. Run `python 04_check_figures.py` to confirm the results match the published figures.

| File | What it does |
|---|---|
| `sql/01_profile_raw_data.sql` | Looks for problems in the raw data |
| `sql/02_create_views.sql` | Cleaning rules, RFM scores and customer segments |
| `sql/03_check_results.sql` | Checks the views and shows the segment results |
| `notebook/01_load_data.py` | Loads the Excel file and creates the views |
| `notebook/02_clustering.ipynb` | Tests the segments with K-Means |
| `notebook/03_cohort.ipynb` | Retention by starting month, headline figures and exports |
| `notebook/04_check_figures.py` | Compares the results with the published figures |

You can open the SQL files in DB Browser for SQLite with `data/online_retail.db`.
