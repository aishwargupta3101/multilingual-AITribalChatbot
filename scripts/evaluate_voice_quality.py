"""Run offline voice evaluation against JSONL datasets."""
import argparse
import json
from pathlib import Path

from backend.speech.voice_quality_evaluation import (
    evaluate_stt, evaluate_tts, evaluate_voice_conversations, load_jsonl,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("stt", "tts", "conversation"))
    parser.add_argument("input", help="Path to a JSONL evaluation dataset")
    parser.add_argument("--output", help="Optional JSON report path")
    parser.add_argument("--minimum-reviewed-samples", type=int, default=30)
    args = parser.parse_args()

    records = load_jsonl(args.input)
    if args.kind == "stt":
        report = evaluate_stt(records)
    elif args.kind == "tts":
        report = evaluate_tts(records, args.minimum_reviewed_samples)
    else:
        report = evaluate_voice_conversations(records)

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
