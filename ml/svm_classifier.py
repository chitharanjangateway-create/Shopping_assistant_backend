"""SVM sentiment classification inference loader and predictor."""

import json
import os
import joblib
import numpy as np
from ml.preprocess import clean_text

ML_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(ML_DIR, "models")
SVM_MODEL_PATH = os.path.join(MODELS_DIR, "svm_model.pkl")
VECTORIZER_PATH = os.path.join(MODELS_DIR, "tfidf_vectorizer.pkl")
METRICS_PATH = os.path.join(MODELS_DIR, "model_metrics.json")

_svm_model = None
_vectorizer = None
_metrics_cache = None


def load_svm_artifacts(force_reload=False):
    """Load the trained Joblib SVM model and TF-IDF vectorizer into memory, training if missing."""
    global _svm_model, _vectorizer

    if force_reload or _svm_model is None or _vectorizer is None:
        if not os.path.exists(SVM_MODEL_PATH) or not os.path.exists(VECTORIZER_PATH):
            from ml.train_model import train_and_evaluate

            train_and_evaluate()
        if not os.path.exists(SVM_MODEL_PATH) or not os.path.exists(VECTORIZER_PATH):
            raise FileNotFoundError(
                "Trained SVM artifacts not found. Run 'python ml/train_model.py' first."
            )
        _svm_model = joblib.load(SVM_MODEL_PATH)
        _vectorizer = joblib.load(VECTORIZER_PATH)

    return _svm_model, _vectorizer


def get_model_evaluation(force_reload=False):
    """Return actual evaluation metrics saved during SVM model training."""
    global _metrics_cache

    if force_reload or _metrics_cache is None:
        if not os.path.exists(METRICS_PATH):
            from ml.train_model import train_and_evaluate

            train_and_evaluate()
        if not os.path.exists(METRICS_PATH):
            raise FileNotFoundError(
                "Model evaluation metrics not found. Run 'python ml/train_model.py' first."
            )
        with open(METRICS_PATH, "r", encoding="utf-8") as fh:
            _metrics_cache = json.load(fh)

    return _metrics_cache


def predict_svm_sentiment(review_text):
    """Predict Positive, Neutral, or Negative sentiment using the trained SVM model."""
    if not isinstance(review_text, str) or not review_text.strip():
        raise ValueError("Review text must be a non-empty string.")

    model, vectorizer = load_svm_artifacts()
    cleaned = clean_text(review_text)
    if not cleaned:
        cleaned = review_text.strip().lower()

    features = vectorizer.transform([cleaned])
    predicted_label = str(model.predict(features)[0])

    raw_scores = model.decision_function(features)
    classes = [str(c) for c in model.classes_]

    if raw_scores.ndim == 1:
        # Binary fallback if ever trained with 2 classes
        score_val = float(raw_scores[0])
        decision_scores = {classes[0]: round(-score_val, 4), classes[1]: round(score_val, 4)}
        margin_score = abs(score_val)
    else:
        scores_row = raw_scores[0]
        decision_scores = {
            cls: round(float(val), 4) for cls, val in zip(classes, scores_row)
        }
        pred_idx = classes.index(predicted_label)
        margin_score = float(scores_row[pred_idx])

    # Softmax over decision margins for an intuitive relative confidence indicator (0-1)
    score_values = np.array(list(decision_scores.values()), dtype=float)
    exp_scores = np.exp(score_values - np.max(score_values))
    probs = exp_scores / np.sum(exp_scores)
    relative_confidence = round(float(np.max(probs)), 4)

    return {
        "sentiment": predicted_label,
        "decisionScore": round(margin_score, 4),
        "confidence": relative_confidence,
        "scoreType": "LinearSVC decision margin & softmax-normalized confidence",
        "decisionScores": decision_scores,
        "cleanedText": cleaned,
        "modelVersion": "svm-linear-tfidf-v1.0",
    }
