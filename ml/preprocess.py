"""NLP text preprocessing utilities for product review sentiment classification."""

import re
import nltk
import pandas as pd
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer

VALID_SENTIMENT_LABELS = {"Positive", "Negative", "Neutral"}

NEGATION_WORDS = {
    "no",
    "not",
    "nor",
    "never",
    "neither",
    "none",
    "nothing",
    "nowhere",
    "hardly",
    "barely",
    "scarcely",
    "without",
    "lack",
    "lacking",
}

CONTRACTIONS = {
    "ain't": "is not",
    "aren't": "are not",
    "can't": "cannot",
    "couldn't": "could not",
    "didn't": "did not",
    "doesn't": "does not",
    "don't": "do not",
    "hadn't": "had not",
    "hasn't": "has not",
    "haven't": "have not",
    "isn't": "is not",
    "mightn't": "might not",
    "mustn't": "must not",
    "needn't": "need not",
    "shouldn't": "should not",
    "wasn't": "was not",
    "weren't": "were not",
    "won't": "will not",
    "wouldn't": "would not",
    "it's": "it is",
    "i'm": "i am",
    "i've": "i have",
    "i'll": "i will",
    "that's": "that is",
    "there's": "there is",
    "they're": "they are",
    "we're": "we are",
    "you're": "you are",
}

FALLBACK_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
    "for", "from", "had", "has", "have", "he", "her", "hers", "him", "his",
    "i", "if", "in", "into", "is", "it", "its", "itself", "me", "my",
    "of", "on", "or", "our", "ours", "she", "so", "that", "the", "their",
    "them", "then", "there", "these", "they", "this", "those", "to", "was",
    "we", "were", "what", "when", "where", "which", "who", "will", "with",
    "you", "your", "yours",
}

HTML_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+|www\.\S+")
NON_ALPHA_RE = re.compile(r"[^a-z\s]")
MULTI_SPACE_RE = re.compile(r"\s+")

_stop_words_cache = None
_lemmatizer_cache = None


def ensure_nltk_resources(download_if_missing=True):
    """Ensure NLTK corpora required for preprocessing and VADER are available."""
    resources = [
        (["corpora/stopwords", "corpora/stopwords.zip"], "stopwords"),
        (["corpora/wordnet", "corpora/wordnet.zip"], "wordnet"),
        (["sentiment/vader_lexicon", "sentiment/vader_lexicon.zip"], "vader_lexicon"),
    ]
    for paths, name in resources:
        found = False
        for path in paths:
            try:
                nltk.data.find(path)
                found = True
                break
            except LookupError:
                continue
        if not found and download_if_missing:
            try:
                nltk.download(name, quiet=True)
            except Exception:
                pass


def _get_stopwords():
    global _stop_words_cache
    if _stop_words_cache is None:
        try:
            words = set(stopwords.words("english"))
        except LookupError:
            words = set(FALLBACK_STOPWORDS)
        # Preserve negation tokens because they flip sentiment polarity
        _stop_words_cache = words - NEGATION_WORDS
    return _stop_words_cache


def _get_lemmatizer():
    global _lemmatizer_cache
    if _lemmatizer_cache is None:
        try:
            lem = WordNetLemmatizer()
            lem.lemmatize("testing")
            _lemmatizer_cache = lem
        except LookupError:
            _lemmatizer_cache = False
    return _lemmatizer_cache if _lemmatizer_cache is not False else None


def expand_contractions(text):
    """Expand common English contractions before stripping punctuation."""
    for contraction, expansion in CONTRACTIONS.items():
        text = re.sub(rf"\b{re.escape(contraction)}\b", expansion, text)
    return text


def clean_text(text, remove_stopwords=True, use_lemmatization=True):
    """Clean and normalize a single product review string for TF-IDF / SVM."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ""

    cleaned = str(text).strip().lower()
    if not cleaned:
        return ""

    cleaned = HTML_TAG_RE.sub(" ", cleaned)
    cleaned = URL_RE.sub(" ", cleaned)
    cleaned = expand_contractions(cleaned)
    cleaned = NON_ALPHA_RE.sub(" ", cleaned)
    cleaned = MULTI_SPACE_RE.sub(" ", cleaned).strip()

    if not cleaned:
        return ""

    tokens = cleaned.split()

    if remove_stopwords:
        stop_words = _get_stopwords()
        tokens = [tok for tok in tokens if tok not in stop_words and len(tok) > 1]

    if use_lemmatization and tokens:
        lemmatizer = _get_lemmatizer()
        if lemmatizer is not None:
            tokens = [lemmatizer.lemmatize(tok) for tok in tokens]

    return " ".join(tokens)


def normalize_sentiment_label(label, rating=None):
    """Normalize sentiment label or derive one from rating when explicitly missing."""
    if isinstance(label, str):
        normalized = label.strip().capitalize()
        if normalized in VALID_SENTIMENT_LABELS:
            return normalized

    if rating is not None and not pd.isna(rating):
        try:
            score = float(rating)
            if score >= 4.0:
                return "Positive"
            if score <= 2.0:
                return "Negative"
            return "Neutral"
        except (TypeError, ValueError):
            pass

    return None


def preprocess_dataframe(df):
    """Validate, clean, and preprocess a review DataFrame for SVM training."""
    if df is None or df.empty:
        raise ValueError("Dataset is empty.")

    working = df.copy()
    working.columns = [str(col).strip() for col in working.columns]

    if "review_text" not in working.columns:
        raise ValueError("Dataset must contain a 'review_text' column.")

    # Handle missing review text
    working["review_text"] = working["review_text"].astype(str).str.strip()
    working = working[working["review_text"].notna() & (working["review_text"] != "") & (working["review_text"].str.lower() != "nan")]

    # Normalize or derive sentiment_label
    has_label = "sentiment_label" in working.columns
    has_rating = "rating" in working.columns
    if not has_label and not has_rating:
        raise ValueError("Dataset must contain 'sentiment_label' or 'rating'.")

    working["sentiment_label"] = [
        normalize_sentiment_label(
            row.get("sentiment_label") if has_label else None,
            row.get("rating") if has_rating else None,
        )
        for _, row in working.iterrows()
    ]
    working = working[working["sentiment_label"].isin(VALID_SENTIMENT_LABELS)]

    # Clean text and drop empty post-preprocessing rows
    working["cleaned_text"] = working["review_text"].apply(clean_text)
    working = working[working["cleaned_text"].str.len() > 0]

    # Deduplicate identical review texts to prevent train/test leakage
    working = working.drop_duplicates(subset=["review_text"]).reset_index(drop=True)

    return working
