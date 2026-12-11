# Cleaning in short

**Clean means:** an analyst can sum, group and join without checking the data first, and can see where the data is doubtful.

## 1. Every value has the right shape (parser, one value at a time)

- Yes/no written as `X`, `1` or `true` → true
- A missing tag → NULL, never 0 or false
- `RESTRICTED` amounts → NULL
- Year-month dates like `2025-04` → 2025-04-01
- Timestamps stored in UTC, so filings in different time zones compare correctly
- Nine-digit ZIPs split: `142214531` → `14221` + `4531`
- One address shape in every table: city, state (US only), province, zip5, zip4, foreign_postal_code, country
- US addresses get country `US`; foreign provinces like "Lagos" go to `province`, not `state`
- Cities in upper case, so `Encinitas` and `ENCINITAS` group as one
- Placeholder text (`N/A`, `NONE`, `UNKNOWN`, `0`, `.`) → NULL in free-text columns
- Websites in one form: `WWW.NAWBO.ORG` and `https://www.nawbo.org/` → `nawbo.org`; the filed value stays in `website_raw`
- Kept as filed on purpose: names (plus `name_normalized` for matching), negative amounts, `_raw` columns, "SEE SCHEDULE O" text

## 2. The numbers agree with each other (9 rules)

- A value can be the right shape and still be wrong: Calumet Theatre reports assets 744,107 − liabilities 11,638 = net assets 732,476, but the sum is 732,469
- 4 rules run as SQL on loaded columns: balance sheet (990 and 990-PF), 990-EZ revenue − expenses, contractors paid ≤ $100,000
- 5 rules run in the parser: Part I vs Part VIII revenue, Part I vs Part IX expenses, Part I vs Part VI board count, 990-EZ blank liabilities, Schedule J name not in Part VII
- Result: 53 issues on 46 filings, the number Part 1 predicted
- Each issue is a row in `LOGS.DATA_QUALITY_ISSUE` with the values involved; `FILING.HAS_QUALITY_ISSUE` marks the 46 filings

## 3. One version of each return counts

- An organization can file, then amend (Orienta Yacht Club: 21 and 22 January 2026, same year)
- `IS_CURRENT` marks one filing per EIN + tax period + form: the latest wins
- 12,229 current, 16 older versions; without it revenue is $6,237,171 too high
- Done in the database, because an amendment can arrive in a later batch

## 4. Flag, never delete or fix

- A broken file is quarantined: logged with the reason, no rows loaded (0 in this batch)
- A file that breaks a rule is kept as filed and flagged: we don't know which number is wrong, and its other columns are fine

## Why some checked values aren't columns

- Part I repeats totals from Parts VI, VIII and IX; on a correct form both copies are equal
- Storing both would give analysts two columns for one fact
- When they disagree (7 filings), the issue detail keeps both numbers
- The EZ liabilities check needs the value before the parser fills a blank with 0; the Schedule J check happens while people are matched

## How to use it

```sql
WHERE IS_CURRENT              -- one row per return
  AND NOT HAS_QUALITY_ISSUE   -- optional: skip doubtful filings
  AND RETURN_TYPE = '990'     -- compare like with like
```
