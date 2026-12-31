# The Invisible Customer

**How much would customers have spent without an email?** In a randomized retail experiment, the two email groups spent **$53,349.80** in 14 days. The no-email group suggests that **$27,870.19** of that spending would have happened anyway. The estimated incremental share was **47.8%**, or **$25,479.61**.

[Decision brief](docs/findings.md) · [Power BI screenshots](#power-bi-report) · [SQL analysis](sql/01_business_analysis.sql) · [Reproduce the analysis](#reproduce-the-analysis)

![The two email groups generated an estimated $25,480 in additional sales. In a separate 19,200-send simulation, uniform outreach had a higher estimated net contribution than segment ranking.](docs/decision.svg)

## Who should receive the next 19,200 emails?

**Pilot uniform selection with a no-email control.** A rule that prioritized six customer segments lost to uniform selection in four of five validation folds. The top two segments absorbed 92% of the ranked sends, yet both produced negative estimated sales lift in the main evaluation sample.

At 30% reach, uniform selection led by an estimated **$5,706** in contribution after delivery costs. The estimate assumes a 40% margin and $0.05 per email. Both strategies' individual 95% intervals include zero, so the pilot should establish whether sending pays for itself. [See the estimates, uncertainty and pilot design](docs/findings.md#the-budget-decision).

## What the experiment measured

All 64,000 assignments count, including people who never visited. The merchandise labels describe the email creative. They do not identify the customer's gender.

| Assignment | Customers | Buyers | Purchase rate | Additional buyers per 1,000 vs control | Sales per customer |
|---|---:|---:|---:|---:|---:|
| No email | 21,306 | 122 | 0.573% | — | $0.653 |
| Men's merchandise | 21,307 | 267 | 1.253% | +6.81 | $1.423 |
| Women's merchandise | 21,387 | 189 | 0.884% | +3.11 | $1.077 |

Both comparisons with no email passed the Holm-adjusted 5% threshold. The two planned tests do not establish a head-to-head winner. Estimates use unrounded rates.

**A data quality decision that changed the answer.** Removing 6,562 identical rows would have removed zero buyers. The purchase rate would have risen from 0.9031% to 1.0063% solely because the denominator shrank. I kept every assignment and used a source row number for traceability.

## Power BI report

[Open the Power BI project](powerbi/InvisibleCustomer.pbip) from a local clone or select any screenshot below. The report contains 18 DAX measures. The two CSVs have different units of analysis, so the tables remain separate.

| Report page | Question | Interaction |
|---|---|---|
| [Campaign Overview](docs/campaign-overview.webp) | How do purchase rates and spend differ across the three arms? | Filter by historical purchase channel and hover over a bar. |
| [Audience Insights](docs/audience-insights.webp) | Which audiences show the largest differences vs no email? | Filter by area and compare six tenure and channel groups. |
| [Budget Decision](docs/budget-decision.webp) | How does the projected contribution change with reach? | Hover over the five budget levels. The comparison table stays at 30% reach. |

<details>
<summary>View the budget page in Power BI Desktop</summary>

![Power BI line chart comparing the two policies and a table showing the 30% reach simulation](docs/budget-decision.webp)

</details>

## Analysis files

| File | What to inspect |
|---|---|
| [01 · Experiment design and cleaning](notebooks/01_Experiment_EDA_Cleaning.ipynb) | Assignment counts, repeated profiles, source labels and integer cents |
| [PostgreSQL · 10 business queries](sql/01_business_analysis.sql) | Funnel, counterfactual spending, subgroup lift and break-even costs |
| [02 · A/B testing and bootstrap](notebooks/02_AB_Testing_Bootstrap.ipynb) | Allocation, baseline balance, two-proportion tests and 20,000 resamples per arm |
| [03 · Targeting and budget](notebooks/03_Segmentation_ROI_Budget.ipynb) | Held-out policy comparison, 10,000 paired resamples and five-fold sensitivity check |
| [Automated checks](scripts/check_quality.py) | Reconciliation of source rows, statistical results and budget scenarios |

![Data flow from the source and cleaning notebook to SQL, Python, Power BI and quality checks](docs/architecture.svg)

## Reproduce the analysis

The notebooks contain saved results. To rerun them, use Python 3.12 and VS Code with the Jupyter extension. PostgreSQL and Power BI Desktop are optional for the Python analysis.

### 1. Prepare the data and environment

The source is Kevin Hillstrom's [MineThatData E-Mail Analytics and Data Mining Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html). The commands below download a [public CSV mirror](https://github.com/W-Tran/uplift-modelling/tree/master/data/hillstrom) and verify the exact snapshot used here. Raw data and generated CSVs stay local.

```powershell
git clone https://github.com/phucdangiu3/the-invisible-customer.git
Set-Location the-invisible-customer
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

$url = "https://raw.githubusercontent.com/W-Tran/uplift-modelling/master/data/hillstrom/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
$csv = "data/raw/hillstrom.csv"
if (!(Test-Path $csv)) { Invoke-WebRequest -Uri $url -OutFile $csv }
if ((Get-FileHash $csv -Algorithm SHA256).Hash -ne "27bab8c5d3669f26ec08ebb50a0a78317542f29501156f2e2af6781fab4cd7e2") {
    throw "Unexpected CSV snapshot. Verify the source before continuing."
}
```

### 2. Run the notebooks and quality checks

Open the repository in VS Code. Select the `.venv` kernel and use **Run All** in notebooks 01, 02 and 03 in order. Notebook 01 writes `data/processed/hillstrom_clean.csv`. Notebook 03 writes `outputs/budget_scenarios.csv`.

```powershell
.\.venv\Scripts\python.exe scripts/check_quality.py
```

The final line begins with `STEP 14 PASS`. The checks expect the original 64,000 assignments and ten scenario rows. The separate `--staged-powerbi` option checks a pending Power BI commit and requires staged changes.

### 3. Run PostgreSQL independently

Use PostgreSQL 15+ with `psql` on PATH. The script expects a database named `invisible_customer` owned by `invisible_owner`. For a new local instance, run the first three commands in a `psql` session as a database administrator. Skip them if the role and database exist.

```sql
CREATE ROLE invisible_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\password invisible_owner
CREATE DATABASE invisible_customer OWNER invisible_owner;
```

From the repository root, after notebook 01, run the script with `psql` so the client-side CSV import can resolve the relative path.

```powershell
psql -X -h 127.0.0.1 -U invisible_owner -d invisible_customer -W -v ON_ERROR_STOP=1 -f sql/01_business_analysis.sql
```

An identical rerun keeps existing rows. If the loaded snapshot differs, the transaction stops.

### 4. Refresh Power BI

Open `powerbi/InvisibleCustomer.pbip` in Power BI Desktop. Under **Home → Transform data → Edit parameters**, change `ProjectRoot` to the absolute folder of your clone without a trailing backslash. Apply the change and refresh. Keep the report and semantic model folders alongside the PBIP file.

With filters cleared, check **64,000 assignments**, **578 buyers** and **$67,258.13** in total sales across all three groups. This total includes the no-email group.
