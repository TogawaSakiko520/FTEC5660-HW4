"""Run the public-set ablation with the homework's generator and scoring functions."""

from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from bs4 import BeautifulSoup, NavigableString
from langchain_text_splitters import RecursiveCharacterTextSplitter

import hw4


VARIANTS = ("B0", "V1", "V2", "V3", "V4", "V5", "V6", "V7")


def baseline_chunks(file_name: str, html: str, convert_tables: bool) -> list[hw4.Document]:
    soup = BeautifulSoup(html, "html.parser")
    metadata = hw4._document_metadata(file_name, soup)
    if convert_tables:
        for table in soup.find_all("table"):
            table.replace_with(NavigableString(hw4.table_to_text(str(table))))
    splitter = RecursiveCharacterTextSplitter(chunk_size=hw4.MAX_CHUNK_CHARS, chunk_overlap=150)
    return splitter.create_documents([soup.get_text("\n", strip=True)], [metadata])


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evaluate(
    version: int,
    corpus: dict[str, str],
    questions: dict[str, str],
    gold: dict,
    parsed: dict[str, dict],
    output_dir: Path,
    parse_seconds: float,
    retrieval_only: bool,
) -> dict:
    variant = VARIANTS[version]
    start = perf_counter()
    chunks = [
        chunk for file_name, html in corpus.items()
        for chunk in (
            hw4.chunk_document(file_name, html) if version >= 2
            else baseline_chunks(file_name, html, convert_tables=version == 1)
        )
    ]
    index = hw4.build_index(chunks) if version >= 4 else hw4._make_index(chunks, hw4._whitespace_tokens)
    retrieved = {}
    for qid, question in questions.items():
        if version == 7:
            retrieved[qid] = hw4.retrieve(index, question)
        else:
            retrieved[qid] = hw4._ranked_chunks(
                index, question, filter_metadata=version >= 3, prefer_evidence=version >= 5,
                balance_companies=version >= 6, require_evidence=False,
            )
    retrieval_seconds = perf_counter() - start

    answers = {}
    if not retrieval_only:
        with ThreadPoolExecutor(max_workers=8) as workers:
            answers = dict(zip(questions, workers.map(hw4.generate, questions.values(), retrieved.values())))

    original_chunks = {id(chunk) for chunk in chunks}
    rows = []
    for qid, question in questions.items():
        expected = gold[qid]
        chosen = retrieved[qid]
        source_files = sorted({chunk.metadata["source"] for chunk in chosen})
        answer = answers.get(qid, "")
        correct = hw4.answer_correct(answer, expected) if not retrieval_only else ""
        rows.append({
            "id": qid,
            "category": expected["category"],
            "question": question,
            "parsed": json.dumps(parsed[qid]) if version >= 3 else "",
            "parse_score": round(hw4.parse_score(parsed[qid], expected), 3) if version >= 3 else "",
            "retrieved": ";".join(source_files),
            "valid": len(chosen) <= hw4.MAX_RETRIEVED and all(id(chunk) in original_chunks for chunk in chosen),
            "retrieval_hit": hw4.retrieval_hit(chosen, expected) if expected["evidence"] else "",
            "answer": answer,
            "correct": correct,
            "expected": expected["answer"] if correct is False else "",
        })
    answerable = [row for row in rows if row["retrieval_hit"] != ""]
    unanswerable = [row for row in rows if row["retrieval_hit"] == ""]
    write_csv(output_dir / f"{variant}.csv", rows)
    return {
        "variant": variant,
        "recall_at_5": round(sum(row["retrieval_hit"] for row in answerable) / len(answerable), 4),
        "answerable_kept": round(sum(bool(row["retrieved"]) for row in answerable) / len(answerable), 4),
        "unanswerable_rejected": round(sum(not row["retrieved"] for row in unanswerable) / len(unanswerable), 4),
        "answer_accuracy": round(sum(row["correct"] for row in rows) / len(rows), 4) if answers else "",
        "index_and_retrieval_seconds": round(retrieval_seconds, 2),
        "shared_parse_seconds": round(parse_seconds, 2) if version >= 3 else 0,
        "total_seconds": round(perf_counter() - start + (parse_seconds if version >= 3 else 0), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-folder", type=Path, default=Path("public_test"))
    parser.add_argument("--output-dir", type=Path, default=Path("ablation_results"))
    parser.add_argument("--variant", choices=VARIANTS, action="append", help="Repeat to run a subset of variants")
    parser.add_argument("--retrieval-only", action="store_true", help="Skip answer generation")
    args = parser.parse_args()

    corpus = hw4.load_corpus(args.data_folder / "corpus")
    questions = hw4.load_json(args.data_folder / "questions.json")
    gold = hw4.load_json(args.data_folder / "ground_truth.json")
    if not corpus or not questions or not gold or not all(qid in gold for qid in questions):
        parser.error("A corpus, questions, and complete public ground truth are required")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    requested = args.variant or VARIANTS
    versions = [i for i, variant in enumerate(VARIANTS) if variant in requested]

    parsed = {}
    parse_seconds = 0.0
    if max(versions) >= 3:
        start = perf_counter()
        parsed = {qid: hw4.parse_query(question) for qid, question in questions.items()}
        failures = [qid for qid, query in parsed.items() if not query["companies"]]
        if failures:
            parser.error(f"Company extraction failed on {', '.join(failures)}")
        parse_seconds = perf_counter() - start

    summary = []
    for version in versions:
        summary.append(evaluate(
            version, corpus, questions, gold, parsed, args.output_dir, parse_seconds, args.retrieval_only,
        ))
        print(json.dumps(summary[-1]), flush=True)
    write_csv(args.output_dir / "summary.csv", summary)


if __name__ == "__main__":
    main()
