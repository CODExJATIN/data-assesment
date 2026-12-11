# Left-out data

"Left out" means not turned into columns. Nothing is deleted.

## Whole documents we don't extract → kept as JSON

Stored in `ANALYTICS.LEFTOUT_DOCUMENT` (26,871 documents, one row each, key `object_id, document_name, seq`):

- **Schedule O**, free-text explanations: 10,576 filings. Free text, no structure
- **Schedule B**, donors: 4,693 filings. The IRS blanks names and amounts as `RESTRICTED`
- **Schedule G**, fundraising events and gaming: 2,469 filings. Events are numbered fields, not a list
- **Schedule M**, non-cash donations: 702 filings. Niche
- **Schedule C**, political and lobbying activity: 657 filings. Mostly yes/no, already flagged in `FILING`
- **Schedule E**, schools: 585 filings. Compliance yes/no answers
- **Schedule L**, transactions with insiders: 449 filings. Small; first to get its own table if analysts ask
- **Schedule F**, activities outside the US: 224 filings. Small
- **Schedules N, K, H**, closing down, bonds, hospitals: 119, 95 and 11 filings. Too few for a table
- **About 56 attached statements**, e.g. OtherExpensesSchedule (744), TaxesSchedule (626), IRS 4562 (67). Each is in at most 6% of filings

## Parts of documents we do extract → only in the raw XML

These sit inside the main forms and Schedules A, D, I, J, R, so they are not in the JSON table:

- **Schedule A** public-support test numbers (5 years of figures). `FILING.CHARITY_TYPE` is kept
- **Schedule D** parts other than endowments (land, investments, reconciliations). The totals are in `FILING`
- **990-PF capital gains detail**: 17,511 rows in 531 filings. The total is in `FILING`
- **Schedule R** transactions with related organizations: 1,512 rows in 670 filings
- **990-PF grants approved for future payment**: 454 rows. Not paid yet, so kept apart from grants
- **Free-text notes** inside Schedules D, I, J and R
- **States where a copy of the return was filed**
- **Other single fields** of the main forms that answer no analyst question (the 990 alone has 607)

## How to bring something back

- From the JSON table: query it directly, e.g. `content:SupplementalInformationDetail` for Schedule O
- From the raw XML: add a table, rerun the parser over the stored files. The load replaces rows per filing, so a rerun never duplicates
