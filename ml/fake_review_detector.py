"""TF-IDF + Random Forest fake/spam review detection and Trust Score calculation."""

import json
import os
import re
from datetime import datetime, timezone
import joblib
import numpy as np
import pandas as pd
from scipy.sparse import hstack
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split

ML_DIR = os.path.dirname(os.path.abspath(__file__))
FAKE_DATASET_PATH = os.path.join(ML_DIR, "dataset", "fake_reviews.csv")
MODELS_DIR = os.path.join(ML_DIR, "models")
RF_MODEL_PATH = os.path.join(MODELS_DIR, "fake_review_rf.pkl")
RF_VECTORIZER_PATH = os.path.join(MODELS_DIR, "fake_review_tfidf.pkl")
RF_METRICS_PATH = os.path.join(MODELS_DIR, "fake_review_metrics.json")

_rf_model = None
_rf_vectorizer = None
_rf_metrics = None


def _extract_behavioral_features(texts):
    """Extract numeric spam/authenticity heuristics for each review string."""
    rows = []
    for raw in texts:
        text = str(raw or "").strip()
        words = re.findall(r"[a-zA-Z0-9]+", text.lower())
        word_count = max(1, len(words))
        unique_ratio = len(set(words)) / word_count
        exclamations = text.count("!")
        alpha_chars = [c for c in text if c.isalpha()]
        upper_ratio = (
            sum(1 for c in alpha_chars if c.isupper()) / max(1, len(alpha_chars))
        )
        digit_count = sum(1 for c in text if c.isdigit())
        promo_hits = len(
            re.findall(
                r"\b(buy now|must buy|five star|5 star|promo|coupon|click link|100%|a\+\+|scammer|fraud)\b",
                text.lower(),
            )
        )
        rows.append(
            [
                float(word_count),
                float(unique_ratio),
                float(exclamations),
                float(upper_ratio),
                float(digit_count),
                float(promo_hits),
            ]
        )
    return np.array(rows, dtype=float)


def train_fake_review_model(dataset_path=FAKE_DATASET_PATH, test_size=0.2, random_state=42):
    """Train and evaluate a TF-IDF + Random Forest fake/spam review classifier."""
    if not os.path.exists(dataset_path):
        raise FileNotFoundError(f"Fake review dataset not found at: {dataset_path}")

    df = pd.read_csv(dataset_path).dropna(subset=["review_text", "label"]).drop_duplicates(subset=["review_text"])
    X_text = df["review_text"].astype(str).values
    y = df["label"].astype(str).str.strip().values

    X_train, X_test, y_train, y_test = train_test_split(
        X_text, y, test_size=test_size, random_state=random_state, stratify=y
    )

    vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=3000, lowercase=True)
    X_train_tfidf = vectorizer.fit_transform(X_train)
    X_test_tfidf = vectorizer.transform(X_test)

    X_train_beh = _extract_behavioral_features(X_train)
    X_test_beh = _extract_behavioral_features(X_test)

    X_train_comb = hstack([X_train_tfidf, X_train_beh])
    X_test_comb = hstack([X_test_tfidf, X_test_beh])

    rf_model = RandomForestClassifier(
        n_estimators=150,
        max_depth=16,
        class_weight="balanced",
        random_state=random_state,
    )
    rf_model.fit(X_train_comb, y_train)

    y_pred = rf_model.predict(X_test_comb)

    metrics = {
        "modelVersion": "rf-tfidf-fake-review-v1.0",
        "algorithm": "RandomForestClassifier + TF-IDF + Behavioral Features",
        "datasetRows": int(len(df)),
        "trainSamples": int(len(X_train)),
        "testSamples": int(len(X_test)),
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
        "f1Score": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
        "trainedAt": datetime.now(timezone.utc).isoformat(),
    }

    os.makedirs(MODELS_DIR, exist_ok=True)
    joblib.dump(rf_model, RF_MODEL_PATH)
    joblib.dump(vectorizer, RF_VECTORIZER_PATH)
    with open(RF_METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2)

    print(
        f"[FAKE-REVIEW RF] Train={len(X_train)}, Test={len(X_test)} | "
        f"Accuracy={metrics['accuracy']}, F1={metrics['f1Score']}"
    )
    return metrics


def load_fake_review_artifacts(force_reload=False):
    """Lazy-load trained Random Forest fake review detector artifacts."""
    global _rf_model, _rf_vectorizer
    if force_reload or _rf_model is None or _rf_vectorizer is None:
        if not os.path.exists(RF_MODEL_PATH) or not os.path.exists(RF_VECTORIZER_PATH):
            train_fake_review_model()
        _rf_model = joblib.load(RF_MODEL_PATH)
        _rf_vectorizer = joblib.load(RF_VECTORIZER_PATH)
    return _rf_model, _rf_vectorizer


def get_fake_review_metrics():
    """Return saved Random Forest fake review model evaluation metrics."""
    global _rf_metrics
    if _rf_metrics is None:
        if not os.path.exists(RF_METRICS_PATH):
            train_fake_review_model()
        with open(RF_METRICS_PATH, "r", encoding="utf-8") as fh:
            _rf_metrics = json.load(fh)
    return _rf_metrics


def detect_fake_review(review_text):
    """Classify a single review as Genuine or Fake/Spam with probability scores."""
    if not isinstance(review_text, str) or not review_text.strip():
        raise ValueError("Review text must be non-empty.")

    model, vectorizer = load_fake_review_artifacts()
    cleaned = review_text.strip()
    tfidf_feat = vectorizer.transform([cleaned])
    beh_feat = _extract_behavioral_features([cleaned])
    combined = hstack([tfidf_feat, beh_feat])

    probs = model.predict_proba(combined)[0]
    classes = [str(c) for c in model.classes_]
    prob_map = {cls: round(float(p), 4) for cls, p in zip(classes, probs)}

    genuine_prob = prob_map.get("Genuine", 0.5)
    fake_prob = prob_map.get("Fake", 0.5)
    is_fake = fake_prob >= 0.55

    return {
        "label": "Fake / Spam" if is_fake else "Genuine",
        "isFake": bool(is_fake),
        "genuineProbability": genuine_prob,
        "fakeProbability": fake_prob,
        "trustContribution": round(genuine_prob * 100.0, 2),
        "modelVersion": "rf-tfidf-fake-review-v1.0",
    }


def compute_product_trust_score(review_texts):
    """Analyze a list of reviews and return genuine vs fake counts and overall Trust Score (0-100)."""
    if not review_texts:
        return {
            "trustScore": 60.0,
            "totalAnalyzed": 0,
            "genuineCount": 0,
            "fakeCount": 0,
            "details": [],
            "statusNote": "Baseline neutral trust prior (no reviews available to scan yet).",
        }

    details = []
    genuine_probs = []
    genuine_count = 0
    fake_count = 0

    for text in review_texts:
        cleaned = str(text or "").strip()
        if len(cleaned) < 3:
            continue
        res = detect_fake_review(cleaned)
        genuine_probs.append(res["genuineProbability"])
        if res["isFake"]:
            fake_count += 1
        else:
            genuine_count += 1
        details.append({"reviewText": cleaned, **res})

    total = len(details)
    if total == 0:
        return {
            "trustScore": 60.0,
            "totalAnalyzed": 0,
            "genuineCount": 0,
            "fakeCount": 0,
            "details": [],
            "statusNote": "Baseline neutral trust prior (no valid reviews scanned).",
        }

    avg_genuine = (sum(genuine_probs) / total) * 100.0
    # Bayesian smoothing for very small review counts toward 65 neutral prior
    smoothed_trust = ((total * avg_genuine) + (2 * 65.0)) / (total + 2)

    return {
        "trustScore": round(max(0.0, min(100.0, smoothed_trust)), 2),
        "totalAnalyzed": total,
        "genuineCount": genuine_count,
        "fakeCount": fake_count,
        "details": details,
        "statusNote": f"Scanned {total} review(s) using TF-IDF + Random Forest.",
    }
