
from pathlib import Path
import csv
import shutil

# ============================================================
# PATHS
# ============================================================

OCR_ROOT = Path(__file__).resolve().parents[2]

ANNOTATION_V3 = (
    OCR_ROOT / "data" / "annotations" / "ocr_validation"
    / "v3" / "consolidated_annotations_v3.csv"
)

CROP_MANIFEST_V3 = (
    OCR_ROOT / "data" / "processed" / "ocr_line_crops"
    / "final_v3" / "final_crop_manifest_v3.csv"
)

CROP_IMAGES_V3 = (
    OCR_ROOT / "data" / "processed" / "ocr_line_crops"
    / "final_v3" / "images"
)

SPLIT_V1 = (
    OCR_ROOT / "data" / "processed" / "ocr_line_crops"
    / "document_split_v1"
)

ANNOTATION_V4_DIR = (
    OCR_ROOT / "data" / "annotations"
    / "ocr_validation" / "v4"
)

CROP_V4_DIR = (
    OCR_ROOT / "data" / "processed"
    / "ocr_line_crops" / "final_v4"
)

SPLIT_V2_DIR = (
    OCR_ROOT / "data" / "processed"
    / "ocr_line_crops" / "document_split_v2"
)

# ============================================================
# EXACT CORRECTIONS
# ============================================================

DOCUMENT_ID = "2061828225"

CORRECTIONS = {
    "Page1_Block1_l1": {
        "old": "I D E N T I A L",
        "new": "IDENTIAL",
    },
    "Page1_Block2_l1": {
        "old": "C O N F",
        "new": "CONF",
    },
    "Page1_Block6_l1": {
        "old": "N T I A L",
        "new": "NTIAL",
    },
}

EXPECTED_TOTAL_ANNOTATIONS = 937
EXPECTED_CLEAN_CROPS = 749

SPLIT_FILES = {
    "train": "train_manifest_v1.csv",
    "validation": "validation_manifest_v1.csv",
    "test": "test_manifest_v1.csv",
}

EXPECTED_SPLIT_COUNTS = {
    "train": 484,
    "validation": 114,
    "test": 151,
}

# ============================================================
# HELPER FUNCTIONS
# ============================================================

def read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return reader.fieldnames, rows


def write_csv(path, fieldnames, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def check_file(path):
    if not path.is_file():
        raise FileNotFoundError(f"Required file not found: {path}")


def check_new_folder(path):
    if path.exists():
        raise FileExistsError(
            f"Output already exists: {path}\n"
            "No existing files have been overwritten. "
            "Use a new version if you need to rerun."
        )


# ============================================================
# PRE-FLIGHT CHECKS
# ============================================================

print("=" * 65)
print("CREATE CORRECTED OCR DATASET V4")
print("=" * 65)

required_files = [
    ANNOTATION_V3,
    CROP_MANIFEST_V3,
]

for path in required_files:
    check_file(path)

for split_name, filename in SPLIT_FILES.items():
    check_file(SPLIT_V1 / filename)

if not CROP_IMAGES_V3.is_dir():
    raise FileNotFoundError(
        f"V3 crop image folder not found: {CROP_IMAGES_V3}"
    )

for folder in [ANNOTATION_V4_DIR, CROP_V4_DIR, SPLIT_V2_DIR]:
    check_new_folder(folder)

# ============================================================
# LOAD V3 ANNOTATIONS
# ============================================================

annotation_columns, annotations = read_csv(ANNOTATION_V3)

required_annotation_columns = {
    "document_id",
    "ocr_line_id",
    "ground_truth_text",
}

if not required_annotation_columns.issubset(annotation_columns):
    raise ValueError(
        "Annotation CSV is missing required columns: "
        f"{required_annotation_columns - set(annotation_columns)}"
    )

if len(annotations) != EXPECTED_TOTAL_ANNOTATIONS:
    raise ValueError(
        f"Expected {EXPECTED_TOTAL_ANNOTATIONS} annotations, "
        f"found {len(annotations)}"
    )

# Locate and validate exact correction targets.
target_rows = {}

for row in annotations:
    if row["document_id"] != DOCUMENT_ID:
        continue

    line_id = row["ocr_line_id"]

    if line_id in CORRECTIONS:
        if line_id in target_rows:
            raise ValueError(f"Duplicate correction target: {line_id}")

        target_rows[line_id] = row

if set(target_rows) != set(CORRECTIONS):
    raise ValueError(
        "Could not find all three correction targets. "
        f"Found: {list(target_rows)}"
    )

# ============================================================
# APPLY CORRECTIONS TO A COPY OF V3
# ============================================================

change_log = []

for line_id, correction in CORRECTIONS.items():
    row = target_rows[line_id]

    actual_old_text = row["ground_truth_text"]

    if actual_old_text != correction["old"]:
        raise ValueError(
            f"Unexpected old transcription for {line_id}: "
            f"{actual_old_text!r}"
        )

    row["ground_truth_text"] = correction["new"]

    change_log.append({
        "document_id": DOCUMENT_ID,
        "ocr_line_id": line_id,
        "old_ground_truth_text": correction["old"],
        "new_ground_truth_text": correction["new"],
        "reason": "Removed decorative intra-word letter spacing",
    })

# ============================================================
# LOAD V3 CROP MANIFEST
# ============================================================

crop_columns, crop_rows = read_csv(CROP_MANIFEST_V3)

required_crop_columns = {
    "document_id",
    "ocr_line_id",
    "crop_path",
    "ground_truth_text",
}

if not required_crop_columns.issubset(crop_columns):
    raise ValueError(
        "Crop manifest is missing required columns: "
        f"{required_crop_columns - set(crop_columns)}"
    )

if len(crop_rows) != EXPECTED_CLEAN_CROPS:
    raise ValueError(
        f"Expected {EXPECTED_CLEAN_CROPS} crops, found {len(crop_rows)}"
    )

# Build lookup and verify each target appears exactly once.
crop_lookup = {}

for row in crop_rows:
    key = (row["document_id"], row["ocr_line_id"])

    if key in crop_lookup:
        raise ValueError(f"Duplicate crop manifest key: {key}")

    crop_lookup[key] = row

for line_id, correction in CORRECTIONS.items():
    key = (DOCUMENT_ID, line_id)

    if key not in crop_lookup:
        raise ValueError(f"Target missing from crop manifest: {key}")

    if crop_lookup[key]["ground_truth_text"] != correction["old"]:
        raise ValueError(
            f"Crop manifest transcription mismatch for {line_id}"
        )

# ============================================================
# LOAD AND VALIDATE SPLIT MANIFESTS
# ============================================================

split_data = {}

for split_name, filename in SPLIT_FILES.items():
    columns, rows = read_csv(SPLIT_V1 / filename)

    if len(rows) != EXPECTED_SPLIT_COUNTS[split_name]:
        raise ValueError(
            f"{split_name}: expected {EXPECTED_SPLIT_COUNTS[split_name]} "
            f"rows, found {len(rows)}"
        )

    if not required_crop_columns.issubset(columns):
        raise ValueError(
            f"{split_name} manifest is missing required crop columns"
        )

    split_data[split_name] = {
        "columns": columns,
        "rows": rows,
    }

# ============================================================
# VALIDATE THAT CORRECTIONS BELONG TO TRAINING SET
# ============================================================

train_keys = {
    (row["document_id"], row["ocr_line_id"])
    for row in split_data["train"]["rows"]
}

for line_id in CORRECTIONS:
    if (DOCUMENT_ID, line_id) not in train_keys:
        raise ValueError(
            f"Correction target is not in training split: {line_id}"
        )

for split_name in ["validation", "test"]:
    keys = {
        (row["document_id"], row["ocr_line_id"])
        for row in split_data[split_name]["rows"]
    }

    for line_id in CORRECTIONS:
        if (DOCUMENT_ID, line_id) in keys:
            raise ValueError(
                f"Correction target unexpectedly appears in {split_name}"
            )

# ============================================================
# CREATE OUTPUT FOLDERS
# ============================================================

ANNOTATION_V4_DIR.mkdir(parents=True)
CROP_V4_DIR.mkdir(parents=True)
(CROP_V4_DIR / "images").mkdir()
SPLIT_V2_DIR.mkdir(parents=True)

# ============================================================
# WRITE CORRECTED ANNOTATIONS V4
# ============================================================

write_csv(
    ANNOTATION_V4_DIR / "consolidated_annotations_v4.csv",
    annotation_columns,
    annotations,
)

write_csv(
    ANNOTATION_V4_DIR / "correction_log_v4.csv",
    [
        "document_id",
        "ocr_line_id",
        "old_ground_truth_text",
        "new_ground_truth_text",
        "reason",
    ],
    change_log,
)

# ============================================================
# COPY CROP IMAGES AND BUILD V4 CROP MANIFEST
# ============================================================

v4_image_dir = CROP_V4_DIR / "images"

for row in crop_rows:
    source_crop = Path(row["crop_path"])

    if not source_crop.is_file():
        raise FileNotFoundError(f"Missing source crop: {source_crop}")

    destination_crop = v4_image_dir / source_crop.name

    shutil.copy2(source_crop, destination_crop)

    # Update only the crop path and corrected text.
    row["crop_path"] = str(destination_crop)

    key = (row["document_id"], row["ocr_line_id"])

    if key in {
        (DOCUMENT_ID, line_id) for line_id in CORRECTIONS
    }:
        row["ground_truth_text"] = CORRECTIONS[key[1]]["new"]

write_csv(
    CROP_V4_DIR / "final_crop_manifest_v4.csv",
    crop_columns,
    crop_rows,
)

# ============================================================
# CREATE UPDATED SPLIT MANIFESTS
# ============================================================

for split_name, data in split_data.items():
    rows = data["rows"]

    for row in rows:
        old_path = Path(row["crop_path"])
        new_path = v4_image_dir / old_path.name

        if not new_path.is_file():
            raise FileNotFoundError(
                f"V4 crop missing for split {split_name}: {new_path}"
            )

        row["crop_path"] = str(new_path)

        key = (row["document_id"], row["ocr_line_id"])

        if key in {
            (DOCUMENT_ID, line_id) for line_id in CORRECTIONS
        }:
            row["ground_truth_text"] = CORRECTIONS[key[1]]["new"]

    output_name = {
        "train": "train_manifest_v2.csv",
        "validation": "validation_manifest_v2.csv",
        "test": "test_manifest_v2.csv",
    }[split_name]

    write_csv(
        SPLIT_V2_DIR / output_name,
        data["columns"],
        rows,
    )

# ============================================================
# FINAL VALIDATION
# ============================================================

# Confirm all three corrected labels in v4 annotations.
for line_id, correction in CORRECTIONS.items():
    matching = [
        row for row in annotations
        if row["document_id"] == DOCUMENT_ID
        and row["ocr_line_id"] == line_id
    ]

    if len(matching) != 1:
        raise ValueError(f"Final annotation check failed: {line_id}")

    if matching[0]["ground_truth_text"] != correction["new"]:
        raise ValueError(f"Incorrect final annotation: {line_id}")

# Confirm crop counts and files.
if len(crop_rows) != EXPECTED_CLEAN_CROPS:
    raise ValueError("Final crop manifest count mismatch")

v4_image_count = len(list(v4_image_dir.glob("*.png")))

if v4_image_count != EXPECTED_CLEAN_CROPS:
    raise ValueError(
        f"Expected {EXPECTED_CLEAN_CROPS} V4 images, "
        f"found {v4_image_count}"
    )

# Confirm split counts.
for split_name, data in split_data.items():
    if len(data["rows"]) != EXPECTED_SPLIT_COUNTS[split_name]:
        raise ValueError(f"Final {split_name} split count mismatch")

# Confirm all split images exist.
for split_name, data in split_data.items():
    for row in data["rows"]:
        if not Path(row["crop_path"]).is_file():
            raise FileNotFoundError(
                f"Missing image in {split_name}: {row['crop_path']}"
            )

# ============================================================
# WRITE REPORT
# ============================================================

report = [
    "OCR CORRECTED DATASET V4 REPORT",
    "=" * 60,
    "",
    "SOURCE",
    str(ANNOTATION_V3),
    "",
    "CORRECTIONS",
]

for item in change_log:
    report.append(
        f"{item['ocr_line_id']}: "
        f"{item['old_ground_truth_text']} -> "
        f"{item['new_ground_truth_text']}"
    )

report.extend([
    "",
    "DATASET COUNTS",
    f"Total annotations: {len(annotations)}",
    f"Clean crop images: {v4_image_count}",
    "",
    "DOCUMENT-LEVEL SPLITS",
    f"Training: {len(split_data['train']['rows'])}",
    f"Validation: {len(split_data['validation']['rows'])}",
    f"Testing: {len(split_data['test']['rows'])}",
    "",
    "VALIDATION",
    "All three corrections verified: PASS",
    "Original v3 files preserved: YES",
    "Crop image count verified: PASS",
    "Missing crop images: 0",
    "Document split assignment preserved: YES",
    "",
    "NOTE",
    "Crop pixels and bounding boxes were not modified.",
    "Only the three specified ground-truth labels were corrected.",
])

(CROP_V4_DIR / "dataset_build_report_v4.txt").write_text(
    "\n".join(report),
    encoding="utf-8",
)

print("\n" + "=" * 65)
print("CORRECTED DATASET V4 CREATED SUCCESSFULLY")
print("=" * 65)

print(f"Annotations: {len(annotations)}")
print(f"Corrected labels: {len(change_log)}")
print(f"Crop images: {v4_image_count}")

for split_name, data in split_data.items():
    print(f"{split_name.upper():12}: {len(data['rows'])} crops")

print("\nOUTPUT LOCATIONS")
print(ANNOTATION_V4_DIR)
print(CROP_V4_DIR)
print(SPLIT_V2_DIR)

print("\nAll final validation checks passed.")
print("V3 has not been modified.")
