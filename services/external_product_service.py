"""External e-commerce link parser (Amazon, Flipkart, etc.) with SSRF and anti-bot safeguards."""

import hashlib
import html as html_lib
import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlparse
from urllib.request import Request, urlopen

from models.product_model import ProductModel
from services.product_service import ProductService

CAPTCHA_MARKERS = (
    "api-services-support@amazon.com",
    "enter the characters you see below",
    "sorry, we just need to make sure you're not a robot",
    "g-recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "verify you are human",
    "are you a human",
)


class _MetaAndTitleParser(HTMLParser):
    """Lightweight HTML parser extracting title, meta tags, JSON-LD blocks, and Amazon/Flipkart elements."""

    FK_BRAND_CLASSES = ("syl9yP", "Fo1I0b", "_2WkVRV", "mEh187")

    def __init__(self):
        super().__init__()
        self.meta = {}
        self.title_text = []
        self.in_title = False
        self.in_ld_json = False
        self.ld_json_chunks = []
        self.current_ld = []
        self.capture_id = None
        self.capture_tag = None
        self.id_texts = {}

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        tag_lower = tag.lower()
        elem_id = attr_map.get("id")
        cls_tokens = set((attr_map.get("class") or "").split())

        if tag_lower == "title":
            self.in_title = True
        elif tag_lower == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").strip().lower()
            content = (attr_map.get("content") or "").strip()
            if key and content and key not in self.meta:
                self.meta[key] = content
        elif tag_lower == "script" and (attr_map.get("type") or "").lower() == "application/ld+json":
            self.in_ld_json = True
            self.current_ld = []
        elif elem_id in ("productTitle", "landingImage", "priceblock_ourprice", "priceblock_dealprice", "bylineInfo"):
            if elem_id == "landingImage":
                img_url = attr_map.get("data-old-hires") or attr_map.get("src") or ""
                if img_url:
                    self.id_texts["landingImage"] = img_url.strip()
            else:
                self.capture_id = elem_id
                self.capture_tag = tag_lower
                self.id_texts.setdefault(elem_id, [])
        elif not self.capture_id and (cls_tokens & set(self.FK_BRAND_CLASSES)) and "fkBrand" not in self.id_texts:
            self.capture_id = "fkBrand"
            self.capture_tag = tag_lower
            self.id_texts["fkBrand"] = []

    def handle_endtag(self, tag):
        tag_lower = tag.lower()
        if tag_lower == "title":
            self.in_title = False
        elif tag_lower == "script" and self.in_ld_json:
            self.in_ld_json = False
            raw = "".join(self.current_ld).strip()
            if raw:
                self.ld_json_chunks.append(raw)
        elif self.capture_id and (tag_lower == self.capture_tag or tag_lower in ("span", "div", "h1", "a")):
            self.capture_id = None
            self.capture_tag = None

    def handle_data(self, data):
        if self.in_title:
            self.title_text.append(data)
        if self.in_ld_json:
            self.current_ld.append(data)
        if self.capture_id and isinstance(self.id_texts.get(self.capture_id), list):
            self.id_texts[self.capture_id].append(data)


def detect_platform(hostname):
    """Identify the e-commerce platform from the URL hostname."""
    host = (hostname or "").lower()
    platform_map = [
        (("amazon.", "amzn."), "Amazon"),
        (("flipkart.", "fkrt."), "Flipkart"),
        (("croma.",), "Croma"),
        (("reliancedigital.",), "Reliance Digital"),
        (("meesho.",), "Meesho"),
        (("myntra.",), "Myntra"),
        (("ajio.",), "Ajio"),
        (("tatacliq.",), "Tata CLiQ"),
        (("nykaa.",), "Nykaa"),
        (("purplle.",), "Purplle"),
        (("ebay.",), "eBay"),
        (("walmart.",), "Walmart"),
    ]
    for needles, label in platform_map:
        if any(n in host for n in needles):
            return label
    return host.replace("www.", "").split(".")[0].capitalize() or "External Store"


def build_multi_store_search_links(product_name):
    """Build direct search URLs across all 10 PICO-supported e-commerce stores."""
    from urllib.parse import quote_plus

    q = quote_plus(str(product_name or "").strip())
    return [
        {"platform": "Amazon", "searchUrl": f"https://www.amazon.in/s?k={q}"},
        {"platform": "Flipkart", "searchUrl": f"https://www.flipkart.com/search?q={q}"},
        {"platform": "Croma", "searchUrl": f"https://www.croma.com/searchB?q={q}%3Arelevance"},
        {"platform": "Reliance Digital", "searchUrl": f"https://www.reliancedigital.in/search?q={q}:relevance"},
        {"platform": "Meesho", "searchUrl": f"https://www.meesho.com/search?q={q}"},
        {"platform": "Myntra", "searchUrl": f"https://www.myntra.com/{q.replace('+', '-')}"},
        {"platform": "Ajio", "searchUrl": f"https://www.ajio.com/search/?text={q}"},
        {"platform": "Tata CLiQ", "searchUrl": f"https://www.tatacliq.com/search/?searchCategory=all&text={q}"},
        {"platform": "Nykaa", "searchUrl": f"https://www.nykaa.com/search/result/?q={q}"},
        {"platform": "Purplle", "searchUrl": f"https://www.purplle.com/search?q={q}"},
    ]


def validate_public_url(raw_url):
    """Validate URL format and block private/loopback addresses against SSRF."""
    if not isinstance(raw_url, str) or not raw_url.strip():
        raise ValueError("Please provide a valid product URL.")

    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://.")

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL does not contain a valid hostname.")

    lower_host = hostname.lower()
    if lower_host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        raise ValueError("Local or internal URLs are not allowed.")

    try:
        ip_obj = ipaddress.ip_address(lower_host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            raise ValueError("Private or internal IP URLs are not allowed.")
    except ValueError:
        # Hostname is a domain name; resolve and verify it is not private
        try:
            resolved_ip = socket.gethostbyname(hostname)
            ip_obj = ipaddress.ip_address(resolved_ip)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                raise ValueError("Resolved host points to a private network.")
        except socket.gaierror:
            # Allow graceful fallback if DNS isn't reachable (e.g., offline testing)
            pass

    return url, parsed


def extract_slug_title(parsed_url):
    """Derive a human-readable fallback product title from an Amazon/Flipkart URL path."""
    path_parts = [p for p in parsed_url.path.split("/") if p]
    for part in path_parts:
        if part.lower() in ("dp", "gp", "product", "p", "itm", "item", "s", "ref"):
            continue
        if re.fullmatch(r"B0[A-Z0-9]{8}", part, re.IGNORECASE):
            continue
        if len(part) >= 5 and "-" in part:
            cleaned = re.sub(r"[-_]+", " ", part).strip()
            return " ".join(word.capitalize() for word in cleaned.split()[:12])
    return ""


def _parse_price_number(raw_value):
    """Extract numeric price from text such as '$349.99' or '₹29,990'."""
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return round(float(raw_value), 2)
    text = str(raw_value).replace(",", "")
    match = re.search(r"(\d+(?:\.\d{1,2})?)", text)
    if match:
        try:
            return round(float(match.group(1)), 2)
        except ValueError:
            return None
    return None


def _extract_from_json_ld(chunks):
    """Extract Schema.org Product metadata and reviews from JSON-LD script blocks."""
    extracted = {}
    reviews = []

    def inspect_node(node):
        if isinstance(node, list):
            for item in node:
                inspect_node(item)
            return
        if not isinstance(node, dict):
            return

        node_type = node.get("@type", "")
        types = node_type if isinstance(node_type, list) else [node_type]
        if any(str(t).lower() == "product" for t in types):
            if node.get("name") and not extracted.get("productName"):
                extracted["productName"] = str(node["name"]).strip()
            if node.get("description") and not extracted.get("description"):
                extracted["description"] = str(node["description"]).strip()

            brand_val = node.get("brand")
            if isinstance(brand_val, dict) and brand_val.get("name"):
                extracted["brand"] = str(brand_val["name"]).strip()
            elif isinstance(brand_val, str) and brand_val.strip():
                extracted["brand"] = brand_val.strip()

            img_val = node.get("image")
            if isinstance(img_val, list) and img_val:
                extracted["productImage"] = str(img_val[0]).strip()
            elif isinstance(img_val, dict) and img_val.get("url"):
                extracted["productImage"] = str(img_val["url"]).strip()
            elif isinstance(img_val, str) and img_val.strip():
                extracted["productImage"] = img_val.strip()

            offers = node.get("offers")
            offer_obj = offers[0] if isinstance(offers, list) and offers else offers
            if isinstance(offer_obj, dict):
                price_val = _parse_price_number(offer_obj.get("price") or offer_obj.get("lowPrice"))
                if price_val is not None:
                    extracted["price"] = price_val
                if offer_obj.get("priceCurrency"):
                    extracted["currency"] = str(offer_obj["priceCurrency"]).strip()

            agg = node.get("aggregateRating")
            if isinstance(agg, dict):
                try:
                    if agg.get("ratingValue") is not None:
                        extracted["averageRating"] = round(float(agg["ratingValue"]), 2)
                    if agg.get("reviewCount") is not None:
                        extracted["totalReviews"] = int(float(agg["reviewCount"]))
                    elif agg.get("ratingCount") is not None:
                        extracted["totalReviews"] = int(float(agg["ratingCount"]))
                except (TypeError, ValueError):
                    pass

            raw_reviews = node.get("review")
            if isinstance(raw_reviews, dict):
                raw_reviews = [raw_reviews]
            if isinstance(raw_reviews, list):
                for rev in raw_reviews[:10]:
                    if isinstance(rev, dict):
                        body = rev.get("reviewBody") or rev.get("description") or rev.get("name")
                        if isinstance(body, str) and len(body.strip()) >= 5:
                            reviews.append(body.strip())

        if "@graph" in node:
            inspect_node(node["@graph"])

    for chunk in chunks:
        try:
            parsed = json.loads(chunk)
            inspect_node(parsed)
        except json.JSONDecodeError:
            continue

    return extracted, reviews


class ExternalProductService:
    """Service that imports external e-commerce product links and computes AI sentiment & catalog matches."""

    @staticmethod
    def _analyze_sample_reviews(review_texts):
        """Run real VADER & SVM analysis over extracted or user-pasted review texts."""
        if not review_texts:
            return {
                "positiveReviewPercentage": 0.0,
                "negativeReviewPercentage": 0.0,
                "averageSentimentScore": 0.0,
                "analyzedReviews": [],
            }

        from ml.sentiment_analysis import analyze_textblob_sentiment
        from services.review_service import ReviewService

        analyzed = []
        pos_count = 0
        neg_count = 0
        compound_sum = 0.0
        polarity_sum = 0.0

        for text in review_texts:
            cleaned = str(text or "").strip()
            if len(cleaned) < 3:
                continue
            res = ReviewService._run_sentiment_analysis(cleaned)
            tb = analyze_textblob_sentiment(cleaned)
            vader_sent = res.get("vaderSentiment")
            svm_sent = res.get("svmSentiment")
            tb_sent = tb.get("sentiment")
            votes = [v for v in (vader_sent, tb_sent, svm_sent) if v]
            primary = max(set(votes), key=votes.count) if votes else "Neutral"
            if primary == "Positive":
                pos_count += 1
            elif primary == "Negative":
                neg_count += 1
            compound_sum += float(res.get("vaderCompound", 0.0) or 0.0)
            polarity_sum += float(tb.get("polarity", 0.0) or 0.0)
            analyzed.append(
                {
                    "reviewText": cleaned,
                    "svmSentiment": svm_sent,
                    "vaderSentiment": vader_sent,
                    "vaderCompound": res.get("vaderCompound", 0.0),
                    "textblobSentiment": tb.get("sentiment"),
                    "textblobPolarity": tb.get("polarity"),
                    "textblobSubjectivity": tb.get("subjectivity"),
                }
            )

        total = len(analyzed)
        if total == 0:
            return {
                "positiveReviewPercentage": 0.0,
                "negativeReviewPercentage": 0.0,
                "averageSentimentScore": 0.0,
                "analyzedReviews": [],
            }

        return {
            "positiveReviewPercentage": round((pos_count / total) * 100.0, 2),
            "negativeReviewPercentage": round((neg_count / total) * 100.0, 2),
            "averageSentimentScore": round(compound_sum / total, 4),
            "analyzedReviews": analyzed,
        }

    @staticmethod
    def _find_catalog_matches(product_name, brand=""):
        """Find matching products in the SmartShop AI MongoDB catalog for instant comparison."""
        tokens = [
            tok
            for tok in re.findall(r"[a-zA-Z0-9]+", f"{brand} {product_name}".lower())
            if len(tok) >= 3
        ]
        if not tokens:
            return []

        try:
            catalog = ProductModel.find_all(limit=100)["items"]
        except Exception:
            return []

        enriched = ProductService._enrich_products(catalog)
        scored = []
        token_set = set(tokens)
        for item in enriched:
            item_tokens = set(
                re.findall(
                    r"[a-zA-Z0-9]+",
                    f"{item.get('brand', '')} {item.get('productName', '')}".lower(),
                )
            )
            overlap = len(token_set & item_tokens)
            if overlap > 0:
                scored.append((overlap, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [pair[1] for pair in scored[:4]]

    @classmethod
    def import_from_url(cls, payload):
        """Fetch public product metadata from an Amazon, Flipkart, or external store link."""
        raw_url = payload.get("url", "")
        url, parsed = validate_public_url(raw_url)
        platform = detect_platform(parsed.hostname)
        slug_title = extract_slug_title(parsed)
        external_id = f"ext-{hashlib.sha1(url.encode('utf-8')).hexdigest()[:12]}"

        extracted = {
            "_id": external_id,
            "isExternal": True,
            "platform": platform,
            "sourceUrl": url,
            "productName": slug_title or f"{platform} Product",
            "description": "",
            "brand": payload.get("brand", "").strip() or platform,
            "categoryName": platform,
            "price": _parse_price_number(payload.get("price")) or 0.0,
            "discount": float(payload.get("discount", 0) or 0),
            "productImage": "",
            "averageRating": float(payload.get("rating", 0) or 0),
            "totalReviews": int(payload.get("totalReviews", 0) or 0),
            "specifications": {"Store Platform": platform, "Source": parsed.hostname or platform},
            "currency": "INR" if (parsed.hostname or "").endswith(".in") or "flipkart" in (parsed.hostname or "") else "USD",
        }

        fetch_status = "fetched"
        fetch_note = f"Successfully extracted product details from {platform}."
        extracted_reviews = []

        req = Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )

        html_body = ""
        try:
            with urlopen(req, timeout=8) as resp:
                raw_bytes = resp.read(512_000)
                encoding = resp.headers.get_content_charset() or "utf-8"
                html_body = raw_bytes.decode(encoding, errors="replace")
        except HTTPError as exc:
            if exc.code in (403, 429, 503):
                fetch_status = "blocked_by_store"
                fetch_note = (
                    f"{platform} returned HTTP {exc.code} (automated bot protection). "
                    "Parsed product title from URL — please verify or enter price/rating below to compare."
                )
            else:
                fetch_status = "partial"
                fetch_note = f"{platform} returned HTTP {exc.code}. You can review or edit fields before comparing."
        except (URLError, TimeoutError, OSError):
            fetch_status = "partial"
            fetch_note = (
                f"Could not reach {platform} directly right now. "
                "Extracted basic info from the link — please confirm price and rating to compare."
            )

        if html_body:
            lower_html = html_body.lower()
            if any(marker in lower_html for marker in CAPTCHA_MARKERS):
                fetch_status = "blocked_by_store"
                fetch_note = (
                    f"{platform} displayed an anti-bot verification page. "
                    "We never bypass anti-bot gates; please confirm price/rating below to compare."
                )
            else:
                parser = _MetaAndTitleParser()
                parser.feed(html_body)

                ld_data, extracted_reviews = _extract_from_json_ld(parser.ld_json_chunks)

                title_tag = "".join(parser.title_text).strip()
                dom_title = "".join(parser.id_texts.get("productTitle", [])).strip()
                og_title = parser.meta.get("og:title") or parser.meta.get("twitter:title") or ""
                best_title = dom_title or ld_data.get("productName") or og_title or title_tag
                if best_title:
                    # Trim trailing store suffix like " : Amazon.in" or " - Flipkart"
                    best_title = re.sub(r"\s*[:|\-]\s*(Amazon|Flipkart).*$", "", best_title, flags=re.IGNORECASE).strip()
                    if len(best_title) >= 3:
                        extracted["productName"] = best_title

                if ld_data.get("description"):
                    extracted["description"] = ld_data["description"]
                elif parser.meta.get("og:description") or parser.meta.get("description"):
                    extracted["description"] = (
                        parser.meta.get("og:description") or parser.meta.get("description")
                    )

                raw_byline = "".join(parser.id_texts.get("bylineInfo", [])).strip()
                raw_fk_brand = "".join(parser.id_texts.get("fkBrand", [])).strip()
                if ld_data.get("brand"):
                    extracted["brand"] = cls.clean_brand_name(ld_data["brand"])
                elif raw_byline:
                    cleaned_byline = cls.clean_brand_name(raw_byline)
                    if cleaned_byline:
                        extracted["brand"] = cleaned_byline
                elif raw_fk_brand:
                    cleaned_fk = cls.clean_brand_name(raw_fk_brand)
                    if cleaned_fk:
                        extracted["brand"] = cleaned_fk

                if ld_data.get("productImage"):
                    extracted["productImage"] = ld_data["productImage"]
                elif parser.id_texts.get("landingImage"):
                    extracted["productImage"] = parser.id_texts["landingImage"]
                elif parser.meta.get("og:image") or parser.meta.get("twitter:image"):
                    extracted["productImage"] = parser.meta.get("og:image") or parser.meta.get("twitter:image")

                dom_price = _parse_price_number(
                    "".join(parser.id_texts.get("priceblock_ourprice", []))
                    or "".join(parser.id_texts.get("priceblock_dealprice", []))
                    or parser.meta.get("product:price:amount")
                    or parser.meta.get("og:price:amount")
                )
                if ld_data.get("price") is not None and extracted["price"] == 0.0:
                    extracted["price"] = ld_data["price"]
                elif dom_price is not None and extracted["price"] == 0.0:
                    extracted["price"] = dom_price

                if ld_data.get("currency"):
                    extracted["currency"] = ld_data["currency"]
                if ld_data.get("averageRating") is not None and extracted["averageRating"] == 0.0:
                    extracted["averageRating"] = ld_data["averageRating"]
                if ld_data.get("totalReviews") is not None and extracted["totalReviews"] == 0:
                    extracted["totalReviews"] = ld_data["totalReviews"]

        # Infer true brand from title/URL slug when page HTML omitted JSON-LD/byline
        if not cls.normalize_brand(extracted.get("brand", "")) or extracted.get("brand") == platform:
            inferred_brand = cls.infer_brand_from_title_or_url(
                extracted.get("productName", ""), url=url, platform=platform
            )
            if inferred_brand:
                extracted["brand"] = inferred_brand

        # If direct product page didn't expose price (e.g. JS-rendered or blocked), recover via store search
        if extracted["price"] == 0.0 and platform in ("Amazon", "Flipkart"):
            asin_match = re.search(r"/(?:dp|gp/product)/(B0[A-Z0-9]{8})", url, re.IGNORECASE)
            fallback_query = asin_match.group(1) if asin_match else cls.simplify_search_query(extracted["productName"])
            known_brand = extracted.get("brand") if cls.normalize_brand(extracted.get("brand", "")) else None
            recovered = (
                cls.search_amazon_in(fallback_query, preferred_brand=known_brand)
                if platform == "Amazon"
                else cls.search_flipkart(fallback_query, preferred_brand=known_brand)
            )
            if recovered:
                if recovered.get("price", 0) > 0:
                    extracted["price"] = recovered["price"]
                    fetch_status = "fetched"
                    fetch_note = f"Extracted live {platform} price and rating."
                if not extracted["productImage"] and recovered.get("productImage"):
                    extracted["productImage"] = recovered["productImage"]
                if extracted["averageRating"] == 0.0 and recovered.get("averageRating", 0) > 0:
                    extracted["averageRating"] = recovered["averageRating"]
                if len(extracted["productName"]) < 6 and recovered.get("productName"):
                    extracted["productName"] = recovered["productName"]
                if (not cls.normalize_brand(extracted.get("brand", "")) or extracted.get("brand") == platform) and recovered.get("brand"):
                    extracted["brand"] = recovered["brand"]

        # Override with user-provided manual fields if passed
        if payload.get("productName"):
            extracted["productName"] = str(payload["productName"]).strip()
        if payload.get("price") is not None and str(payload.get("price")).strip() != "":
            parsed_override = _parse_price_number(payload.get("price"))
            if parsed_override is not None:
                extracted["price"] = parsed_override
        if payload.get("rating") is not None and str(payload.get("rating")).strip() != "":
            extracted["averageRating"] = min(5.0, max(0.0, float(payload["rating"])))

        extracted["finalPrice"] = round(
            float(extracted["price"]) * (1.0 - float(extracted["discount"]) / 100.0), 2
        )

        # Analyze any extracted or pasted sample reviews using real SVM + VADER
        pasted_reviews = payload.get("sampleReviews") or []
        if isinstance(pasted_reviews, str):
            pasted_reviews = [line.strip() for line in pasted_reviews.splitlines() if line.strip()]
        combined_reviews = list(dict.fromkeys([*extracted_reviews, *pasted_reviews]))

        sentiment_summary = cls._analyze_sample_reviews(combined_reviews)
        if sentiment_summary["analyzedReviews"]:
            extracted["positiveReviewPercentage"] = sentiment_summary["positiveReviewPercentage"]
            extracted["negativeReviewPercentage"] = sentiment_summary["negativeReviewPercentage"]
            extracted["averageSentimentScore"] = sentiment_summary["averageSentimentScore"]
            if extracted["totalReviews"] == 0:
                extracted["totalReviews"] = len(sentiment_summary["analyzedReviews"])
        else:
            extracted["positiveReviewPercentage"] = (
                round((extracted["averageRating"] / 5.0) * 100.0, 1)
                if extracted["averageRating"] > 0
                else 0.0
            )
            extracted["negativeReviewPercentage"] = 0.0
            extracted["averageSentimentScore"] = 0.0

        catalog_matches = cls._find_catalog_matches(extracted["productName"], extracted["brand"])

        return {
            "product": extracted,
            "fetchStatus": fetch_status,
            "fetchNote": fetch_note,
            "analyzedReviews": sentiment_summary["analyzedReviews"],
            "catalogMatches": catalog_matches,
        }

    GENERIC_DESCRIPTOR_WORDS = {
        "men", "mens", "women", "womens", "boys", "girls", "unisex", "kids",
        "printed", "solid", "striped", "checked", "checkered", "plain", "textured",
        "casual", "formal", "party", "festive", "ethnic", "western", "sports",
        "slim", "regular", "relaxed", "oversized", "loose", "fit",
        "full", "half", "short", "long", "sleeve", "sleeves", "sleeveless",
        "hooded", "collar", "round", "neck", "vneck", "polo", "button", "down",
        "cotton", "blend", "linen", "polyester", "denim", "silk", "wool", "fleece",
        "shirt", "shirts", "tshirt", "tshirts", "sweatshirt", "sweatshirts", "hoodie",
        "hoodies", "jeans", "trousers", "shoes", "sneakers", "watch", "watches",
        "headphones", "earbuds", "phone", "smartphone", "laptop", "tablet", "tv",
        "combo", "pack", "set", "new", "latest", "best", "stylish", "fashion",
        "branded", "brand", "original", "authentic", "premium", "classic", "modern",
        "wireless", "bluetooth", "noise", "cancelling", "smart", "pro", "max", "ultra",
        "black", "white", "blue", "red", "green", "grey", "gray", "purple", "pink",
        "yellow", "brown", "navy", "olive", "beige", "maroon",
        "for", "with", "and", "the", "from", "by", "of", "in",
    }

    PLATFORM_STORE_NAMES = {
        "amazon", "flipkart", "myntra", "ajio", "meesho", "croma",
        "reliance digital", "reliance", "tata cliq", "nykaa", "purplle",
        "smartshop", "unknown", "generic", "flipkart smartbuy",
    }

    @classmethod
    def clean_brand_name(cls, raw_brand):
        """Clean store prefixes/suffixes like 'Visit the Jump Cuts Store' or 'Brand: Peter England'."""
        text = re.sub(r"\s+", " ", html_lib.unescape(str(raw_brand or ""))).strip()
        if not text:
            return ""
        text = re.sub(r"^visit\s+the\s+(.+?)\s+store$", r"\1", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"^(?:brand|store)\s*:\s*", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"^by\s+", "", text, flags=re.IGNORECASE).strip()
        if text.lower() in cls.PLATFORM_STORE_NAMES or text.lower() in cls.GENERIC_DESCRIPTOR_WORDS:
            return ""
        return text

    @classmethod
    def normalize_brand(cls, brand_str):
        """Normalize brand text into comparable lowercase token string, empty if generic/store fallback."""
        cleaned = cls.clean_brand_name(brand_str)
        if not cleaned:
            return ""
        norm = re.sub(r"[^a-z0-9\s]", " ", cleaned.lower())
        norm = re.sub(r"\s+", " ", norm).strip()
        if not norm or norm in cls.PLATFORM_STORE_NAMES or norm in cls.GENERIC_DESCRIPTOR_WORDS:
            return ""
        # Strip trailing store/official words if brand name remains
        tokens = [t for t in norm.split() if t not in {"official", "store", "india"}]
        norm = " ".join(tokens).strip()
        if not norm or norm in cls.PLATFORM_STORE_NAMES or norm in cls.GENERIC_DESCRIPTOR_WORDS:
            return ""
        return norm

    @classmethod
    def brands_match(cls, brand_a, brand_b):
        """Return True when two brand labels represent the same brand."""
        na = cls.normalize_brand(brand_a)
        nb = cls.normalize_brand(brand_b)
        if not na or not nb:
            return False
        if na == nb:
            return True
        if na.replace(" ", "") == nb.replace(" ", ""):
            return True
        ta = na.split()
        tb = nb.split()
        if set(ta) == set(tb):
            return True
        # Allow multi-word prefix sub-lines like 'Peter England' vs 'Peter England University'
        shorter, longer = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
        if len(shorter) >= 2 and longer[: len(shorter)] == shorter:
            return True
        return False

    @classmethod
    def infer_brand_from_title_or_url(cls, title, url="", platform=""):
        """Extract likely brand prefix from Flipkart/Amazon URL slug or leading title words."""
        # 1. Try Flipkart slug (e.g. /jump-cuts-printed-men-hooded-neck-.../p/itm...)
        if url:
            fk_slug_m = re.search(r"flipkart\.com/([a-z0-9\-]+)/p/itm", url, flags=re.IGNORECASE)
            if fk_slug_m:
                slug_tokens = [t for t in fk_slug_m.group(1).lower().split("-") if t]
                brand_tokens = []
                for tok in slug_tokens:
                    if tok in cls.GENERIC_DESCRIPTOR_WORDS or tok in cls.PLATFORM_STORE_NAMES:
                        break
                    if any(ch.isdigit() for ch in tok):
                        break
                    brand_tokens.append(tok)
                    if len(brand_tokens) >= 3:
                        break
                if brand_tokens:
                    return " ".join(w.title() for w in brand_tokens)

        text = re.sub(r"\s+", " ", html_lib.unescape(str(title or ""))).strip()
        if not text:
            return ""

        # Explicit Amazon private-label prefix
        if text.lower().startswith("amazon brand - symbol"):
            return "Amazon Brand - Symbol"
        if text.lower().startswith("amazon basics"):
            return "Amazon Basics"

        # 2. Scan leading tokens from title until generic descriptor, punctuation divider, or model number
        raw_words = re.split(r"\s+", text)
        brand_words = []
        for idx, raw_w in enumerate(raw_words):
            clean_w = re.sub(r"[^a-zA-Z0-9&'.-]", "", raw_w)
            low = re.sub(r"[^a-z0-9]", "", clean_w.lower())
            if not low:
                continue
            if idx == 0 and low in cls.PLATFORM_STORE_NAMES:
                # Store name at index 0 is rarely a cross-platform brand unless Basics/Echo
                if len(raw_words) > 1 and re.sub(r"[^a-z0-9]", "", raw_words[1].lower()) in {"basics", "echo", "fire", "kindle"}:
                    brand_words.append(clean_w)
                    continue
                return ""
            if low in cls.GENERIC_DESCRIPTOR_WORDS or clean_w in {"|", "-", "/", ":"}:
                break
            if idx >= 1 and any(ch.isdigit() for ch in clean_w):
                # Likely a model number like WH-1000XM5 or iPhone 15 after brand
                break
            brand_words.append(clean_w.rstrip("'s") if clean_w.lower().endswith("'s") and idx > 0 else clean_w)
            if len(brand_words) >= 3:
                break

        candidate = " ".join(brand_words).strip()
        if cls.normalize_brand(candidate):
            return candidate
        return ""

    @staticmethod
    def simplify_search_query(product_name, max_words=7):
        """Distill a long store product title into a crisp search query retaining brand & product type."""
        cleaned = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", str(product_name or ""))
        cleaned = re.sub(r"\bt[\-\s]+shirt(s)?\b", r"tshirt\1", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"[^a-zA-Z0-9\s\-]", " ", cleaned)
        fillers = {"for", "with", "and", "the", "of", "in", "on", "by"}
        words = [w for w in cleaned.split() if len(w) > 1 and w.lower() not in fillers]
        return " ".join(words[:max_words]).strip() or str(product_name or "").strip()

    @staticmethod
    def _token_overlap_score(query, candidate_title):
        q_norm = re.sub(r"\bt[\-\s]+shirt(s)?\b", "tshirt", str(query or "").lower())
        c_norm = re.sub(r"\bt[\-\s]+shirt(s)?\b", "tshirt", str(candidate_title or "").lower())
        q_tokens = set(re.findall(r"[a-z0-9]+", q_norm))
        c_tokens = set(re.findall(r"[a-z0-9]+", c_norm))
        if not q_tokens or not c_tokens:
            return 0.0
        # Penalize common accessory words unless query itself asks for them
        accessory_words = {"case", "cover", "skin", "cable", "earpads", "cushion", "stand", "tempered", "guard"}
        penalty = 0.25 if (c_tokens & accessory_words) and not (q_tokens & accessory_words) else 0.0

        # Prioritize matching numeric/model tokens (e.g. '15', 'xm5', 's24') and penalize conflicting generation numbers
        q_nums = {t for t in q_tokens if any(ch.isdigit() for ch in t) and len(t) <= 4}
        c_nums = {t for t in c_tokens if any(ch.isdigit() for ch in t) and len(t) <= 4}
        model_bonus = 0.35 * len(q_nums & c_nums)
        model_mismatch_penalty = 0.45 if (q_nums and c_nums and not (q_nums & c_nums)) else 0.0

        return (len(q_tokens & c_tokens) / max(1, len(q_tokens))) + model_bonus - penalty - model_mismatch_penalty

    @classmethod
    def search_amazon_in(cls, query, limit=35, preferred_brand=None, return_all=False):
        """Fetch top matching product listing(s) from Amazon.in search results."""
        q = cls.simplify_search_query(query)
        if not q:
            return [] if return_all else None
        search_url = f"https://www.amazon.in/s?k={quote_plus(q)}"
        req = Request(
            search_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-IN,en;q=0.9",
            },
        )
        try:
            with urlopen(req, timeout=8) as resp:
                html_body = resp.read(600_000).decode("utf-8", "replace")
        except Exception:
            return [] if return_all else None

        if any(m in html_body.lower() for m in ("enter the characters you see below", "api-services-support@amazon.com")):
            return [] if return_all else None

        blocks = re.split(r'data-component-type="s-search-result"', html_body)
        norm_pref = cls.normalize_brand(preferred_brand) if preferred_brand else ""
        candidates = []
        for blk in blocks[1 : limit + 1]:
            asin_m = re.search(r'data-asin="(B0[A-Z0-9]{8})"', blk)
            if not asin_m:
                continue
            asin = asin_m.group(1)
            img_m = re.search(
                r'<img[^>]+class="s-image"[^>]+src="([^"]+)"[^>]*alt="([^"]+)"|<img[^>]+alt="([^"]+)"[^>]+class="s-image"[^>]+src="([^"]+)"',
                blk,
            )
            if not img_m:
                continue
            img_url = img_m.group(1) or img_m.group(4) or ""
            raw_title = html_lib.unescape(img_m.group(2) or img_m.group(3) or "").strip()
            is_sponsored = raw_title.lower().startswith("sponsored ad")
            title = re.sub(r"^Sponsored Ad\s*-\s*", "", raw_title, flags=re.IGNORECASE).strip()

            # Amazon apparel search cards often put the brand in the first <h2> block
            h2_matches = re.findall(r"<h2[^>]*>(.*?)</h2>", blk, flags=re.DOTALL)
            h2_clean = [
                re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", h))).strip()
                for h in h2_matches
            ]
            card_brand = ""
            if len(h2_clean) >= 2 and 1 < len(h2_clean[0]) <= 40:
                card_brand = cls.clean_brand_name(h2_clean[0]) or h2_clean[0]
            if not card_brand:
                card_brand = cls.infer_brand_from_title_or_url(title, platform="Amazon") or "Amazon"

            display_title = title
            if card_brand and card_brand.lower() not in ("amazon", "generic") and card_brand.lower() not in title.lower():
                display_title = f"{card_brand} {title}"

            price_m = re.search(r'class="a-price-whole">([\d,]+)', blk)
            price_val = _parse_price_number(price_m.group(1)) if price_m else 0.0
            if not price_val or price_val <= 0:
                continue

            rating_m = re.search(r"([\d.]+)\s+out of 5 stars", blk)
            rating_val = round(float(rating_m.group(1)), 2) if rating_m else 0.0

            score = cls._token_overlap_score(q, f"{card_brand} {title}") - (0.20 if is_sponsored else 0.0)
            brand_matched = False
            if norm_pref:
                if cls.brands_match(card_brand, preferred_brand) or norm_pref in title.lower():
                    score += 2.5
                    brand_matched = True
                elif cls.normalize_brand(card_brand):
                    score -= 1.5
                    if is_sponsored:
                        score -= 0.8

            candidates.append(
                (
                    score,
                    {
                        "_id": f"amz-{asin}",
                        "isExternal": True,
                        "platform": "Amazon",
                        "productName": display_title,
                        "brand": card_brand or "Amazon",
                        "brandMatched": brand_matched,
                        "isSponsored": is_sponsored,
                        "price": price_val,
                        "finalPrice": price_val,
                        "discount": 0.0,
                        "currency": "INR",
                        "averageRating": rating_val,
                        "totalReviews": 0,
                        "productImage": img_url,
                        "sourceUrl": f"https://www.amazon.in/dp/{asin}",
                        "searchUrl": search_url,
                        "positiveReviewPercentage": round((rating_val / 5.0) * 100.0, 1) if rating_val else 0.0,
                        "negativeReviewPercentage": 0.0,
                        "averageSentimentScore": 0.0,
                    },
                )
            )

        if not candidates:
            return [] if return_all else None
        candidates.sort(key=lambda item: item[0], reverse=True)
        if return_all:
            return [c[1] for c in candidates]
        return candidates[0][1]

    @classmethod
    def search_flipkart(cls, query, limit=35, preferred_brand=None, return_all=False):
        """Fetch top matching product listing(s) from Flipkart search results."""
        q = cls.simplify_search_query(query)
        if not q:
            return [] if return_all else None
        search_url = f"https://www.flipkart.com/search?q={quote_plus(q)}"
        req = Request(
            search_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-IN,en;q=0.9",
            },
        )
        try:
            with urlopen(req, timeout=8) as resp:
                html_body = resp.read(600_000).decode("utf-8", "replace")
        except Exception:
            return [] if return_all else None

        cards = re.split(r'data-id="([A-Z0-9]+)"', html_body)
        norm_pref = cls.normalize_brand(preferred_brand) if preferred_brand else ""
        candidates = []
        for i in range(1, min(len(cards) - 1, limit * 2 + 1), 2):
            did = cards[i]
            chunk = cards[i + 1][:7000]
            link_m = re.search(r'href="(/[^"]+/p/itm[a-zA-Z0-9]+[^"]*)"', chunk)
            if not link_m:
                continue
            rel_link = html_lib.unescape(link_m.group(1))
            full_link = f"https://www.flipkart.com{rel_link.split('&')[0]}"

            title_m = re.search(r'title="([^"]+)"', chunk) or re.search(r'alt="([^"]+)"', chunk)
            if not title_m:
                continue
            title = html_lib.unescape(title_m.group(1)).strip()

            fk_brand_m = re.search(
                r'<div[^>]*class="[^"]*(?:syl9yP|Fo1I0b|_2WkVRV|mEh187)[^"]*"[^>]*>([^<]+)</div>',
                chunk,
            )
            card_brand = (
                cls.clean_brand_name(fk_brand_m.group(1))
                if fk_brand_m
                else cls.infer_brand_from_title_or_url(title, url=full_link, platform="Flipkart")
            )
            if not card_brand:
                card_brand = cls.infer_brand_from_title_or_url(title, url=full_link, platform="Flipkart") or "Flipkart"

            display_title = title
            if card_brand and card_brand.lower() != "flipkart" and card_brand.lower() not in title.lower():
                display_title = f"{card_brand} {title}"

            sell_m = re.search(r'<div[^>]*class="[^"]*(?:Nx9bqj|hZ3P6w|_30jeq3)[^"]*"[^>]*>₹([\d,]+)', chunk)
            if sell_m:
                price_val = _parse_price_number(sell_m.group(1))
            else:
                all_p = re.findall(r">₹([\d,]+)<", chunk)
                price_val = _parse_price_number(all_p[0]) if all_p else 0.0
            if not price_val or price_val <= 0:
                continue

            rating_m = re.search(r">(\d\.\d)<", chunk)
            rating_val = round(float(rating_m.group(1)), 2) if rating_m else 0.0
            img_m = re.search(r'src="(https://rukminim[^"]+)"', chunk)
            img_url = img_m.group(1) if img_m else ""

            score = cls._token_overlap_score(q, f"{card_brand} {title}")
            brand_matched = False
            if norm_pref:
                if cls.brands_match(card_brand, preferred_brand) or norm_pref in title.lower() or norm_pref in full_link.lower():
                    score += 2.5
                    brand_matched = True
                elif cls.normalize_brand(card_brand):
                    score -= 1.5

            candidates.append(
                (
                    score,
                    {
                        "_id": f"fk-{did}",
                        "isExternal": True,
                        "platform": "Flipkart",
                        "productName": display_title,
                        "brand": card_brand or "Flipkart",
                        "brandMatched": brand_matched,
                        "price": price_val,
                        "finalPrice": price_val,
                        "discount": 0.0,
                        "currency": "INR",
                        "averageRating": rating_val,
                        "totalReviews": 0,
                        "productImage": img_url,
                        "sourceUrl": full_link,
                        "searchUrl": search_url,
                        "positiveReviewPercentage": round((rating_val / 5.0) * 100.0, 1) if rating_val else 0.0,
                        "negativeReviewPercentage": 0.0,
                        "averageSentimentScore": 0.0,
                    },
                )
            )

        if not candidates:
            return [] if return_all else None
        candidates.sort(key=lambda item: item[0], reverse=True)
        if return_all:
            return [c[1] for c in candidates]
        return candidates[0][1]
