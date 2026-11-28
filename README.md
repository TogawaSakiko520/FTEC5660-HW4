# FTEC5660 Homework 4

## Quick start

From the repository root, create a `.env` file with `DEEPSEEK_API_KEY` set to your DeepSeek key. The ablation results below were measured on Python 3.12.14 using `requirements.txt`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python hw4.py --data-folder public_test
python ablation.py --data-folder public_test
```

The homework runner writes `results.csv`. The ablation script writes one CSV per variant and a `summary.csv` under `ablation_results/`. Use `--variant V7` to run just the final variant. The `--retrieval-only` option skips answer generation. Variants V3–V7 still use DeepSeek to identify company names.

## Homework 4 solution

```mermaid
flowchart TD
    H[HTML company reports] --> T[Extract metadata and preserve table rows]
    T --> C[Build passages with section titles and table captions]
    C --> I[Build the BM25 and company indexes]
    Q[Question] --> P[Extract companies, fiscal year, and source type]
    I --> R[Rank passages by source, lexical match, and evidence]
    P --> R
    R --> E{Evidence for every target company?}
    E -- Yes --> G[Send one passage per company to the fixed generator]
    E -- No --> N[Return NOT_FOUND]
    G --> A[Return the generator's answer]
```

The program reads the company, fiscal year, and document type from each report's cover. It splits prose at section boundaries and keeps each table row with its column labels and caption. This preserves details such as the years and units of financial values. DeepSeek finds the companies named in each question. Python checks their roles and identifies the requested year and report type, including phrases such as *earnings-call* and *investment recommendation*. The retriever uses BM25 to score word matches and checks that passages support the requested facts. For example, a comparison column in the FY2024 annual report can contain values for FY2023. The retriever selects one passage per company and requires evidence for both companies in a comparison. If any required fact is missing, it returns an empty list and the runner outputs `NOT_FOUND`.

### Ablation study (Task 5)

All variants use the same 40 documents, 60 questions, and fixed `deepseek-v4-flash` generator. B0 extracts plain text with BeautifulSoup, splits it at 1,500 characters with 150 characters of overlap, and uses BM25 to return the five highest-ranked passages. The baseline splits words at whitespace and lowercases them. Each row after B0 changes one component. V3–V7 share the same set of parsed questions, and their reported times each include the time needed to parse that set.

Recall@5 measures how often the retrieved passages contain every fact an answerable question needs. **Answerable kept** is the share of the 46 answerable questions that received at least one passage. **Unanswerable rejected** is the share of the 14 unanswerable questions that received none. Answer accuracy covers all 60 questions.

| Variant | Change from previous variant | Recall@5 | Answerable kept | Unanswerable rejected | Answer accuracy | Time |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| B0 | Naive baseline | 34.8% | 100% | 0% | 46.7% | 11.61 s |
| V1 | Keep table row and column labels beside values | 32.6% | 100% | 0% | 46.7% | 8.81 s |
| V2 | Split by HTML structure and preserve captioned table rows | 26.1% | 100% | 0% | 43.3% | 8.13 s |
| V3 | Parse questions and select candidates by metadata | 97.8% | 100% | 0% | 96.7% | 70.65 s |
| V4 | Normalize punctuation, common terms, and financial synonyms | 93.5% | 100% | 0% | 95.0% | 71.08 s |
| V5 | Rank passages by evidence for the requested fact | 100% | 100% | 0% | 100% | 71.38 s |
| V6 | Select the best passage for each target company | 100% | 100% | 0% | 100% | 70.08 s |
| V7 | Abstain when a required fact has no support | 100% | 100% | 100% | 100% | 69.00 s |

The homework runner completed in 68.9 seconds after a fresh dependency install. It matched all cells on the 12 scored tables, passed all 40 document checks, parsed all query fields correctly, and scored 75/75 on the public automatic evaluation. The official and V7 runs agreed on query parsing scores, retrieved sources, evidence hits, and answer scores for all 60 questions. A separate official run on Python 3.10.21 produced the same scores and retrieved sources. Timings and some baseline answers varied between runs.

Earlier checks included a temporary copy of the public set with changed company names, filenames, fiscal years, and decimal values, and a separate set of 10 paraphrased questions. The runner answered every question in both checks. In the final run, all six additional paraphrases passed query parsing, evidence retrieval, and answer scoring. The program builds its index from the input HTML on each run. The private grading set uses its own reports and questions.

### Error analysis

- **Table formatting and chunking.** V1 repeated the column labels beside the data, which made each value clearer and changed the word counts used by BM25. V2 produced shorter passages, many with fewer mentions of the company and year. Recall fell in both versions under full-corpus search. For q024, V2 missed the FY2024 report that contained the requested FY2023 value.
- **Metadata and ranking.** Filtering by company and source gave the largest gain, raising the number of evidence hits from 12 in V2 to 45 in V3. With the V4 tokenizer, three comparisons missed at least one required fact, including q037. Ranking passages by the requested fact and year in V5 brought recall to 46 out of 46. In the final version, the two passages for q037 each contain one operating-income row, with 307.6 and 260.1 next to their FY2024 labels.
- **Company coverage and abstention.** For the comparison in q021, B0 found a passage for Northgate Robotics and missed Northgate Payments. V6 returned one strong passage per company, preserving all 46 hits with fewer passages. V6 still returned a report for q019, which asks about lobbying expenses the company did not disclose. V7 returned an empty list for all 14 unsupported questions and skipped their answer-generation calls.
- **Source attribution and wording.** During development, the parser treated the broker in q007 as a company to look up. It now checks who issued a rating or set a target price. The research passage includes the broker's name alongside the evidence. The regression checks also cover comparisons introduced with *Between A and B* and reporting verbs such as *record* that need no match in a revenue row.

## Reflection (Task 6)

If personal AI agents become good at writing, programming, and research, I would want to be someone who can make a careful decision and stand behind it. I would still like to build software that gives people a better basis for making decisions. In finance, a system can produce an impressive report while leaving its most important assumption hidden. I would like to build tools that show where a number came from and give a colleague enough information to challenge it. That ambition would still matter to me if an agent could write most of the code.

I hope people would remember that I took their questions seriously and told them when I was uncertain. I am willing to spend time understanding why a system failed, even when an agent could patch the symptoms in seconds. Reading the documentation, tracing one example by hand, or explaining a confusing result to someone else can be slow. Those experiences teach me to notice when evidence is missing and to make a judgment when several explanations look plausible. I also want to get better at listening to people who approach a problem differently from me. Their questions can show me which assumptions I have taken for granted.

I would define myself by the commitments I keep and the care I give to the people around me. Finishing a difficult project can mean a great deal to me, and so can staying patient when a teammate needs help or admitting that a decision I made was wrong. Tomorrow I can start by taking one technical question and writing down my current explanation, its weakest assumption, and a small test. Then I can ask an agent to challenge my explanation and run the test myself. I would like to make that a habit because it gives me a record of how I changed my mind and what I learned.
