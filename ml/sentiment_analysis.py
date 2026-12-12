"""NLTK VADER, TextBlob NLP, and combined SVM sentiment analysis."""

from datetime import datetime, timezone
import nltk
from nltk.sentiment.vader import SentimentIntensityAnalyzer
from textblob import TextBlob
from ml.preprocess import ensure_nltk_resources
from ml.svm_classifier import predict_svm_sentiment

_sia_instance = None
VADER_VERSION = "nltk-vader-v1.0"
TEXTBLOB_VERSION = "textblob-v0.20"


def get_vader_analyzer():
    """Return a singleton SentimentIntensityAnalyzer instance."""
    global _sia_instance
    if _sia_instance is None:
        ensure_nltk_resources(download_if_missing=True)
        try:
            _sia_instance = SentimentIntensityAnalyzer()
        except LookupError as exc:
            raise RuntimeError(
                "NLTK 'vader_lexicon' is not installed. Run: python -m nltk.downloader vader_lexicon"
            ) from exc
    return _sia_instance


def classify_vader_compound(compound_score):
    """Classify sentiment using standard VADER compound score thresholds."""
    if compound_score >= 0.05:
        return "Positive"
    if compound_score <= -0.05:
        return "Negative"
    return "Neutral"


def analyze_vader_sentiment(review_text):
    """Analyze emotional polarity of review text using NLTK VADER."""
    if not isinstance(review_text, str) or not review_text.strip():
        raise ValueError("Review text must be a non-empty string.")

    analyzer = get_vader_analyzer()
    scores = analyzer.polarity_scores(review_text.strip())

    compound = round(float(scores["compound"]), 4)
    sentiment = classify_vader_compound(compound)

    return {
        "sentiment": sentiment,
        "positive": round(float(scores["pos"]), 4),
        "negative": round(float(scores["neg"]), 4),
        "neutral": round(float(scores["neu"]), 4),
        "compound": compound,
        "thresholds": {
            "positive": ">= 0.05",
            "negative": "<= -0.05",
            "neutral": "-0.05 < compound < 0.05",
        },
        "version": VADER_VERSION,
    }


def analyze_textblob_sentiment(review_text):
    """Analyze polarity (-1..1) and subjectivity (0..1) using TextBlob NLP."""
    if not isinstance(review_text, str) or not review_text.strip():
        raise ValueError("Review text must be a non-empty string.")

    blob_sent = TextBlob(review_text.strip()).sentiment
    polarity = round(float(blob_sent.polarity), 4)
    subjectivity = round(float(blob_sent.subjectivity), 4)

    if polarity > 0.05:
        label = "Positive"
    elif polarity < -0.05:
        label = "Negative"
    else:
        label = "Neutral"

    return {
        "sentiment": label,
        "polarity": polarity,
        "subjectivity": subjectivity,
        "version": TEXTBLOB_VERSION,
    }


def analyze_review_combined(review_text):
    """Run VADER, TextBlob NLP, and trained SVM classification on a review."""
    vader_result = analyze_vader_sentiment(review_text)
    textblob_result = analyze_textblob_sentiment(review_text)

    svm_result = None
    svm_error = None
    try:
        svm_result = predict_svm_sentiment(review_text)
    except FileNotFoundError as exc:
        svm_error = str(exc)

    consensus = svm_result["sentiment"] if svm_result else vader_result["sentiment"]

    return {
        "reviewText": review_text.strip(),
        "vader": vader_result,
        "textblob": textblob_result,
        "svm": svm_result,
        "svmError": svm_error,
        "consensusSentiment": consensus,
        "analyzedAt": datetime.now(timezone.utc).isoformat(),
    }
