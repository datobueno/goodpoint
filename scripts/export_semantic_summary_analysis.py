from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


DEFAULT_SUMMARY_RECORDS = Path("generated/semantic_search/source_summaries/summary_records.json")
DEFAULT_OUTPUT_DIR = Path("/private/tmp/semantic_summary_analysis")

_CACHE_LINE_RE = re.compile(
    r"(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}).*Loaded content from cache: .*?/(?P<cache_key>[a-f0-9]{16,32})_content\.json",
    re.IGNORECASE,
)
_BATCH_LINE_RE = re.compile(
    r"Batches:\s+(?P<percent>\d+)%.*\[(?P<elapsed>[0-9:]+)<(?P<remaining>[^,]*),\s+(?P<speed>[^\]]+)\]",
    re.IGNORECASE,
)
_ERROR_LINE_RE = re.compile(
    r"(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}).*Failed to process (?P<source_hash>[a-f0-9]{32})",
    re.IGNORECASE,
)
_PROCESSED_LINE_RE = re.compile(
    r"(?P<timestamp>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}).*Processed source_hash=(?P<source_hash>[a-f0-9]{32}) source_title=(?P<source_title>.*?) duration_ms=(?P<duration_ms>\d+) summary_chars=(?P<summary_chars>\d+) abstract_chars=(?P<abstract_chars>\d+) conclusions_chars=(?P<conclusions_chars>\d+) figure_count=(?P<figure_count>\d+) toc_count=(?P<toc_count>\d+) content_cached=(?P<content_cached>True|False) parser_version=(?P<parser_version>\d+)",
    re.IGNORECASE,
)
_OOM_RE = re.compile(r"out of memory", re.IGNORECASE)


@dataclass
class LogEvent:
    source_hash: str
    source_title: str
    cache_key: str
    observed_at: Optional[str]
    batch_progress_pct: Optional[int]
    batch_elapsed_seconds: Optional[float]
    batch_speed_raw: str
    seconds_per_iteration: Optional[float]
    iterations_per_second: Optional[float]
    status: str
    error_type: str
    error_message: str
    duration_ms: Optional[int]
    summary_chars: Optional[int]
    abstract_chars: Optional[int]
    conclusions_chars: Optional[int]
    figure_count: Optional[int]
    toc_count: Optional[int]
    content_cached: Optional[bool]
    parser_version: Optional[int]
    log_file: str


def _normalize_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def _word_count(value: Any) -> int:
    text = _normalize_text(value)
    return len(text.split()) if text else 0


def _parse_timestamp(value: Any) -> Optional[datetime]:
    normalized = str(value or "").strip()
    if not normalized:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S,%f"):
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    return None


def _parse_elapsed_seconds(value: str) -> Optional[float]:
    normalized = str(value or "").strip()
    if not normalized:
        return None
    parts = normalized.split(":")
    try:
        if len(parts) == 2:
            minutes, seconds = parts
            return (int(minutes) * 60) + int(seconds)
        if len(parts) == 3:
            hours, minutes, seconds = parts
            return (int(hours) * 3600) + (int(minutes) * 60) + int(seconds)
    except ValueError:
        return None
    return None


def _parse_speed(raw: str) -> tuple[Optional[float], Optional[float]]:
    normalized = str(raw or "").strip()
    if normalized.endswith("it/s"):
        try:
            iterations_per_second = float(normalized[:-4].strip())
        except ValueError:
            return None, None
        return (1.0 / iterations_per_second) if iterations_per_second > 0 else None, iterations_per_second
    if normalized.endswith("s/it"):
        try:
            seconds_per_iteration = float(normalized[:-4].strip())
        except ValueError:
            return None, None
        return seconds_per_iteration, (1.0 / seconds_per_iteration) if seconds_per_iteration > 0 else None
    return None, None


def _cache_key_for_source_hash(source_hash: str) -> str:
    return hashlib.md5(source_hash.encode()).hexdigest()[:16]


def _confidence_value(section: Dict[str, Any]) -> Optional[float]:
    value = section.get("confidence")
    if isinstance(value, (int, float)):
        return float(value)
    try:
        normalized = str(value or "").strip()
        return float(normalized) if normalized else None
    except ValueError:
        return None


def _bucket_memberships(row: Dict[str, Any]) -> List[str]:
    memberships: List[str] = []
    if not row["has_abstract"]:
        memberships.append("missing_abstract")
    if not row["has_conclusions"]:
        memberships.append("missing_conclusions")
    if not row["has_abstract"] and not row["has_conclusions"]:
        memberships.append("missing_both_core_sections")
    if row["summary_chars"] >= 8000:
        memberships.append("large_summary_over_8k_chars")
    if row["summary_chars"] >= 16000:
        memberships.append("very_large_summary_over_16k_chars")
    if row["conclusions_share"] >= 0.8:
        memberships.append("conclusions_dominate_summary")
    if row["abstract_share"] >= 0.8:
        memberships.append("abstract_dominates_summary")
    if row["conclusions_chars"] >= 12000:
        memberships.append("very_long_conclusions_section")
    if row["abstract_chars"] >= 6000:
        memberships.append("very_long_abstract_section")
    if row["toc_count"] >= 20:
        memberships.append("dense_toc_over_20_entries")
    if row["figure_count"] == 0:
        memberships.append("no_figures_detected")
    if row["figure_count"] >= 10:
        memberships.append("many_figures_detected")
    if row["conclusions_confidence"] is not None and row["conclusions_confidence"] < 0.75:
        memberships.append("low_confidence_conclusions")
    if row["abstract_confidence"] is not None and row["abstract_confidence"] < 0.75:
        memberships.append("low_confidence_abstract")
    return memberships


def _load_summary_rows(summary_records_path: Path) -> tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    data = json.loads(summary_records_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{summary_records_path} does not contain a list")

    rows: List[Dict[str, Any]] = []
    by_hash: Dict[str, Dict[str, Any]] = {}
    for record in data:
        if not isinstance(record, dict):
            continue
        summary = record.get("summary") if isinstance(record.get("summary"), dict) else {}
        abstract = summary.get("abstract") if isinstance(summary.get("abstract"), dict) else {}
        conclusions = summary.get("conclusions") if isinstance(summary.get("conclusions"), dict) else {}
        figures = summary.get("figures") if isinstance(summary.get("figures"), list) else []
        toc = summary.get("toc") if isinstance(summary.get("toc"), list) else []
        coverage = record.get("coverage") if isinstance(record.get("coverage"), dict) else {}
        summary_text = str(record.get("summary_text") or "")

        abstract_text = str(abstract.get("text") or "")
        conclusions_text = str(conclusions.get("text") or "")
        toc_titles = [str(item.get("title") or "").strip() for item in toc if str(item.get("title") or "").strip()]
        figure_captions = [str(item.get("caption") or "").strip() for item in figures if str(item.get("caption") or "").strip()]

        row = {
            "source_hash": str(record.get("source_hash") or "").strip(),
            "source_id": str(record.get("source_id") or "").strip(),
            "source_title": str(record.get("source_title") or "").strip(),
            "updated_at": str(record.get("updated_at") or "").strip(),
            "parser_version": record.get("parser_version"),
            "has_abstract": bool(coverage.get("has_abstract")),
            "has_conclusions": bool(coverage.get("has_conclusions")),
            "has_toc": bool(coverage.get("has_embedded_toc")),
            "figure_count": int(coverage.get("figure_count") or len(figures)),
            "toc_count": len(toc_titles),
            "summary_chars": len(summary_text),
            "summary_words": _word_count(summary_text),
            "abstract_chars": len(abstract_text),
            "abstract_words": _word_count(abstract_text),
            "conclusions_chars": len(conclusions_text),
            "conclusions_words": _word_count(conclusions_text),
            "figure_caption_chars_total": sum(len(caption) for caption in figure_captions),
            "figure_caption_words_total": sum(_word_count(caption) for caption in figure_captions),
            "abstract_confidence": _confidence_value(abstract),
            "conclusions_confidence": _confidence_value(conclusions),
            "abstract_page_start": abstract.get("page_start"),
            "abstract_page_end": abstract.get("page_end"),
            "conclusions_page_start": conclusions.get("page_start"),
            "conclusions_page_end": conclusions.get("page_end"),
            "abstract_heading": str(abstract.get("heading") or "").strip(),
            "conclusions_heading": str(conclusions.get("heading") or "").strip(),
            "cache_key": _cache_key_for_source_hash(str(record.get("source_hash") or "").strip()),
        }
        row["abstract_share"] = round(
            (row["abstract_chars"] / row["summary_chars"]) if row["summary_chars"] else 0.0,
            4,
        )
        row["conclusions_share"] = round(
            (row["conclusions_chars"] / row["summary_chars"]) if row["summary_chars"] else 0.0,
            4,
        )
        row["buckets"] = "|".join(_bucket_memberships(row))
        rows.append(row)
        if row["source_hash"]:
            by_hash[row["source_hash"]] = row

    rows.sort(key=lambda item: (-int(item["summary_chars"]), item["source_title"].casefold()))
    return rows, by_hash


def _write_csv(path: Path, rows: List[Dict[str, Any]], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _write_buckets_csv(path: Path, summary_rows: List[Dict[str, Any]]) -> None:
    bucket_map: Dict[str, List[Dict[str, Any]]] = {}
    for row in summary_rows:
        for bucket in str(row.get("buckets") or "").split("|"):
            normalized = bucket.strip()
            if not normalized:
                continue
            bucket_map.setdefault(normalized, []).append(row)

    rows: List[Dict[str, Any]] = []
    for bucket, members in sorted(bucket_map.items(), key=lambda item: (-len(item[1]), item[0])):
        sample_hashes = ",".join(member["source_hash"] for member in members[:5])
        sample_titles = " | ".join(member["source_title"] for member in members[:3])
        rows.append(
            {
                "bucket": bucket,
                "source_count": len(members),
                "sample_source_hashes": sample_hashes,
                "sample_titles": sample_titles,
            }
        )
    _write_csv(path, rows, ["bucket", "source_count", "sample_source_hashes", "sample_titles"])


def _write_markdown_summary(path: Path, summary_rows: List[Dict[str, Any]], log_events: List[LogEvent]) -> None:
    source_count = len(summary_rows)
    avg_summary_chars = round(sum(int(row["summary_chars"]) for row in summary_rows) / source_count, 2) if source_count else 0
    avg_summary_words = round(sum(int(row["summary_words"]) for row in summary_rows) / source_count, 2) if source_count else 0
    bucket_counts = Counter()
    for row in summary_rows:
        for bucket in str(row.get("buckets") or "").split("|"):
            if bucket:
                bucket_counts[bucket] += 1
    top_buckets = bucket_counts.most_common(10)
    largest = summary_rows[:10]

    lines = [
        "# Semantic Summary Analysis",
        "",
        f"- Sources analyzed: {source_count}",
        f"- Average summary chars: {avg_summary_chars}",
        f"- Average summary words: {avg_summary_words}",
        f"- Log events parsed: {len(log_events)}",
        "",
        "## Top Edge-Case Buckets",
        "",
    ]
    for bucket, count in top_buckets:
        lines.append(f"- {bucket}: {count}")
    lines.extend(["", "## Largest Summaries", ""])
    for row in largest:
        lines.append(
            f"- {row['source_hash']} | {row['summary_chars']} chars | {row['source_title']}"
        )
    if log_events:
        lines.extend(["", "## Parsed Log Issues", ""])
        status_counts = Counter(event.status for event in log_events)
        for status, count in status_counts.most_common():
            lines.append(f"- {status}: {count}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _parse_log_files(
    log_files: Iterable[Path],
    summary_by_hash: Dict[str, Dict[str, Any]],
) -> List[LogEvent]:
    cache_to_source: Dict[str, str] = {}
    for source_hash in summary_by_hash:
        cache_to_source[_cache_key_for_source_hash(source_hash)] = source_hash
        cache_to_source[source_hash] = source_hash

    events: List[LogEvent] = []
    for log_file in log_files:
        current_source_hash: Optional[str] = None
        current_cache_key = ""
        current_timestamp: Optional[str] = None
        current_batch: Optional[LogEvent] = None

        for raw_line in log_file.read_text(encoding="utf-8", errors="replace").splitlines():
            cache_match = _CACHE_LINE_RE.search(raw_line)
            if cache_match:
                current_cache_key = cache_match.group("cache_key")
                current_source_hash = cache_to_source.get(current_cache_key)
                current_timestamp = cache_match.group("timestamp")
                current_batch = None
                continue

            batch_match = _BATCH_LINE_RE.search(raw_line)
            if batch_match and current_source_hash:
                seconds_per_iteration, iterations_per_second = _parse_speed(batch_match.group("speed"))
                current_batch = LogEvent(
                    source_hash=current_source_hash,
                    source_title=summary_by_hash.get(current_source_hash, {}).get("source_title", ""),
                    cache_key=current_cache_key,
                    observed_at=current_timestamp,
                    batch_progress_pct=int(batch_match.group("percent")),
                    batch_elapsed_seconds=_parse_elapsed_seconds(batch_match.group("elapsed")),
                    batch_speed_raw=batch_match.group("speed").strip(),
                    seconds_per_iteration=seconds_per_iteration,
                    iterations_per_second=iterations_per_second,
                    status="observed",
                    error_type="",
                    error_message="",
                    duration_ms=None,
                    summary_chars=None,
                    abstract_chars=None,
                    conclusions_chars=None,
                    figure_count=None,
                    toc_count=None,
                    content_cached=None,
                    parser_version=None,
                    log_file=str(log_file),
                )
                events.append(current_batch)
                continue

            processed_match = _PROCESSED_LINE_RE.search(raw_line)
            if processed_match:
                source_hash = processed_match.group("source_hash")
                events.append(
                    LogEvent(
                        source_hash=source_hash,
                        source_title=processed_match.group("source_title").strip(),
                        cache_key=_cache_key_for_source_hash(source_hash),
                        observed_at=processed_match.group("timestamp"),
                        batch_progress_pct=100,
                        batch_elapsed_seconds=None,
                        batch_speed_raw="",
                        seconds_per_iteration=None,
                        iterations_per_second=None,
                        status="processed",
                        error_type="",
                        error_message="",
                        duration_ms=int(processed_match.group("duration_ms")),
                        summary_chars=int(processed_match.group("summary_chars")),
                        abstract_chars=int(processed_match.group("abstract_chars")),
                        conclusions_chars=int(processed_match.group("conclusions_chars")),
                        figure_count=int(processed_match.group("figure_count")),
                        toc_count=int(processed_match.group("toc_count")),
                        content_cached=processed_match.group("content_cached") == "True",
                        parser_version=int(processed_match.group("parser_version")),
                        log_file=str(log_file),
                    )
                )
                continue

            error_match = _ERROR_LINE_RE.search(raw_line)
            if error_match:
                source_hash = error_match.group("source_hash")
                error_type = "oom" if _OOM_RE.search(raw_line) else "failure"
                current_source_hash = source_hash
                current_timestamp = error_match.group("timestamp")
                current_batch = LogEvent(
                    source_hash=source_hash,
                    source_title=summary_by_hash.get(source_hash, {}).get("source_title", ""),
                    cache_key=_cache_key_for_source_hash(source_hash),
                    observed_at=current_timestamp,
                    batch_progress_pct=None,
                    batch_elapsed_seconds=None,
                    batch_speed_raw="",
                    seconds_per_iteration=None,
                    iterations_per_second=None,
                    status="failed",
                    error_type=error_type,
                    error_message=raw_line.strip(),
                    duration_ms=None,
                    summary_chars=None,
                    abstract_chars=None,
                    conclusions_chars=None,
                    figure_count=None,
                    toc_count=None,
                    content_cached=None,
                    parser_version=None,
                    log_file=str(log_file),
                )
                events.append(current_batch)
                continue

            if current_batch and current_batch.status == "failed":
                continue
            if current_batch and not current_batch.error_message and _OOM_RE.search(raw_line):
                current_batch.status = "failed"
                current_batch.error_type = "oom"
                current_batch.error_message = raw_line.strip()

    return events


def main() -> None:
    parser = argparse.ArgumentParser(description="Export semantic summary analysis CSVs.")
    parser.add_argument(
        "--summary-records",
        type=Path,
        default=DEFAULT_SUMMARY_RECORDS,
        help=f"Path to summary_records.json. Default: {DEFAULT_SUMMARY_RECORDS}",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Directory where CSV/MD exports will be written. Default: {DEFAULT_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--log-file",
        type=Path,
        action="append",
        default=[],
        help="Optional processing log file(s) to enrich the export with batch timings and failures.",
    )
    args = parser.parse_args()

    summary_rows, summary_by_hash = _load_summary_rows(args.summary_records)

    summary_csv = args.output_dir / "summary_sources_analysis.csv"
    buckets_csv = args.output_dir / "summary_investigation_buckets.csv"
    report_md = args.output_dir / "summary_analysis_report.md"
    log_csv = args.output_dir / "summary_processing_log_events.csv"

    _write_csv(
        summary_csv,
        summary_rows,
        [
            "source_hash",
            "source_id",
            "source_title",
            "updated_at",
            "parser_version",
            "cache_key",
            "has_abstract",
            "has_conclusions",
            "has_toc",
            "figure_count",
            "toc_count",
            "summary_chars",
            "summary_words",
            "abstract_chars",
            "abstract_words",
            "conclusions_chars",
            "conclusions_words",
            "figure_caption_chars_total",
            "figure_caption_words_total",
            "abstract_confidence",
            "conclusions_confidence",
            "abstract_page_start",
            "abstract_page_end",
            "conclusions_page_start",
            "conclusions_page_end",
            "abstract_heading",
            "conclusions_heading",
            "abstract_share",
            "conclusions_share",
            "buckets",
        ],
    )
    _write_buckets_csv(buckets_csv, summary_rows)

    log_events = _parse_log_files(args.log_file, summary_by_hash) if args.log_file else []
    if log_events:
        _write_csv(
            log_csv,
            [event.__dict__ for event in log_events],
            [
                "source_hash",
                "source_title",
                "cache_key",
                "observed_at",
                "batch_progress_pct",
                "batch_elapsed_seconds",
                "batch_speed_raw",
                "seconds_per_iteration",
                "iterations_per_second",
                "status",
                "error_type",
                "error_message",
                "duration_ms",
                "summary_chars",
                "abstract_chars",
                "conclusions_chars",
                "figure_count",
                "toc_count",
                "content_cached",
                "parser_version",
                "log_file",
            ],
        )

    _write_markdown_summary(report_md, summary_rows, log_events)

    print(f"summary_csv={summary_csv}")
    print(f"buckets_csv={buckets_csv}")
    print(f"report_md={report_md}")
    if log_events:
        print(f"log_csv={log_csv}")
        print(f"log_events={len(log_events)}")
    else:
        print("log_csv=not_generated")
        print("log_events=0")
    print(f"sources={len(summary_rows)}")


if __name__ == "__main__":
    main()
