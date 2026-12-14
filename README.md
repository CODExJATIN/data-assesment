# IRS Form 990 XML: explore, parse, load

This project takes one monthly batch of IRS Form 990 e-file returns (12,245 XML files, batch
2026_TEOS_XML_01A) and turns it into clean tables in Snowflake that analysts can query. It is
built so the next monthly batch can be loaded the same way.

It has three parts:

1. **Explore:** what is in the files, how they are structured, how clean the values are, and the
   data model that follows from it.
2. **Parse:** three ways to parse the XML, measured against each other, and the one to use.
3. **Load, clean, query:** load into Snowflake, clean the data, make reruns safe, answer real
   questions with SQL.

<img src="design/architecture.svg" alt="The whole pipeline: the XML batch, Part 1 explore, Part 2 choose a parser, Part 3 load in five steps into Snowflake, and analysts querying it" width="100%">

## The data is not in this repo

The XML files are too large to commit (about 380 MB). Download the zip from the link in the
assignment and unzip it so the 12,245 `*_public.xml` files sit directly in a folder called `data/`
at the project root; `data/` is in `.gitignore`. Everything the commands write goes to `reports/`, which
is not committed either and can be made again at any time.

## Setup

Needs [uv](https://docs.astral.sh/uv/). It installs Python 3.12 or newer and every dependency:

    uv sync

Run every command from the project root. The parts build on each other: Part 2 needs the file
inventory that Part 1 writes, so run them in order (Part 3 only needs `data/` and Snowflake).

### Snowflake, once (Part 3 only)

Part 3 loads into Snowflake. It logs in as a service user with a key pair, so no password is
stored anywhere.

1. Make a key pair:

       openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -nocrypt -out ~/.ssh/snowflake_irs990.p8
       chmod 600 ~/.ssh/snowflake_irs990.p8
       openssl rsa -in ~/.ssh/snowflake_irs990.p8 -pubout -out ~/.ssh/snowflake_irs990.pub

2. In a Snowflake worksheet, as `ACCOUNTADMIN`, create the role, the database it owns and the
   user. Paste the public key without its `-----BEGIN/END PUBLIC KEY-----` lines:

   ```sql
   USE ROLE ACCOUNTADMIN;
   CREATE ROLE IF NOT EXISTS IRS990_ROLE;
   GRANT ROLE IRS990_ROLE TO ROLE SYSADMIN;
   GRANT USAGE ON WAREHOUSE COMPUTE_WH TO ROLE IRS990_ROLE;
   CREATE DATABASE IF NOT EXISTS IRS990;
   GRANT OWNERSHIP ON DATABASE IRS990 TO ROLE IRS990_ROLE;
   CREATE USER IF NOT EXISTS IRS990_SVC
     TYPE = SERVICE
     DEFAULT_ROLE = IRS990_ROLE
     DEFAULT_WAREHOUSE = COMPUTE_WH
     RSA_PUBLIC_KEY = '<public key>';
   GRANT ROLE IRS990_ROLE TO USER IRS990_SVC;
   ```

3. Copy `.env.example` to `.env` and fill in `SNOWFLAKE_ACCOUNT` (your account identifier, as in the
   example there), `SNOWFLAKE_USER=IRS990_SVC` and
   `SNOWFLAKE_PRIVATE_KEY_FILE=~/.ssh/snowflake_irs990.p8`. The role, warehouse and database
   default to the names above. `.env` is never committed.

After `uv run irs990-setup` (below), `uv run irs990-check` is a quick test of the login: it
prints every table with its row count, all 0 before the first load.

## Part 1: explore

    uv run irs990-explore --data data --out reports --batch 2026_TEOS_XML_01A
    uv run irs990-dashboard

Reads every file once and writes the findings (`reports/findings.md`, `summary.json`, a file
inventory and a census of every tag path). The dashboard shows them as a web page.

The data model that came out of it: one `filing` row per return, four tables of repeated items
joined to it on `object_id`, and three pipeline tables. `leftout_document`, added in Part 3 for
the documents not turned into columns, is not in the drawing (see [LEFTOUT.md](LEFTOUT.md)).

![Data model: filing joined to person, grant, related_organization and line, plus the pipeline tables](design/data_model.png)

- [notes.md](notes.md): notes from going through the batch
- [DATA_MODEL.md](DATA_MODEL.md): the tables, their keys and how they join
- [design/](design/): the data model drawing and the benchmark drawings

## Part 2: parse

    uv run irs990-split        # needs reports/inventory.csv from Part 1
    uv run irs990-bench
    uv run irs990-bench-dashboard

Three approaches, each producing exactly the same rows:

- **A:** ElementTree (built into Python), one core
- **B:** lxml, one core
- **C:** lxml on every core, one process per core

![The benchmark in five steps: split into fair groups, three ways to read, shared mapping, check, the race](design/benchmark_story.png)

`irs990-split` deals the files into three groups with the same mix of forms and sizes.
`irs990-bench` runs round 1 (each approach on its own group) and round 2 (all three on all files,
in rotated order, 3 runs each), and checksums every table to prove the output is identical. The
dashboard shows the times, files per second, CPU, memory and checksums.

<details>
<summary>How the benchmark is run, step by step</summary>

<img src="design/benchmark_flow.png" alt="Benchmark flow: split, read three ways, same record, check A = B = C, warm up, 3 runs, rotated order, round 1 and round 2, use C" width="435">

</details>

C is the one used for loading. A file that cannot be parsed is set aside with its error and the
run goes on.

### Experiment: is it the library or the cores?

C changed two things at once: the library and the number of cores. To separate them,
[experiments/elementtree_parallel.py](experiments/elementtree_parallel.py) adds **A12**,
ElementTree on every core in the same way as C.

    uv run python experiments/elementtree_parallel.py          # round 1's group A, 4,082 files
    uv run python experiments/elementtree_parallel.py --all    # all 12,245 files

On all files A12 took 5.67 s and C 5.68 s, against 20.26 s for A, with identical rows. Both
libraries parse in C (expat and libxml2), so the library makes almost no difference; the cores
do. So ElementTree is enough when you only need to walk the tree, with nothing to install; lxml
is worth it when you need full XPath, XSD validation, XSLT or recovery from broken files. Full
results, method and limits:
[experiments/elementtree_parallel.md](experiments/elementtree_parallel.md).

## Part 3: load, clean, query

    uv run irs990-setup
    uv run irs990-load --batch-id 2026_TEOS_XML_01A
    uv run irs990-check

- `irs990-setup` creates the database, schemas and tables (safe to rerun; `--print` only shows the SQL).
- `irs990-load` parses with approach C, uploads to `STAGING`, and swaps the rows into `ANALYTICS`
  in one transaction, together with the quality rules. If anything fails, nothing is committed.
- `irs990-check` prints rows, distinct keys and a checksum for every table.

**Reruns are safe.** Each file's SHA-256 and the parser version are logged, so an unchanged file
is skipped. A changed file's rows are deleted and inserted again, never added twice. `--force`
reloads everything; `irs990-check --save` before and `--compare` after shows the tables are
identical.

**Every run is kept.** The two log tables are append-only: each run adds one row to
`LOGS.LOAD_BATCH` and one row per parsed file to `LOGS.FILE_LOAD_LOG`, under a `run_id` (the start
time in UTC). Only the analytics tables are replaced, so they always hold the current data while
the logs keep the history.

- [CLEANING.md](CLEANING.md): what "clean" means here, the 9 quality rules, `is_current`
- [LEFTOUT.md](LEFTOUT.md): what is not turned into columns, and where it is kept
- [DEMO.md](DEMO.md): every command in order, and queries to run in the Snowflake UI

## Code

All code is in `src/irs990/`:

- `xml_reader.py`: opens one file and records the error instead of crashing
- `explore/`: Part 1, the scan, the three collectors (inventory, census, quality), the report and dashboard
- `parse/`: Part 2
  - `readers.py`, `record.py`: read a file with ElementTree or lxml into one flat record
  - `mapping.py`, `clean.py`, `build.py`: map the record to table rows and clean the values
  - `run.py`: approaches A, B and C
  - `split.py`, `bench.py`, `bench_dashboard.py`: the groups, the benchmark and its dashboard
- `load/`: Part 3
  - `connect.py`, `setup.py`, `schema.py`: the Snowflake connection and tables
  - `version.py`: file hashes and the parser version, for skipping unchanged files
  - `load.py`, `rules.py`: the load, the swap and the SQL quality rules
  - `check.py`: keys and checksums

`experiments/` at the project root holds one-off measurements that are not part of the pipeline.

## Tests

    uv run pytest
    uv run ruff check

Most tests use the small sample files in `tests/fixtures/`. 11 tests read real filings and need
`data/`; without it they fail.
