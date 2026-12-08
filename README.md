# IRS Form 990 XML - data exploration

This project looks at one batch of IRS Form 990 e-file returns (XML files) and works out what is
in them: which forms are there, how the files are structured, and how clean the values are.
This is only the exploration part. Parsing and loading into tables comes later.

## The data is not in this repo

The XML files are not committed because they are too large. The batch I used
(2026_TEOS_XML_01A) is 12,245 files and about 380 MB. To run the code, put the XML files in a
folder called data/ at the project root. data/ is in .gitignore.

## How it works

The code reads every XML file once. While reading a file it hands it to three collectors, and each
one notes down different things. When all files are done, the collectors' results are turned into
a report.

    data/*.xml -> xml_reader -> scan -> inventory, census, quality -> report -> findings.md
                                                                             -> summary.json -> dashboard

So the steps are:

1. xml_reader opens each file. If a file is broken it records the error and moves on, so one bad
   file does not stop the run.
2. scan loops over all files and passes each one to the collectors.
3. The three collectors (inventory, census, quality) each keep their own counts.
4. report takes those counts and builds the findings.
5. cli writes findings.md, summary.json and the CSV files into reports/.
6. dashboard shows the same report in Streamlit.

## What each file does

All the code is in src/irs990/. Tests are in tests/.

- xml_reader.py: opens one XML file. If the file is broken, it notes the error instead of crashing.

- explore/scan.py: goes through all the XML files one by one and hands each file to the collectors.

- explore/inventory.py: makes one row per file with EIN, name, state, form type, tax year, tax
  period, amended or not, attached schedules, file size and any errors. Saves inventory.csv.

- explore/census.py: lists every tag path seen in any file and counts how many files have it. This
  tells us which fields are common and which are rare. Saves path_census.csv and
  path_by_type_version.csv.

- explore/quality.py: checks if the values look right and add up, for example assets - liabilities
  = net assets, date formats, zip codes and missing schedules.

- explore/report.py: takes what the three collectors found and builds the report.

- explore/cli.py: the irs990-explore command. Runs everything above and saves findings.md,
  summary.json and the CSV files in reports/.

- explore/dashboard.py: the irs990-dashboard command. Shows the findings as a web page
  (Streamlit). It only reads reports/, not the XML files.

- tests/test_explore.py: tests for all the code, using a few small sample XML files in
  tests/fixtures/.

## Running it

Install dependencies (needs uv):

    uv sync

Run the exploration (takes around 15 seconds for the full batch):

    uv run irs990-explore --data data --out reports --batch 2026_TEOS_XML_01A

This creates reports/ with findings.md, summary.json, inventory.csv, path_census.csv and
path_by_type_version.csv. reports/ is not committed either, it can be made again any time.

Look at the results in the browser (http://localhost:8501):

    uv run irs990-dashboard

Run the tests and the linter:

    uv run pytest
    uv run ruff check
