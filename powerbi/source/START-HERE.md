# Opening the Power BI project files

For a quick look, open `../RetailDashboard.pbix` instead. It already has the numbers in it. This folder is the same report saved as readable text files.

You need Power BI Desktop, which is free and works without signing in.

1. Close Power BI Desktop fully, including older versions of this report.
2. Download this repository (**Code > Download ZIP**) and extract it. Don't open the project from inside the zip.
3. In `powerbi/source`, open `RetailDashboard.pbip`.
4. The pages are empty at first. Select **Refresh** on the Home tab. The data is stored inside the report, so there is no folder path to set.
5. Go through each page. In Power BI Desktop, hold **Ctrl** while you click the menu and buttons. Online, a normal click works.
6. Use **File > Save as** and choose `.pbix` to get a single file that opens with the numbers already in it.

This version opened and refreshed in Power BI Desktop without errors, and it passes Microsoft's own report checker.

## What is inside

| Item | Use |
|---|---|
| `RetailDashboard.pbip` | Opens the report. Keep the two `RetailDashboard.` folders beside it |
| `theme/Retail Navy theme.json` | The theme on its own. Use it in any report through **View > Themes > Browse for themes** |
| `data/` | A readable CSV copy of the data. The report does not need it |
| `scripts/`, `clustering/` | The Python scripts that built the data, and the clustering rerun |

The report holds its own copy of the data, so changing the CSV files does not change the report.
