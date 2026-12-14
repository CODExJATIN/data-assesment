# Demo commands

Run everything from the project folder. The XML files go in `data/`; outputs go to `reports/` (not in git).

## 0. Before you start

```bash
uv sync                       # install the project and its dependencies
uv run pytest -q              # all tests
uv run ruff check             # lint
```

Part 3 needs Snowflake settings in `.env` (copy `.env.example` and fill it in) and the private key it points to.

## Part 1: explore the data

```bash
uv run irs990-explore --data data --out reports --batch 2026_TEOS_XML_01A
```
Reads all 12,245 files and writes the findings (`reports/findings.md`, `reports/summary.json`, the path census and the file inventory).

```bash
uv run irs990-dashboard
```
Opens the findings as a web page. Stop it with Ctrl+C.

## Part 2: parse and benchmark

```bash
uv run irs990-split
```
Splits the files into three equal groups for round 1: sorted by form type and size, then dealt A, B, C. Writes `reports/groups.csv` from `reports/inventory.csv` (made by `irs990-explore`).

```bash
uv run irs990-bench --limit 300 --out reports/bench_try.json
```
A quick try on the first 300 files, written to its own file so the real results in `reports/benchmark.json` stay as they are.

```bash
uv run irs990-bench
```
The full benchmark: warm-up, round 1 (each approach on its own group), round 2 (all three on all files, rotated ABC, BCA, CAB), 3 runs each, median kept. Takes a few minutes. Writes `reports/benchmark.json`.

```bash
uv run irs990-bench --repeats 5
```
The same with 5 runs per approach instead of 3.

```bash
uv run irs990-bench-dashboard
```
Shows `reports/benchmark.json` as a web page: times, files per second, CPU, memory and the checksums that prove all three give the same data.

### Experiment: ElementTree on every core

```bash
uv run python experiments/elementtree_parallel.py --all
```
Runs A, A12 (ElementTree on every core) and C on all files, 3 rotated runs each, and checks the rows are identical. Without `--all` it uses round 1's group A. Results in `experiments/elementtree_parallel.md`.

## Part 3: load, check, query

```bash
uv run irs990-setup --print    # show the SQL that creates the schemas and tables, change nothing
uv run irs990-setup            # create them (safe to rerun)
```

```bash
uv run irs990-load --batch-id 2026_TEOS_XML_01A --limit 100
```
Load only the first 100 files, as a first try.

```bash
uv run irs990-load --batch-id 2026_TEOS_XML_01A
```
Load everything: parse with approach C, upload to STAGING, swap into ANALYTICS in one transaction, check every key. Under a minute.

### Show that running twice is safe

```bash
uv run irs990-check --save reports/idempotency/before.json
```
Prints rows, distinct keys and a checksum for every table, and saves them.

```bash
uv run irs990-load --batch-id 2026_TEOS_XML_01A
```
Run it again: prints `nothing changed, no rows touched` in about 5 seconds.

```bash
uv run irs990-load --batch-id 2026_TEOS_XML_01A --force
```
Reload every file anyway: every row is deleted and written again.

```bash
uv run irs990-check --compare reports/idempotency/before.json
```
Prints `identical to reports/idempotency/before.json`: same rows, same keys, same checksums.

### Queries to run in the Snowflake UI

Set the context first:

```sql
USE ROLE SYSADMIN;
USE WAREHOUSE COMPUTE_WH;
USE DATABASE IRS990;
```

Each form type, counting each return once:

```sql
SELECT RETURN_TYPE, COUNT(*) AS filings, SUM(TOTAL_REVENUE) AS revenue, MEDIAN(TOTAL_REVENUE) AS median_revenue
FROM ANALYTICS.FILING
WHERE IS_CURRENT
GROUP BY RETURN_TYPE
ORDER BY filings DESC;
```

What amendments would add if `IS_CURRENT` were ignored:

```sql
SELECT SUM(TOTAL_REVENUE) - SUM(IFF(IS_CURRENT, TOTAL_REVENUE, 0)) AS counted_twice
FROM ANALYTICS.FILING;
```

The quality issues, with an example each:

```sql
SELECT i.RULE, COUNT(*) AS issues, ANY_VALUE(f.NAME || ': ' || i.DETAIL) AS example
FROM LOGS.DATA_QUALITY_ISSUE i
JOIN ANALYTICS.FILING f ON f.OBJECT_ID = i.OBJECT_ID
GROUP BY i.RULE
ORDER BY issues DESC;
```

Every load run, newest first (the logs are append-only, so every run is kept):

```sql
SELECT * FROM LOGS.LOAD_BATCH ORDER BY RUN_ID DESC;
SELECT RUN_ID, STATUS, COUNT(*) FROM LOGS.FILE_LOAD_LOG GROUP BY RUN_ID, STATUS ORDER BY RUN_ID DESC;
```

Every attempt at one file:

```sql
SELECT RUN_ID, STATUS, PARSER_VERSION, FILE_HASH
FROM LOGS.FILE_LOAD_LOG
WHERE FILE_NAME = '202600139349302340_public.xml'
ORDER BY RUN_ID;
```

What "clean" means and how each rule works: [CLEANING.md](CLEANING.md).
