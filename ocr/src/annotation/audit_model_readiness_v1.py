
from pathlib import Path
from collections import Counter, defaultdict
import csv
import statistics

from PIL import Image

OCR_ROOT = Path(__file__).resolve().parents[2]

SPLIT_DIR = (
    OCR_ROOT / "data" / "processed" / "ocr_line_crops"
    / "document_split_v2"
)

OUTPUT_DIR = (
    OCR_ROOT / "reports" / "annotation"
    / "model_readiness_v1"
)

SPLITS = {
    "train": "train_manifest_v2.csv",
    "validation": "validation_manifest_v2.csv",
    "test": "test_manifest_v2.csv",
}

EXPECTED_COUNTS = {
    "train": 484,
    "validation": 114,
    "test": 151,
}

EXPECTED_TOTAL = 749


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def write_csv(path, columns, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    print("=" * 65)
    print("OCR MODEL READINESS AUDIT V1")
    print("=" * 65)

    if OUTPUT_DIR.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT_DIR}. "
            "Choose a new version rather than overwriting it."
        )

    all_rows = []
    split_documents = {}
    split_keys = {}
    character_counts = Counter()
    label_lengths = []
    crop_widths = []
    crop_heights = []
    crop_details = []
    errors = []
    warnings = []

    OUTPUT_DIR.mkdir(parents=True)

    for split_name, filename in SPLITS.items():
        manifest_path = SPLIT_DIR / filename

        if not manifest_path.is_file():
            raise FileNotFoundError(manifest_path)

        columns, rows = read_csv(manifest_path)

        required = {
            "document_id",
            "ocr_line_id",
            "crop_path",
            "ground_truth_text",
        }

        missing_columns = required - set(columns)

        if missing_columns:
            raise ValueError(
                f"{filename} is missing columns: {missing_columns}"
            )

        if len(rows) != EXPECTED_COUNTS[split_name]:
            errors.append(
                f"{split_name}: expected {EXPECTED_COUNTS[split_name]} "
                f"rows, found {len(rows)}"
            )

        keys = set()
        documents = set()

        for row in rows:
            document_id = row["document_id"]
            line_id = row["ocr_line_id"]
            text = row["ground_truth_text"]
            crop_path = Path(row["crop_path"])

            key = (document_id, line_id)

            if key in keys:
                errors.append(
                    f"Duplicate line in {split_name}: {key}"
                )
            keys.add(key)
            documents.add(document_id)

            if not text or not text.strip():
                errors.append(
                    f"Empty ground truth in {split_name}: {key}"
                )
                continue

            if not crop_path.is_file():
                errors.append(
                    f"Missing crop in {split_name}: {crop_path}"
                )
                continue

            try:
                with Image.open(crop_path) as image:
                    width, height = image.size
                    image_format = image.format
                    image_mode = image.mode
                    image.verify()

                crop_widths.append(width)
                crop_heights.append(height)
                label_lengths.append(len(text))
                character_counts.update(text)

                crop_details.append({
                    "split": split_name,
                    "document_id": document_id,
                    "ocr_line_id": line_id,
                    "ground_truth_text": text,
                    "label_length": len(text),
                    "crop_width": width,
                    "crop_height": height,
                    "aspect_ratio": round(width / height, 3),
                    "image_format": image_format,
                    "image_mode": image_mode,
                    "crop_path": str(crop_path),
                })

            except Exception as exc:
                errors.append(
                    f"Image read error for {key}: {exc}"
                )

        split_documents[split_name] = documents
        split_keys[split_name] = keys
        all_rows.extend(rows)

    # Check document-level separation.
    split_names = list(SPLITS)

    for i in range(len(split_names)):
        for j in range(i + 1, len(split_names)):
            first = split_names[i]
            second = split_names[j]

            overlap = (
                split_documents[first] &
                split_documents[second]
            )

            if overlap:
                errors.append(
                    f"Document leakage between {first} and {second}: "
                    f"{sorted(overlap)}"
                )

    # Check complete and unique coverage.
    all_keys = []

    for keys in split_keys.values():
        all_keys.extend(keys)

    if len(all_keys) != EXPECTED_TOTAL:
        errors.append(
            f"Expected {EXPECTED_TOTAL} total split rows, "
            f"found {len(all_keys)}"
        )

    if len(set(all_keys)) != len(all_keys):
        errors.append("Duplicate document/line keys across splits")

    # Character frequency.
    character_rows = [
        {
            "character": repr(character),
            "unicode_codepoint": f"U+{ord(character):04X}",
            "frequency": count,
        }
        for character, count in character_counts.most_common()
    ]

    write_csv(
        OUTPUT_DIR / "character_frequency_v1.csv",
        ["character", "unicode_codepoint", "frequency"],
        character_rows,
    )

    write_csv(
        OUTPUT_DIR / "crop_details_v1.csv",
        [
            "split",
            "document_id",
            "ocr_line_id",
            "ground_truth_text",
            "label_length",
            "crop_width",
            "crop_height",
            "aspect_ratio",
            "image_format",
            "image_mode",
            "crop_path",
        ],
        crop_details,
    )

    # Summary report.
    report = [
        "OCR MODEL READINESS REPORT V1",
        "=" * 65,
        "",
        "SPLIT COUNTS",
    ]

    for split_name in SPLITS:
        report.append(
            f"{split_name}: {len(split_keys[split_name])} rows"
        )
        report.append(
            f"  Documents: {sorted(split_documents[split_name])}"
        )

    report.extend([
        "",
        "DATASET TOTALS",
        f"Total rows: {len(all_rows)}",
        f"Unique document/line keys: {len(set(all_keys))}",
        f"Readable crop images: {len(crop_details)}",
        f"Unique characters: {len(character_counts)}",
        f"Total character instances: {sum(character_counts.values())}",
        "",
        "LABEL LENGTHS",
    ])

    if label_lengths:
        report.extend([
            f"Minimum: {min(label_lengths)}",
            f"Median: {statistics.median(label_lengths)}",
            f"Maximum: {max(label_lengths)}",
            f"Mean: {statistics.mean(label_lengths):.2f}",
        ])

    report.extend([
        "",
        "CROP DIMENSIONS",
    ])

    if crop_widths and crop_heights:
        report.extend([
            f"Width min/median/max: "
            f"{min(crop_widths)}/"
            f"{statistics.median(crop_widths)}/"
            f"{max(crop_widths)}",
            f"Height min/median/max: "
            f"{min(crop_heights)}/"
            f"{statistics.median(crop_heights)}/"
            f"{max(crop_heights)}",
        ])

    report.extend([
        "",
        "VALIDATION ERRORS",
        *(errors if errors else ["None"]),
        "",
        "WARNINGS",
        *(warnings if warnings else ["None"]),
        "",
        "NOTE",
        "This audit checks data structure and image readability.",
        "It does not prove that every transcription is correct.",
    ])

    report_path = OUTPUT_DIR / "model_readiness_report_v1.txt"
    report_path.write_text("\n".join(report), encoding="utf-8")

    print(f"\nTotal split rows: {len(all_rows)}")
    print(f"Readable images: {len(crop_details)}")
    print(f"Unique characters: {len(character_counts)}")
    print(f"Validation errors: {len(errors)}")

    print("\nOUTPUTS")
    print(report_path)
    print(OUTPUT_DIR / "character_frequency_v1.csv")
    print(OUTPUT_DIR / "crop_details_v1.csv")

    if errors:
        print("\nAUDIT FAILED. Resolve the errors before model training.")
        raise SystemExit(1)

    print("\nAUDIT PASSED.")
    print("Document-level separation and image checks passed.")


if __name__ == "__main__":
    main()
