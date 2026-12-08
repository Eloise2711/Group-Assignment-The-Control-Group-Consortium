# Control Group Consortium

A database-backed information system for institutions sharing laboratories,
equipment and technical staff. Researchers can find resources and review their
requirements and reservations. Administrators can explore resource use, request
response times, staffing, funding, access and collaboration through eight reports.

CSCI-UA.0060 group project by Amber Liu, Nicole Wang, Camille Cai and Eloise Chen.

## Requirements

- Python 3.10 or newer
- Flask 3.x, installed through `requirements.txt`
- SQLite 3.38 or newer
- The included `consortium.db` in the same directory as `app.py`

Check the SQLite version used by Python with:

```bash
python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
```

## Run locally

Open a terminal in the project directory. Running `ls` should show `app.py`,
`requirements.txt`, `queries.sql`, `consortium.db`, `templates/` and `static/`.

On macOS or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app run --host=127.0.0.1 --port=8080
```

On Windows, create the environment with `python -m venv .venv` and activate it
with `.venv\Scripts\activate.bat` in Command Prompt. Then run the installation
and Flask commands above.

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Keep the terminal running
while using the website. Press `Ctrl+C` to stop the server. On later runs,
activate the environment and start Flask again; dependency installation is only
needed initially or after requirements change.

## Run in Ed Workspace

1. Upload the project, preserving the `templates/` and `static/` directories.
   Local environment folders such as `.conda/` and `.venv/` do not need to be uploaded.
2. Open the terminal and use `cd` to enter the uploaded project directory.
   Confirm that `ls` shows `app.py` before continuing.
3. Create an environment, install dependencies and start Flask:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app run --host=0.0.0.0 --port=8080
```

4. Open the workspace's web preview using the globe icon. If prompted for a
   port, use `8080`. Keep the server running in the terminal.

An `externally-managed-environment` error means installation was attempted
outside the virtual environment. Activate `.venv` before installing. A
`Could not import 'app'` error can indicate the wrong working directory;
confirm that `app.py` is present there. Use the Ed web preview to view the
workspace server; a local browser's `127.0.0.1` refers to your own computer.

## Pages and features

| Page | Address | Features |
|---|---|---|
| Resource directory | `/` | Search equipment and facilities; filter by resource type or facility; sort and paginate results |
| Equipment details | `/equipment/<id>` | View equipment information, current facility, access and training requirements, configuration and recent reservations |
| Facility details | `/facility/<id>` | View facility information, requirements, recent reservations and linked equipment |
| Results | `/results` or `/results/1` through `/results/8` | View database-wide key figures and the selected query's summary, table and chart; Q6 uses a detail table without a chart |

The website provides resource browsing and reporting. The database also models
requests, decisions, scheduling and costs; the web interface does not provide
online application submission, approvals, data editing or user accounts.

## Reports

| Query | Report | Scope |
|---|---|---|
| Q1 | Facility usage | Recorded facility-use hours by month; month selector |
| Q2 | Equipment maintenance | Planned maintenance and calibration reservations across all loaded activity |
| Q3 | Request response time | Average time to the first qualifying decision, grouped by institution |
| Q4 | Staff hours | Actual versus planned hours for comparable completed assignments |
| Q5 | Funding costs | Finalized allocated base costs, signed adjustments and net costs by funding source and month; month selector |
| Q6 | Shared charges | Finalized base charges for actual uses shared by experiments or payers |
| Q7 | Access denial rates | Access attempts, denied attempts and denial percentages by resource and month; month selector |
| Q8 | Cross-institution research | Experiments involving multiple current researcher institutions, grouped by project |

Q1, Q5 and Q7 default to the latest available month. Q2, Q3, Q4, Q6 and Q8
summarize all relevant loaded records. The **All records** figures above the
reports cover the whole database and do not change with the selected month.

In the current implementation, a monthly report first executes its SQL, then
filters the returned rows in Python. An omitted, invalid or unavailable month
falls back to the latest available month. There is no combined All months option.

## How database results reach the website

1. The browser requests a Flask route or submits a GET search/filter form.
2. Flask executes SQL against `consortium.db` using Python's `sqlite3` module.
   Resource searches and detail lookups bind user-supplied values as parameters.
3. Report SQL is loaded from `queries.sql`, so the website uses the submitted
   Q1-Q8 statements. Changes to that file require restarting the application.
4. Flask passes the resulting rows and computed summaries to Jinja templates.
5. Jinja generates the HTML tables, cards and charts returned to the browser.

`ControlGroupConsortium_QueryResults.txt` is a saved record of query output and
explanations. It is not the website's data source. Refreshing a page runs its
database queries again.

## Database and SQL

The included database is ready to use. It contains 28 tables and 2,705 records,
with operational activity covering January-June 2026. Times are UTC and monetary
report values are displayed in USD. The final project dataset was constructed
for a fictional consortium; it is not an external operational dataset.

To run all eight reports directly against the included database, use the SQLite
command-line program:

```bash
sqlite3 -bail -header -column consortium.db ".read queries.sql"
```

To rebuild the database from the submitted schema and data, first stop Flask.
**The following command replaces existing project tables and their records.**
It is not needed for ordinary startup.

```bash
sqlite3 -bail consortium.db ".read create.sql" ".read seed.sql"
```

After rebuilding, check foreign keys and the business validation view:

```bash
sqlite3 -bail consortium.db "PRAGMA foreign_key_check; SELECT * FROM ConsortiumValidationIssues;"
```

Both checks should return no rows. If the database is changed, regenerate the
saved query output and review the interpretation to keep submission files aligned.

## Files

| File | Contents |
|---|---|
| `ControlGroupConsortium_ERD.pdf` | Entity relationship diagram |
| `ControlGroupConsortium_AnalysisReport.docx` | Design decisions, assumptions, limitations and team contributions |
| `ControlGroupConsortium_QueryResults.txt` | Saved output and explanations for Q1-Q8 |
| `create.sql` | Schema, constraints, indexes and business validation view |
| `seed.sql` | Final project dataset as SQL inserts |
| `consortium.db` | Initialized SQLite database |
| `queries.sql` | Eight analytical queries used by the website |
| `interpretation.md` | Detailed interpretation of query results |
| `app.py` | Flask routes, database queries, report summaries and formatting |
| `templates/` | Jinja templates for the resource directory, details, results and error page |
| `static/` | Website styles and static assets |
| `requirements.txt` | Python dependency requirement |

## Suggested demonstration

1. Search for **laser** in Resource directory and open the equipment details.
2. Open Results, select **Q1: Facility usage**, and change the month to **2026-05**.
   Optical Imaging Suite shows **18.12 hours**.
3. Open **Q4: Staff hours** to compare planned and actual work, or **Q5: Funding
   costs** to explain how funding sources share costs.
4. Explain that every page reads the database and Jinja renders the query results.

The documented demonstration values depend on the included database and should
be checked again if its records change.
