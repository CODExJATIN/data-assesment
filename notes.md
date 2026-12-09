# Notes from exploring the data

These are my own notes from going through the batch (2026_TEOS_XML_01A), first by opening files
by hand and with grep, then with the scripts in this repo. The full generated numbers are in
reports/findings.md after running irs990-explore.

## The files

- 12,245 XML files in one folder, about 354 MB in total.
- Every file is named as an 18 digit number + _public.xml. That number is unique per file, so it
  works as the ID of a return.
- Sizes vary a lot. The smallest is about 3 KB and the largest about 1 MB, roughly 356 times bigger.
  Most files are around 26 KB.
- All files parsed fine, none were broken. The code still has to handle bad files though, a future
  batch might have some.
- 12,227 files start with an invisible BOM character and 18 don't. Doesn't matter for a proper XML
  parser but worth knowing.

## What one file looks like

- One file is one tax return, for one organisation, for one tax period.
- Every file has the same top shape: Return, then ReturnHeader and ReturnData.
- ReturnHeader is the envelope: who filed (EIN, name, address), which form, which period, when
  it was filed.
- ReturnData holds the actual form (990, 990EZ, 990PF or 990T) and any schedules attached to it.
- The documentCnt attribute on ReturnData always matched the real number of documents.

## Form types

- 990: 7,180 files (59%). Bigger organisations, most detailed form.
- 990EZ: 3,687 files (30%). Smaller organisations, short form.
- 990PF: 1,057 files (9%). Private foundations, different layout.
- 990T: 321 files (3%). Tax on business income outside the main purpose. Usually filed on top of
  a normal 990, so it should not be added into revenue totals.
- Each file has exactly one form type.
- The same thing has different tag names in each form. For example total revenue is
  CYTotalRevenueAmt in a 990 but TotalRevenueAmt in a 990EZ. So we need a mapping per form type
  to get common columns.

## Schema versions

- 8 different schema versions in one batch, from 2022 to 2025. About 90% are 2024v5.x.
- The version number only makes sense together with the form type. For example 2023v8.0 is only
  used by 990T files.
- Some fields appear in one version and not in another, so the parser can't assume every field
  is always there. Keep the version on every row so problems can be traced.

## Tax years and dates

- 91.5% of files are tax year 2024, the rest are 2023, 2025 and a few 2022.
- So a batch is not "one tax year". It is the returns the IRS processed in that period (mostly
  January 2026). Filter by tax year, not by batch.
- Most organisations use a fiscal year, not Jan-Dec. The most common period end is June 2025.
- TaxYr is normally the year the period starts in. 45 files don't follow that, all of them short
  period returns (less than a year).

## The EIN trap

- There are many more EIN tags than files (32,491 vs 12,245). Only one per file is the filing
  organisation, at ReturnHeader/Filer/EIN.
- The others belong to other organisations listed in schedules, mostly related organisations in
  Schedule R. The accountant's EIN is in the header too, under a different tag (PreparerFirmEIN).
- Lesson: always look things up by the full path, never by the tag name alone.

## Same organisation, more than one file

- 11,738 distinct EINs across 12,245 files, so 501 organisations have more than one file. One has 4.
- Reasons:
  - different form for the same period, like a 990 plus a 990T (273)
  - same form for different periods (212)
  - same form and period with an amendment involved (13)
  - different forms and different periods (3)
- So EIN alone is not a unique key for a return.
- Using EIN + period end + form type, 16 combinations still have more than one file. 12 are an
  original plus its amended return, and 4 are two amended returns where the original is probably
  in an earlier batch. We need a rule for which one counts.

## Amended returns

- 451 files (3.7%) are marked amended with AmendedReturnInd = X.
- grep for "<AmendedReturnInd>" found only 448. The other 3 have an attribute inside the tag, so
  the text didn't match. Good example of why plain text search on XML is risky.

## Schedules and attachments

- 77 different document types show up inside ReturnData.
- Schedule O (extra explanations) is in 86% of files, Schedule A in 69%.
- When the form says a schedule is required and points to it, the schedule was almost always
  attached. Only one case was missing (one Schedule C).

## Structure

- 4,502 distinct tag paths across all files, 3,937 of them hold actual values.
- Many fields are rare. Under the 990 form, only 148 of 607 fields are in 90% or more of files.
- Some groups repeat inside one file, like officers, programs, grants and related organisations.
  These need their own child tables. The biggest is the 990 officers list (Part VII) with 79,645
  rows in total.

## How values are written (cleaning needed)

- Yes/no fields are written five different ways: true, false, 1, 0 and X.
- Website is often a placeholder like N/A (3,333 files) and mostly written without http.
- Names are mostly in upper case.
- 662 EINs and 1,346 ZIP codes start with 0, so they must be stored as text, not numbers.
- TotalContributionsAmt has the word RESTRICTED instead of a number 4,455 times.
- Some date fields only have year and month, like 2024-11, instead of a full date.
- Some names in the officer lists are companies, not people (308 rows).

## Do the numbers add up

- Checked simple rules like revenue - expenses = reported difference and
  assets - liabilities = net assets.
- Almost everything adds up. Only 3 files failed across all checks.
- Some headline numbers are zero, negative or missing. Negative net assets are fairly common
  (403 of the 990s). A missing value and a zero are different things, so missing should be stored
  as NULL, not 0.

## Mistakes I made along the way

- From one file I thought mission text never has commas. Across all files about half do.
  Don't generalise from one file.
- I thought TaxYr is always the year the period starts. True for 99.6%, not all.
- I thought the name control field is just the first 4 letters of the name. Usually, but "The"
  gets skipped and trusts often use a surname.
- I thought 990T is always filed together with a 990. It is for 87% in this batch.
