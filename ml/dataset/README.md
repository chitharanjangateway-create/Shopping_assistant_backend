# Product Review Dataset

## Schema
`product_reviews.csv` uses the following columns:
- `product_id`
- `product_name`
- `review_text`
- `rating` (1–5)
- `sentiment_label` (`Positive`, `Negative`, `Neutral`)

## Importing External Datasets (Amazon / Kaggle)
1. Download a public product reviews CSV (for example, Kaggle Amazon Consumer Reviews or E-Commerce Reviews).
2. Place the CSV in `backend/ml/dataset/`.
3. Run `prepare_dataset.py` to normalize column names (`review_text`, `rating`), clean text, handle missing values, and verify class distribution:
   ```powershell
   backend\venv\Scripts\python.exe backend\ml\dataset\prepare_dataset.py
   ```

## Labeling Policy Note
If your external dataset only contains numeric star ratings (`1`–`5`) and lacks explicit `sentiment_label` values, `preprocess.py` applies:
- `rating >= 4` &rarr; `Positive`
- `rating == 3` &rarr; `Neutral`
- `rating <= 2` &rarr; `Negative`

Keep in mind that rating-derived labels are an approximation and may occasionally diverge from the actual sentiment expressed in the review text (for example, mixed feedback with a 4-star rating).
