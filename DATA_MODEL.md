# Data model

8 tables: 5 for analysts and 3 for the pipeline. Every table joins to `filing` on `object_id`, the 18-digit number in each XML file's name.

Examples are from batch 2026_TEOS_XML_01A (12,245 files). The main example is CARING PEOPLE ALLIANCE, `202600139349302340_public.xml`.

## Analytics tables

### 1. `filing`: the main table

One row per tax return (one XML file), holding everything that appears once on a return. Most questions can be answered from this table alone.

- **Key:** `object_id`
- **Rows:** 12,245
- **Columns:** 305, in these groups:
  - **Who filed:** EIN, name, address, website, as written on that year's return
  - **Which return:** form type (990, 990-EZ, 990-PF, 990-T), tax year, period, whether it's amended, and whether it's the latest version (`is_current`)
  - **Money:** revenue, expenses, assets, liabilities, net assets, plus last year's figures for comparison
  - **How it's run:** board size, independent members, policies (conflict of interest, whistleblower), audited or not
  - **What it does:** yes/no answers such as runs a school or hospital, lobbies, works abroad, gives grants
  - **Spending by type:** the 30 standard expense lines (travel, office, insurance…), each split into program, management and fundraising
  - **Extras:** endowment balances, 990-T business tax totals, the list of attached schedules, a data quality flag
- **Example:** CARING PEOPLE ALLIANCE, Philadelphia: revenue 345,754,952, expenses 344,952,950, 307 employees, 12 independent board members, audited.
- **Questions it answers:** average revenue by state; how many charities have a whistleblower policy; which organizations grew more than 10% this year.
- **Remember:** use `WHERE is_current`, so amended returns aren't counted twice.

### 2. `person`: people and firms paid

One row per person or firm a return names as a leader or pays as a contractor.

- **Key:** (`object_id`, `source`, `seq`). `source` is the list the row came from: `990_part_vii`, `990ez`, `990pf`, `990ez_highest_paid`, `990pf_highest_paid`, `contractor`, `990ez_contractor`, `990pf_contractor` or `sched_j`.
- **Rows:** about 108,200
- **Columns:**
  - **Who they are:** name, title, hours per week, role flags (officer, director, key employee, highest paid, former)
  - **Pay:** from the organization, from related organizations, other pay
  - **Schedule J breakdown** (top-paid people), on the same row as `sj_` columns: base pay, bonus, deferred pay, benefits, total
  - **Contractors:** services provided and amount paid
- **Example:** Gerald Macdonald, President and CEO of CARING: 37.5 hours a week, base pay 292,654, total 307,908.
- **Questions it answers:** CEO pay compared with organization size; which organizations pay a director over $500k; the largest contractors.
- **Remember:** filter on `source` when you only want officers, or only contractors.

### 3. `grant`: money given away

One row per grant an organization paid to another organization or a person, from Schedule I on the 990 and the grants list on the 990-PF. Grants to individuals on Schedule I are reported as totals by type of help (e.g. scholarships), so those rows hold a type and a recipient count instead of a name.

- **Key:** (`object_id`, `source`, `seq`)
- **Rows:** 20,882
- **Columns:** recipient name, EIN and address, cash and non-cash amounts, purpose, and a flag for vague recipients such as "MISC RECIPIENTS"
- **Example:** ADAMS MUSEUM & HOUSE INC (`202533609349300703`) gave DEADWOOD HISTORY INC 208,000 for operations.
- **Questions it answers:** who gives the most; who receives the most; how much money flows into each state.

### 4. `related_organization`: connections

One row per other organization a return says it is linked to (Schedule R).

- **Key:** (`object_id`, `source`, `seq`)
- **Rows:** 22,166
- **Columns:** the related organization's name and EIN, its main activity, where it's registered, and whether it's controlled
- **Example:** CARING lists reBuilding Blocks (Philadelphia, property rehabilitation) as related, but not controlled.
- **Questions it answers:** which organizations are part of larger networks; who controls whom. `related_ein` can be joined to `filing.ein`.

### 5. `line`: itemized money lines

One row per itemized line that varies from return to return.

- **Key:** (`object_id`, `kind`, `seq`)
- **Rows:** 51,746
- **What `kind` means:**

| kind | what it means | example |
|---|---|---|
| `program` | a program the organization runs, and what it cost | CARING, Early Learning Resource Center, 335,611,834 |
| `program_revenue` | a source of earned income (fees, tuition, contracts) | CARING, "Title XX Fees", 1,309,462 |
| `ubi_business` | a side business taxed through the 990-T | RSNA, periodical advertising, taxable 438,536 |
| `other_expense` | a spending line the organization described itself | CARING, "Contracted Services", 321,497,091 |

- **Questions it answers:** what organizations spend most on; where earned income comes from; which side businesses pay tax.
- **Remember:** always filter by `kind`. Adding different kinds together gives meaningless totals.

## Pipeline tables

| table | one row = | key |
|---|---|---|
| `load_batch` | one run of the load (the batch it loaded, files loaded, quarantined and skipped) | `run_id` |
| `file_load_log` | one file in one run, loaded or quarantined, with its hash and the parser version | (`run_id`, `file_name`) |
| `data_quality_issue` | one problem found in a loaded filing (53 this batch) | (`object_id`, `rule`, `table_name`, `row_seq`) |

`load_batch` and `file_load_log` are history: every run adds rows and nothing is ever deleted or updated, so every load can be looked back at. `run_id` is the run's start time in UTC, e.g. `20261214T054654Z`. The analytics tables and `data_quality_issue` hold the current state instead: a file's rows are replaced when it is reloaded.

## How the tables fit together

- **`filing` is the centre.** The four list tables join to it on `object_id`.
- **Why lists are separate:** with a list inside `filing`, the filing's totals would repeat on every list row. CARING has 16 people, so its revenue would be counted 16 times.
- **Reloading is safe:** every key starts with `object_id`, and a reload replaces each file's rows in one transaction, so running a load twice never creates duplicates.
- **Problem data is flagged, not removed:** it stays in the tables as filed, is listed in `data_quality_issue`, and is marked by `filing.has_quality_issue`.
