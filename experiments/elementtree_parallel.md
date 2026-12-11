# Experiment: ElementTree on 12 cores

## The question

Part 2 picked approach C (lxml on 12 cores), which was about 3.5× faster than A (ElementTree on 1 core). But C changed two things at once: the library and the number of cores. Which one made it fast?

To find out, we added **A12**: ElementTree, run on 12 cores in the same way as C. A12 and C differ only in the library.

## How it was measured

- Script: [elementtree_parallel.py](elementtree_parallel.py), using the benchmark's own measuring code (`irs990.parse.bench`)
- The same method as Part 2: files read once beforehand, each run in a fresh process, 3 runs per approach in rotated order (A A12 C, A12 C A, C A A12), median kept
- The current parser, which also builds the left-out JSON, so the times are not comparable with the Part 2 results
- Laptop: Intel i7-1355U, 12 threads (2 fast cores and 8 efficiency cores), on the charger, run on 11 December 2026

## Results

**Round 1's group A: 4,082 files, 124.3 MB**

| | median | 3 runs | files / s | CPU time | peak memory |
|---|---|---|---|---|---|
| A: ElementTree, 1 core | 6.69 s | 6.72, 6.69, 6.64 | 611 | 6.8 s | 48 MB |
| A12: ElementTree, 12 cores | 1.72 s | 1.72, 1.72, 1.72 | 2,379 | 13.4 s | 443 MB |
| C: lxml, 12 cores | 1.74 s | 1.74, 1.71, 1.76 | 2,343 | 13.3 s | 477 MB |

**All files: 12,245 files, 371.6 MB**

| | median | 3 runs | files / s | CPU time | peak memory |
|---|---|---|---|---|---|
| A: ElementTree, 1 core | 20.26 s | 19.98, 20.26, 20.42 | 604 | 20.5 s | 50 MB |
| A12: ElementTree, 12 cores | 5.67 s | 4.06, 5.67, 5.72 | 2,159 | 58.8 s | 468 MB |
| C: lxml, 12 cores | 5.68 s | 4.42, 5.76, 5.68 | 2,156 | 59.6 s | 494 MB |

**Same output:** in both runs all three approaches produced identical rows in every table (all files: filing 12,245, person 108,224, grant 20,882, related_organization 22,166, line 51,615, leftout_document 26,871; person checksum `8ea5f4ee06f0d3d8` for all three). 0 files quarantined.

## What it shows

- **The library makes almost no difference.** A12 and C are within 0.02 s of each other on group A and 0.01 s on all files, less than the spread between runs of the same approach.
- **The 12 cores make all the difference.** A12 is 3.9× faster than A on group A and 3.6× on all files, about the same gain C has over A.
- **Why:** both libraries read the XML in C (ElementTree through expat, lxml through libxml2), so the reading is fast in both. Most of the time goes to our own Python code that turns the tree into rows, and that is the same for both. Running 12 copies of it is what helps.
- **The cost of 12 cores is the same for both:** about 3× the CPU time and about 9–10× the memory (around 470 MB instead of 50 MB).
- This matches Part 2, where A and B (ElementTree and lxml, both on 1 core) were also close: 17.58 s and 18.79 s.

## What it changes

The recommendation to run in parallel stands. The choice of lxml over ElementTree is not what made C fast: ElementTree in parallel would do the same job at the same speed, without the extra dependency.

## When to use which

Both libraries do the actual parsing in C, so on well-formed XML their speed is about the same, and running on more cores matters far more than the library.

- **ElementTree:** when you only need to walk the tree and want no extra dependency, since it comes with Python. That is all this parser does.
- **lxml:** when you need more than parsing: full XPath (ElementTree supports only a small part of it), validation against an XSD schema such as the IRS's own, XSLT, or recovering data from broken files (`recover=True`; ElementTree stops at the first error).

## Limits

- **Heat:** on all files, the first runs of A12 and C (4.06 s and 4.42 s) were faster than the later ones (about 5.7 s). The laptop slowed down as it warmed up during the longer run. Both approaches were affected the same way, and the medians use the slower, steadier runs.
- **One machine:** a laptop with mixed fast and slow cores. On a server with 12 equal cores both parallel approaches would gain more, but there is no reason the library would matter more.
- An earlier run on battery, in power-saving mode, was about 2.3× slower for all three (A 15.36 s, A12 3.58 s, C 3.74 s on group A), with the same conclusion.
