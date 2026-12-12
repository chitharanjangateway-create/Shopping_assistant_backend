"""Train and evaluate SVM, Naïve Bayes, VADER benchmark, and Fake Review Random Forest models."""

import json
import os
import sys
from datetime import datetime, timezone
import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ml.fake_review_detector import train_fake_review_model  # noqa: E402
from ml.preprocess import ensure_nltk_resources, preprocess_dataframe  # noqa: E402

ML_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATASET_PATH = os.path.join(ML_DIR, "dataset", "product_reviews.csv")
MODELS_DIR = os.path.join(ML_DIR, "models")
SVM_MODEL_PATH = os.path.join(MODELS_DIR, "svm_model.pkl")
NB_MODEL_PATH = os.path.join(MODELS_DIR, "nb_model.pkl")
VECTORIZER_PATH = os.path.join(MODELS_DIR, "tfidf_vectorizer.pkl")
METRICS_PATH = os.path.join(MODELS_DIR, "model_metrics.json")

CLASS_ORDER = ["Positive", "Neutral", "Negative"]
MODEL_VERSION = "svm-linear-tfidf-v1.0"


def _compute_metrics(y_true, y_pred):
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "f1Score": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
    }


def train_and_evaluate(dataset_path=DEFAULT_DATASET_PATH, test_size=0.2, random_state=42):
    """Train SVM + Naïve Bayes on training split and benchmark against VADER on held-out test split."""
    ensure_nltk_resources(download_if_missing=False)

    if not os.path.exists(dataset_path):
        raise FileNotFoundError(f"Training dataset not found at: {dataset_path}")

    raw_df = pd.read_csv(dataset_path)
    df = preprocess_dataframe(raw_df)

    X_clean = df["cleaned_text"].values
    X_raw = df["review_text"].values
    y = df["sentiment_label"].values

    X_train, X_test, X_raw_train, X_raw_test, y_train, y_test = train_test_split(
        X_clean,
        X_raw,
        y,
        test_size=test_size,
        random_state=random_state,
        stratify=y,
    )

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=5000,
        sublinear_tf=True,
        min_df=1,
    )
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    # 1. Support Vector Machine (LinearSVC)
    svm_model = LinearSVC(
        C=1.0,
        class_weight="balanced",
        random_state=random_state,
        max_iter=3000,
    )
    svm_model.fit(X_train_vec, y_train)
    svm_pred = svm_model.predict(X_test_vec)
    svm_scores = _compute_metrics(y_test, svm_pred)

    # 2. Multinomial Naïve Bayes (benchmark comparison from PICO)
    nb_model = MultinomialNB(alpha=0.5)
    nb_model.fit(X_train_vec, y_train)
    nb_pred = nb_model.predict(X_test_vec)
    nb_scores = _compute_metrics(y_test, nb_pred)

    # 3. VADER & TextBlob benchmarks on the exact same held-out test texts
    vader_scores = None
    try:
        from nltk.sentiment.vader import SentimentIntensityAnalyzer

        sia = SentimentIntensityAnalyzer()
        vader_pred = []
        for text in X_raw_test:
            comp = sia.polarity_scores(str(text))["compound"]
            if comp >= 0.05:
                vader_pred.append("Positive")
            elif comp <= -0.05:
                vader_pred.append("Negative")
            else:
                vader_pred.append("Neutral")
        vader_scores = _compute_metrics(y_test, vader_pred)
    except Exception:
        pass

    textblob_scores = None
    try:
        from textblob import TextBlob

        tb_pred = []
        for text in X_raw_test:
            pol = TextBlob(str(text)).sentiment.polarity
            if pol > 0.05:
                tb_pred.append("Positive")
            elif pol < -0.05:
                tb_pred.append("Negative")
            else:
                tb_pred.append("Neutral")
        textblob_scores = _compute_metrics(y_test, tb_pred)
    except Exception:
        pass

    cm = confusion_matrix(y_test, svm_pred, labels=CLASS_ORDER).tolist()
    report = classification_report(y_test, svm_pred, labels=CLASS_ORDER, output_dict=True, zero_division=0)

    os.makedirs(MODELS_DIR, exist_ok=True)
    joblib.dump(svm_model, SVM_MODEL_PATH)
    joblib.dump(nb_model, NB_MODEL_PATH)
    joblib.dump(vectorizer, VECTORIZER_PATH)

    # Also train Fake Review Random Forest model
    rf_metrics = train_fake_review_model()

    metrics_payload = {
        "modelVersion": MODEL_VERSION,
        "classifier": "LinearSVC",
        "vectorizer": "TfidfVectorizer(ngram_range=(1,2), max_features=5000)",
        "datasetRows": int(len(df)),
        "trainSamples": int(len(X_train)),
        "testSamples": int(len(X_test)),
        "testSplitRatio": float(test_size),
        "classes": CLASS_ORDER,
        **svm_scores,
        "modelComparison": {
            "SVM (LinearSVC)": svm_scores,
            "Naive Bayes (MultinomialNB)": nb_scores,
            **({"VADER Lexicon": vader_scores} if vader_scores else {}),
            **({"TextBlob NLP": textblob_scores} if textblob_scores else {}),
        },
        "fakeReviewModel": rf_metrics,
        "confusionMatrix": cm,
        "classificationReport": report,
        "trainedAt": datetime.now(timezone.utc).isoformat(),
    }

    with open(METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(metrics_payload, fh, indent=2)

    print(f"[OK] Saved SVM + Naive Bayes + Random Forest artifacts to {MODELS_DIR}")
    print(f"[SVM] {svm_scores}")
    print(f"[NAIVE BAYES] {nb_scores}")
    if vader_scores:
        print(f"[VADER] {vader_scores}")

    return metrics_payload


if __name__ == "__main__":
    train_and_evaluate()
