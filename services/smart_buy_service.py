"""SmartBuy AI unified analyzer combining Price Comparison, Sentiment, Fake Review Trust, Price Prediction, and Buying Decision."""

from concurrent.futures import ThreadPoolExecutor
import os
import re
from ml.fake_review_detector import compute_product_trust_score
from ml.price_predictor import predict_next_7_days
from models.product_model import ProductModel
from models.review_model import ReviewModel
from services.external_product_service import (
    ExternalProductService,
    build_multi_store_search_links,
)
from services.product_service import ProductService
from utils.validators import validate_object_id_param


class SmartBuyService:
    """Orchestrates all 5 PICO AI capabilities into a transparent buying decision report."""

    @staticmethod
    def _compute_value_score_and_decision(
        current_price,
        avg_30d_price,
        positive_pct,
        trust_score,
        price_prediction,
        compare_prices=None,
    ):
        """Compute 0-100 Value Score and BUY NOW / CONSIDER / WAIT FOR SALE decision."""
        anchor_price = float(current_price or 0.0)
        avg_hist = float(avg_30d_price or anchor_price or 1.0)

        # 1. Price Deal Score (35%)
        if anchor_price <= 0:
            price_deal_score = 55.0
        else:
            ratio_vs_hist = (avg_hist - anchor_price) / max(1.0, avg_hist)
            price_deal_score = 70.0 + (ratio_vs_hist * 150.0)
            if compare_prices:
                valid_other = [float(p) for p in compare_prices if float(p) > 0]
                if valid_other and anchor_price <= min(valid_other):
                    price_deal_score += 12.0
            price_deal_score = max(15.0, min(100.0, price_deal_score))

        # 2. Sentiment Score (25%)
        sentiment_score = max(0.0, min(100.0, float(positive_pct or 50.0)))

        # 3. Genuine Trust Score (20%)
        trust_component = max(0.0, min(100.0, float(trust_score or 60.0)))

        # 4. 7-Day Price Prediction Score (20%)
        expected_change = float(price_prediction.get("expectedChangePct", 0.0))
        # Rising price -> better to buy now; dropping price -> better to wait for sale
        prediction_score = max(15.0, min(100.0, 68.0 + (expected_change * 4.0)))

        value_score = round(
            0.35 * price_deal_score
            + 0.25 * sentiment_score
            + 0.20 * trust_component
            + 0.20 * prediction_score,
            2,
        )
        value_score = max(0.0, min(100.0, value_score))

        trend = price_prediction.get("trend", "Stable")
        if trend == "Dropping" or (expected_change <= -2.5 and value_score < 78):
            decision = "WAIT FOR SALE"
            reason = (
                f"Predicted 7-day price trend is {trend} ({expected_change:+.1f}%). "
                "Waiting a few days could save money."
            )
        elif value_score >= 70.0 and trust_component >= 55.0:
            decision = "BUY NOW"
            reason = (
                f"Strong Value Score ({value_score:.0f}/100) backed by {trust_component:.0f}% review trust, "
                f"{sentiment_score:.0f}% positive sentiment, and favorable current pricing."
            )
        elif value_score < 50.0 or trust_component < 45.0:
            decision = "WAIT FOR SALE"
            reason = (
                f"Low Value Score ({value_score:.0f}/100) or lower review authenticity ({trust_component:.0f}/100). "
                "Wait for a price drop or compare alternative stores."
            )
        else:
            decision = "CONSIDER"
            reason = (
                f"Balanced Value Score ({value_score:.0f}/100). Compare prices across stores and inspect "
                "verified customer reviews before purchasing."
            )

        return {
            "valueScore": value_score,
            "buyingDecision": decision,
            "decisionReason": reason,
            "breakdown": {
                "priceDealScore": round(price_deal_score, 2),
                "sentimentScore": round(sentiment_score, 2),
                "trustScore": round(trust_component, 2),
                "predictionScore": round(prediction_score, 2),
            },
        }

    @classmethod
    def build_product_insights(cls, product, review_texts=None, extra_store_prices=None):
        """Generate full 5-module SmartBuy AI insights for a catalog or external product."""
        price = float(product.get("finalPrice", product.get("price", 0.0)) or 0.0)
        discount = float(product.get("discount", 0.0) or 0.0)
        prod_name = product.get("productName", "Product")

        # 1. Fake Review Detection + Trust Score (TF-IDF + Random Forest)
        trust_report = compute_product_trust_score(review_texts or [])

        # 2. Sentiment metrics (TextBlob + SVM + VADER)
        from ml.sentiment_analysis import analyze_textblob_sentiment

        pos_pct = float(product.get("positiveReviewPercentage", 0.0) or 0.0)
        neg_pct = float(product.get("negativeReviewPercentage", 0.0) or 0.0)
        avg_sent = float(product.get("averageSentimentScore", 0.0) or 0.0)
        tb_details = []
        tb_counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
        tb_pol_sum = 0.0
        for txt in review_texts or []:
            if isinstance(txt, str) and len(txt.strip()) >= 3:
                tb = analyze_textblob_sentiment(txt)
                tb_details.append({"reviewText": txt.strip(), **tb})
                tb_counts[tb["sentiment"]] = tb_counts.get(tb["sentiment"], 0) + 1
                tb_pol_sum += tb["polarity"]

        avg_tb_polarity = round(tb_pol_sum / len(tb_details), 4) if tb_details else 0.0

        if not review_texts and int(product.get("totalReviews", 0) or 0) == 0:
            pos_pct = (
                round((float(product.get("averageRating", 0.0) or 0.0) / 5.0) * 100.0, 1)
                if float(product.get("averageRating", 0.0) or 0.0) > 0
                else 50.0
            )

        # 3. 30-day history & 7-day AI price prediction
        price_pred = predict_next_7_days(
            current_price=price if price > 0 else 100.0,
            product_seed=f"{product.get('_id', '')}-{prod_name}",
            discount=discount,
        )

        # 4. Cross-platform store links & rule-based price comparison
        store_links = build_multi_store_search_links(prod_name)
        active_platform = product.get("platform") or "SmartShop Catalog"
        compare_candidates = []
        if price > 0:
            compare_candidates.append(
                {
                    "platform": active_platform,
                    "price": price,
                    "currency": product.get("currency", "USD"),
                    "url": product.get("sourceUrl") or f"/products/{product.get('_id', '')}",
                    "status": "Verified Price",
                }
            )
        for sp in extra_store_prices or []:
            if sp.get("price") and float(sp["price"]) > 0:
                compare_candidates.append(sp)

        # 5. Value Score & Buying Decision
        decision_data = cls._compute_value_score_and_decision(
            current_price=price,
            avg_30d_price=price_pred["average30DayPrice"],
            positive_pct=pos_pct,
            trust_score=trust_report["trustScore"],
            price_prediction=price_pred,
            compare_prices=[c["price"] for c in compare_candidates],
        )

        return {
            "product": product,
            "trustReport": trust_report,
            "sentimentSummary": {
                "positivePercentage": round(pos_pct, 2),
                "negativePercentage": round(neg_pct, 2),
                "averageCompound": round(avg_sent, 4),
                "textblobAveragePolarity": avg_tb_polarity,
                "textblobCounts": tb_counts,
                "textblobSamples": tb_details[:6],
            },
            "pricePrediction": price_pred,
            "storeLinks": store_links,
            "verifiedStorePrices": compare_candidates,
            **decision_data,
        }

    @classmethod
    def get_catalog_product_insights(cls, product_id):
        """Compute SmartBuy AI insights for a MongoDB catalog product."""
        err = validate_object_id_param(product_id, "productId")
        if err:
            raise ValueError(err)

        product = ProductModel.find_by_id(product_id)
        if not product:
            raise LookupError("Product not found.")

        enriched = ProductService._enrich_products([product])[0]
        enriched["platform"] = "SmartShop Catalog"
        reviews = ReviewModel.find_by_product(product_id)
        review_texts = [r.get("reviewText", "") for r in reviews if r.get("reviewText")]

        return cls.build_product_insights(enriched, review_texts=review_texts)

    @staticmethod
    def _pick_cross_store_pair(query_name, amz_list, fk_list, preferred_brand=None):
        """Select the highest-scoring (Amazon, Flipkart) pair sharing the same brand."""
        if not amz_list or not fk_list:
            return (amz_list[0] if amz_list else None, fk_list[0] if fk_list else None)

        norm_pref = ExternalProductService.normalize_brand(preferred_brand) if preferred_brand else ""
        best_pair = None
        best_score = -999.0

        for amz in amz_list[:20]:
            amz_b = amz.get("brand", "")
            if not ExternalProductService.normalize_brand(amz_b):
                continue
            for fk in fk_list[:20]:
                fk_b = fk.get("brand", "")
                if not ExternalProductService.brands_match(amz_b, fk_b):
                    continue
                pair_score = (
                    ExternalProductService._token_overlap_score(amz.get("productName", ""), fk.get("productName", ""))
                    + ExternalProductService._token_overlap_score(query_name, amz.get("productName", ""))
                    + ExternalProductService._token_overlap_score(query_name, fk.get("productName", ""))
                )
                if not amz.get("isSponsored"):
                    pair_score += 0.25
                if norm_pref and ExternalProductService.brands_match(amz_b, preferred_brand):
                    pair_score += 2.0
                if pair_score > best_score:
                    best_score = pair_score
                    best_pair = (amz, fk)

        if best_pair:
            return best_pair
        return (amz_list[0], fk_list[0])

    @classmethod
    def build_amazon_vs_flipkart_comparison(
        cls,
        query_name,
        source_product=None,
        preferred_brand=None,
        trust_score=60.0,
        buying_decision="CONSIDER",
        price_prediction=None,
        skip_live_lookup=False,
        pre_fetched_amazon=None,
        pre_fetched_flipkart=None,
    ):
        """Fetch Amazon.in and Flipkart listings for the same product and brand and determine which deal to buy."""
        amazon_deal = pre_fetched_amazon or (source_product if (source_product and source_product.get("platform") == "Amazon") else None)
        flipkart_deal = pre_fetched_flipkart or (source_product if (source_product and source_product.get("platform") == "Flipkart") else None)

        inferred_from_query = ExternalProductService.infer_brand_from_title_or_url(query_name)
        raw_source_brand = (source_product or {}).get("brand", "")
        target_brand = (
            preferred_brand
            if ExternalProductService.normalize_brand(preferred_brand)
            else (
                raw_source_brand
                if ExternalProductService.normalize_brand(raw_source_brand)
                else inferred_from_query
            )
        )
        norm_target_brand = ExternalProductService.normalize_brand(target_brand)

        # Ensure brand is in query_name when known
        search_query = str(query_name or "").strip()
        if norm_target_brand and norm_target_brand not in search_query.lower():
            search_query = f"{target_brand} {search_query}".strip()

        if not skip_live_lookup and search_query:
            with ThreadPoolExecutor(max_workers=2) as pool:
                amz_future = (
                    pool.submit(
                        ExternalProductService.search_amazon_in,
                        search_query,
                        35,
                        target_brand if norm_target_brand else None,
                        True,
                    )
                    if amazon_deal is None
                    else None
                )
                fk_future = (
                    pool.submit(
                        ExternalProductService.search_flipkart,
                        search_query,
                        35,
                        target_brand if norm_target_brand else None,
                        True,
                    )
                    if flipkart_deal is None
                    else None
                )
                amz_list = []
                fk_list = []
                if amz_future is not None:
                    try:
                        amz_list = amz_future.result(timeout=10) or []
                    except Exception:
                        amz_list = []
                if fk_future is not None:
                    try:
                        fk_list = fk_future.result(timeout=10) or []
                    except Exception:
                        fk_list = []

            if amazon_deal is not None and flipkart_deal is None:
                same_fk = [
                    c for c in fk_list
                    if norm_target_brand and ExternalProductService.brands_match(c.get("brand"), target_brand)
                ]
                if not same_fk and norm_target_brand:
                    short_q = ExternalProductService.simplify_search_query(search_query, max_words=4)
                    retry_q = f"{target_brand} {short_q}" if norm_target_brand not in short_q.lower() else short_q
                    fk_retry = ExternalProductService.search_flipkart(
                        retry_q, preferred_brand=target_brand, return_all=True
                    ) or []
                    same_fk = [
                        c for c in fk_retry if ExternalProductService.brands_match(c.get("brand"), target_brand)
                    ]
                    if not fk_list:
                        fk_list = fk_retry
                flipkart_deal = same_fk[0] if same_fk else (fk_list[0] if fk_list else None)
            elif flipkart_deal is not None and amazon_deal is None:
                same_amz = [
                    c for c in amz_list
                    if norm_target_brand and ExternalProductService.brands_match(c.get("brand"), target_brand)
                ]
                if not same_amz and norm_target_brand:
                    short_q = ExternalProductService.simplify_search_query(search_query, max_words=4)
                    retry_q = f"{target_brand} {short_q}" if norm_target_brand not in short_q.lower() else short_q
                    amz_retry = ExternalProductService.search_amazon_in(
                        retry_q, preferred_brand=target_brand, return_all=True
                    ) or []
                    same_amz = [
                        c for c in amz_retry if ExternalProductService.brands_match(c.get("brand"), target_brand)
                    ]
                    if not amz_list:
                        amz_list = amz_retry
                amazon_deal = same_amz[0] if same_amz else (amz_list[0] if amz_list else None)
            elif amazon_deal is None and flipkart_deal is None:
                if norm_target_brand:
                    same_amz = [c for c in amz_list if ExternalProductService.brands_match(c.get("brand"), target_brand)]
                    same_fk = [c for c in fk_list if ExternalProductService.brands_match(c.get("brand"), target_brand)]
                    amazon_deal = same_amz[0] if same_amz else (amz_list[0] if amz_list else None)
                    flipkart_deal = same_fk[0] if same_fk else (fk_list[0] if fk_list else None)
                else:
                    amazon_deal, flipkart_deal = cls._pick_cross_store_pair(search_query, amz_list, fk_list)
                    # If page-1 generic results didn't overlap on brand, run targeted brand probes on counterpart store
                    if (
                        amazon_deal
                        and flipkart_deal
                        and not ExternalProductService.brands_match(amazon_deal.get("brand"), flipkart_deal.get("brand"))
                    ):
                        probe_candidates = []
                        seen_brands = set()
                        for item in amz_list:
                            b = item.get("brand", "")
                            nb = ExternalProductService.normalize_brand(b)
                            if nb and "amazon brand" not in b.lower() and nb not in seen_brands:
                                seen_brands.add(nb)
                                probe_candidates.append(("fk", item, b))
                            if len(probe_candidates) >= 2:
                                break
                        for item in fk_list:
                            b = item.get("brand", "")
                            nb = ExternalProductService.normalize_brand(b)
                            if nb and "flipkart" not in b.lower() and nb not in seen_brands:
                                seen_brands.add(nb)
                                probe_candidates.append(("amz", item, b))
                            if len(probe_candidates) >= 4:
                                break

                        if probe_candidates:
                            with ThreadPoolExecutor(max_workers=4) as probe_pool:
                                futures = []
                                for target_store, src_item, probe_brand in probe_candidates:
                                    probe_q = f"{probe_brand} {search_query}"
                                    fn = (
                                        ExternalProductService.search_flipkart
                                        if target_store == "fk"
                                        else ExternalProductService.search_amazon_in
                                    )
                                    futures.append((target_store, src_item, probe_brand, probe_pool.submit(fn, probe_q, 25, probe_brand, True)))

                                matched_pairs = []
                                for target_store, src_item, probe_brand, fut in futures:
                                    try:
                                        res_list = fut.result(timeout=8) or []
                                    except Exception:
                                        res_list = []
                                    for cand in res_list:
                                        if ExternalProductService.brands_match(cand.get("brand"), probe_brand):
                                            pair_amz = src_item if target_store == "fk" else cand
                                            pair_fk = cand if target_store == "fk" else src_item
                                            pair_score = ExternalProductService._token_overlap_score(
                                                pair_amz.get("productName", ""), pair_fk.get("productName", "")
                                            )
                                            matched_pairs.append((pair_score, pair_amz, pair_fk))
                                            break
                                if matched_pairs:
                                    matched_pairs.sort(key=lambda x: x[0], reverse=True)
                                    amazon_deal, flipkart_deal = matched_pairs[0][1], matched_pairs[0][2]

        amz_brand = (amazon_deal or {}).get("brand", "")
        fk_brand = (flipkart_deal or {}).get("brand", "")
        if amazon_deal and flipkart_deal:
            is_same_brand = ExternalProductService.brands_match(amz_brand, fk_brand)
            match_status = "EXACT_SAME_BRAND" if is_same_brand else "SIMILAR_PRODUCT_DIFFERENT_BRAND"
            matched_brand = amz_brand if is_same_brand else f"{amz_brand} vs {fk_brand}"
        elif amazon_deal or flipkart_deal:
            only_deal = amazon_deal or flipkart_deal
            is_same_brand = True
            match_status = "SINGLE_STORE_ONLY"
            matched_brand = only_deal.get("brand", "")
        else:
            is_same_brand = False
            match_status = "NO_MATCH"
            matched_brand = target_brand or ""

        amz_price = float((amazon_deal or {}).get("finalPrice", (amazon_deal or {}).get("price", 0)) or 0)
        fk_price = float((flipkart_deal or {}).get("finalPrice", (flipkart_deal or {}).get("price", 0)) or 0)
        amz_rating = float((amazon_deal or {}).get("averageRating", 0) or 0)
        fk_rating = float((flipkart_deal or {}).get("averageRating", 0) or 0)

        verdict_reasons = []
        if amazon_deal and flipkart_deal:
            if is_same_brand:
                verdict_reasons.append(
                    f"Exact Brand Match verified: {amz_brand} on both Amazon & Flipkart."
                )
            else:
                verdict_reasons.append(
                    f"Brand Difference Alert: Amazon lists '{amz_brand}' while Flipkart lists '{fk_brand}' — exact brand was unavailable on both stores."
                )

        cheaper_store = "Unavailable"
        recommended_store = "Compare Both Stores"
        savings_amount = 0.0
        savings_pct = 0.0
        deal_status = "FAIR DEAL"
        is_deal_ok = True

        if amz_price > 0 and fk_price > 0:
            diff = abs(amz_price - fk_price)
            higher = max(amz_price, fk_price)
            lower = min(amz_price, fk_price)
            savings_amount = round(diff, 2)
            savings_pct = round((diff / higher) * 100.0, 2) if higher > 0 else 0.0

            if fk_price < amz_price:
                cheaper_store = "Flipkart"
                recommended_store = "Buy on Flipkart"
                verdict_reasons.append(
                    f"Flipkart is ₹{savings_amount:,.0f} cheaper than Amazon ({savings_pct:.1f}% savings: ₹{fk_price:,.0f} vs ₹{amz_price:,.0f})."
                )
            elif amz_price < fk_price:
                cheaper_store = "Amazon"
                recommended_store = "Buy on Amazon"
                verdict_reasons.append(
                    f"Amazon is ₹{savings_amount:,.0f} cheaper than Flipkart ({savings_pct:.1f}% savings: ₹{amz_price:,.0f} vs ₹{fk_price:,.0f})."
                )
            else:
                cheaper_store = "Tie"
                if amz_rating > fk_rating:
                    recommended_store = "Buy on Amazon"
                elif fk_rating > amz_rating:
                    recommended_store = "Buy on Flipkart"
                else:
                    recommended_store = "Either Store"
                verdict_reasons.append(f"Both Amazon and Flipkart list the same price (₹{amz_price:,.0f}).")

            if amz_rating > 0 or fk_rating > 0:
                verdict_reasons.append(
                    f"Customer ratings — Amazon: {amz_rating:.1f}/5 | Flipkart: {fk_rating:.1f}/5."
                )

            if buying_decision == "WAIT FOR SALE" or trust_score < 45:
                deal_status = "WAIT FOR SALE"
                is_deal_ok = False
                verdict_reasons.append(
                    "7-day AI price forecast indicates a likely dip or review trust score is low — waiting is safer."
                )
            elif savings_pct >= 5.0 or buying_decision == "BUY NOW":
                deal_status = "GOOD DEAL"
                is_deal_ok = True
                verdict_reasons.append(
                    f"{recommended_store} offers a strong value deal backed by {trust_score:.0f}/100 review trust."
                )
            else:
                deal_status = "DEAL IS OK"
                is_deal_ok = True
                verdict_reasons.append(
                    f"Prices are competitive across both stores; {recommended_store} edges ahead."
                )
        elif amz_price > 0 or fk_price > 0:
            active_store = "Amazon" if amz_price > 0 else "Flipkart"
            active_price = amz_price if amz_price > 0 else fk_price
            cheaper_store = active_store
            recommended_store = f"Buy on {active_store}" if buying_decision != "WAIT FOR SALE" else f"Track {active_store}"
            deal_status = "GOOD DEAL" if buying_decision == "BUY NOW" else ("WAIT FOR SALE" if buying_decision == "WAIT FOR SALE" else "DEAL IS OK")
            is_deal_ok = buying_decision != "WAIT FOR SALE"
            verdict_reasons.append(
                f"Live price fetched on {active_store}: ₹{active_price:,.0f}. Use the counterpart search link if the other store's listing was not matched."
            )
        else:
            deal_status = "CHECK STORE LINKS"
            is_deal_ok = False
            verdict_reasons.append(
                "Could not auto-fetch live prices from Amazon/Flipkart. Open the store links below or enter observed prices."
            )

        if price_prediction:
            verdict_reasons.append(
                f"30-day average: ₹{price_prediction.get('average30DayPrice', 0):,.0f} | "
                f"7-day AI trend: {price_prediction.get('trend', 'Stable')} ({price_prediction.get('expectedChangePct', 0):+.1f}%)."
            )

        verdict_headline = (
            f"{recommended_store} — {deal_status}"
            + (f" (Save ₹{savings_amount:,.0f} / {savings_pct:.1f}%)" if savings_amount > 0 else "")
        )

        return {
            "query": query_name,
            "amazonDeal": amazon_deal,
            "flipkartDeal": flipkart_deal,
            "isSameBrand": is_same_brand,
            "matchStatus": match_status,
            "matchedBrand": matched_brand,
            "amazonBrand": amz_brand,
            "flipkartBrand": fk_brand,
            "cheaperStore": cheaper_store,
            "recommendedStore": recommended_store,
            "dealStatus": deal_status,
            "isDealOk": is_deal_ok,
            "buyingAction": buying_decision,
            "savingsAmount": savings_amount,
            "savingsPercentage": savings_pct,
            "verdictHeadline": verdict_headline,
            "verdictReasons": verdict_reasons,
        }

    @classmethod
    def smart_analyze(cls, payload, uploaded_image_url=None, uploaded_filename=None):
        """Analyze a product from URL, product name, or uploaded product image."""
        url = str(payload.get("url", "") or "").strip()
        product_name = str(payload.get("productName", "") or "").strip()
        skip_live_lookup = bool(payload.get("skipLiveLookup", False))
        sample_reviews_raw = payload.get("sampleReviews", "")
        if isinstance(sample_reviews_raw, str):
            pasted_reviews = [line.strip() for line in sample_reviews_raw.splitlines() if line.strip()]
        elif isinstance(sample_reviews_raw, list):
            pasted_reviews = [str(r).strip() for r in sample_reviews_raw if str(r).strip()]
        else:
            pasted_reviews = []

        # Mode 1: Product URL (Amazon, Flipkart, Croma, Reliance Digital, Meesho, Myntra, Ajio, Tata CLiQ, Nykaa, Purplle)
        if url:
            imported = ExternalProductService.import_from_url(
                {
                    "url": url,
                    "productName": product_name,
                    "price": payload.get("price"),
                    "rating": payload.get("rating"),
                    "sampleReviews": pasted_reviews,
                }
            )
            ext_prod = imported["product"]
            if uploaded_image_url and not ext_prod.get("productImage"):
                ext_prod["productImage"] = uploaded_image_url

            analyzed_texts = [r["reviewText"] for r in imported.get("analyzedReviews", [])]
            insights = cls.build_product_insights(ext_prod, review_texts=analyzed_texts)
            insights["amazonVsFlipkart"] = cls.build_amazon_vs_flipkart_comparison(
                ext_prod.get("productName", ""),
                source_product=ext_prod,
                preferred_brand=ext_prod.get("brand"),
                trust_score=insights["trustReport"]["trustScore"],
                buying_decision=insights["buyingDecision"],
                price_prediction=insights["pricePrediction"],
                skip_live_lookup=skip_live_lookup,
            )
            # Re-evaluate buying decision against live Amazon vs Flipkart savings
            avf = insights["amazonVsFlipkart"]
            if avf["amazonDeal"] and avf["flipkartDeal"]:
                best_live = min(
                    float(avf["amazonDeal"].get("finalPrice", 0) or 0),
                    float(avf["flipkartDeal"].get("finalPrice", 0) or 0),
                )
                if best_live > 0 and ext_prod.get("finalPrice", 0) > best_live:
                    insights["decisionReason"] = (
                        f"{avf['verdictHeadline']}. {insights['decisionReason']}"
                    )
            insights["inputMode"] = "url"
            insights["fetchStatus"] = imported["fetchStatus"]
            insights["fetchNote"] = imported["fetchNote"]
            insights["analyzedReviews"] = imported["analyzedReviews"]
            insights["catalogMatches"] = imported["catalogMatches"]
            return insights

        # Mode 2 / 3: Product Name or Uploaded Product Image
        query_name = product_name
        if not query_name and uploaded_filename:
            stem = os.path.splitext(os.path.basename(uploaded_filename))[0]
            query_name = re.sub(r"[-_]+", " ", stem).strip()

        if not query_name and not uploaded_image_url:
            raise ValueError("Please provide a product URL, product name, or upload a product image.")

        matches = ExternalProductService._find_catalog_matches(query_name)
        if matches:
            top_match = matches[0]
            top_match["platform"] = "SmartShop Catalog"
            reviews = ReviewModel.find_by_product(top_match["_id"])
            review_texts = [r.get("reviewText", "") for r in reviews if r.get("reviewText")] + pasted_reviews
            insights = cls.build_product_insights(top_match, review_texts=review_texts)
            insights["amazonVsFlipkart"] = cls.build_amazon_vs_flipkart_comparison(
                top_match["productName"],
                preferred_brand=top_match.get("brand"),
                trust_score=insights["trustReport"]["trustScore"],
                buying_decision=insights["buyingDecision"],
                price_prediction=insights["pricePrediction"],
                skip_live_lookup=skip_live_lookup,
            )
            insights["inputMode"] = "image" if uploaded_image_url else "name"
            insights["catalogMatches"] = matches
            insights["uploadedImagePreview"] = uploaded_image_url
            insights["fetchNote"] = f"Matched catalog product '{top_match['productName']}' and loaded Amazon vs Flipkart comparison."
            return insights

        # No catalog match — fetch Amazon & Flipkart live comparison directly
        price_val = float(payload.get("price", 0) or 0)
        rating_val = float(payload.get("rating", 0) or 0)
        sent_summary = ExternalProductService._analyze_sample_reviews(pasted_reviews)

        avf_preview = cls.build_amazon_vs_flipkart_comparison(
            query_name,
            preferred_brand=ExternalProductService.infer_brand_from_title_or_url(query_name),
            skip_live_lookup=skip_live_lookup,
        )
        best_deal = avf_preview.get("flipkartDeal") or avf_preview.get("amazonDeal")
        if price_val <= 0 and best_deal:
            price_val = float(best_deal.get("finalPrice", 0) or 0)
        if rating_val <= 0 and best_deal:
            rating_val = float(best_deal.get("averageRating", 0) or 0)
        preview_img = uploaded_image_url or (best_deal.get("productImage", "") if best_deal else "")

        synthetic_product = {
            "_id": f"query-{abs(hash(query_name)) % 100000}",
            "isExternal": True,
            "platform": (best_deal.get("platform") if best_deal else "Amazon / Flipkart"),
            "productName": (best_deal.get("productName") if best_deal else query_name) or "Uploaded Product",
            "brand": (best_deal.get("brand") if best_deal else "") or ExternalProductService.infer_brand_from_title_or_url(query_name) or "Cross-Store",
            "categoryName": "Cross-Store Search",
            "price": price_val,
            "finalPrice": price_val,
            "discount": 0.0,
            "currency": "INR",
            "productImage": preview_img,
            "sourceUrl": best_deal.get("sourceUrl", "") if best_deal else "",
            "averageRating": rating_val,
            "totalReviews": len(sent_summary["analyzedReviews"]),
            "positiveReviewPercentage": sent_summary["positiveReviewPercentage"]
            or (round((rating_val / 5.0) * 100.0, 1) if rating_val else 0.0),
            "negativeReviewPercentage": sent_summary["negativeReviewPercentage"],
            "averageSentimentScore": sent_summary["averageSentimentScore"],
        }
        insights = cls.build_product_insights(
            synthetic_product,
            review_texts=[r["reviewText"] for r in sent_summary["analyzedReviews"]],
            extra_store_prices=[
                d for d in (avf_preview.get("amazonDeal"), avf_preview.get("flipkartDeal")) if d
            ],
        )
        final_avf = cls.build_amazon_vs_flipkart_comparison(
            query_name,
            trust_score=insights["trustReport"]["trustScore"],
            buying_decision=insights["buyingDecision"],
            price_prediction=insights["pricePrediction"],
            skip_live_lookup=True,
            pre_fetched_amazon=avf_preview.get("amazonDeal"),
            pre_fetched_flipkart=avf_preview.get("flipkartDeal"),
        )
        insights["amazonVsFlipkart"] = final_avf
        insights["inputMode"] = "image" if uploaded_image_url else "name"
        insights["analyzedReviews"] = sent_summary["analyzedReviews"]
        insights["catalogMatches"] = []
        insights["uploadedImagePreview"] = uploaded_image_url
        insights["fetchNote"] = final_avf["verdictHeadline"]
        return insights
