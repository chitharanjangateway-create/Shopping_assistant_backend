"""Dataset preparation and validation script for product review sentiment training.

Labeling Policy Note:
    When adapting external e-commerce datasets (e.g., Amazon or Kaggle reviews) that
    only provide numerical star ratings without explicit text sentiment labels:
        - rating >= 4 -> Positive
        - rating == 3 -> Neutral
        - rating <= 2 -> Negative
    Note: Rating-derived labels are a heuristic and may not always match the
    nuanced sentiment expressed in the review text itself.
"""

import os
import sys
import pandas as pd

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ml.preprocess import ensure_nltk_resources, preprocess_dataframe  # noqa: E402

DEFAULT_DATASET_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "product_reviews.csv")


def prepare_dataset(input_path=DEFAULT_DATASET_PATH, output_path=None):
    """Load, validate, clean, and summarize a product review CSV dataset."""
    ensure_nltk_resources(download_if_missing=False)

    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Dataset file not found: {input_path}")

    raw_df = pd.read_csv(input_path)
    print(f"[INFO] Loaded raw rows: {len(raw_df)} from {input_path}")

    # Support common external Kaggle/Amazon column aliases if importing external CSVs
    rename_map = {}
    if "reviews.text" in raw_df.columns and "review_text" not in raw_df.columns:
        rename_map["reviews.text"] = "review_text"
    if "Text" in raw_df.columns and "review_text" not in raw_df.columns:
        rename_map["Text"] = "review_text"
    if "reviews.rating" in raw_df.columns and "rating" not in raw_df.columns:
        rename_map["reviews.rating"] = "rating"
    if "Score" in raw_df.columns and "rating" not in raw_df.columns:
        rename_map["Score"] = "rating"
    if rename_map:
        raw_df = raw_df.rename(columns=rename_map)

    cleaned_df = preprocess_dataframe(raw_df)
    print(f"[INFO] Preprocessed valid unique rows: {len(cleaned_df)}")
    print("[INFO] Class distribution:")
    for label, count in cleaned_df["sentiment_label"].value_counts().items():
        print(f"  - {label}: {count}")

    if output_path:
        cleaned_df.to_csv(output_path, index=False)
        print(f"[OK] Saved prepared dataset to {output_path}")

    return cleaned_df


if __name__ == "__main__":
    prepare_dataset()
