"""Comprehensive end-to-end API, ML, and security test suite for SmartShop AI.

Covers all 15 testing requirements:
1. User registration (valid, invalid, duplicate, role-escalation guard)
2. Customer login (valid, invalid password, deactivated account)
3. Admin login & role enforcement
4. Product creation & image upload validation
5. Product update & ObjectId validation
6. Product deletion
7. Product search & filtering
8. Review submission, editing, deletion, & owner/admin RBAC
9. Real NLTK VADER sentiment analysis
10. Real trained SVM prediction & metrics
11. Combined SVM + VADER review analysis & product sentiment
12. Weighted recommendation generation (personalized, top-rated, trending, similar, history)
13. Product comparison
14. Admin dashboard & analytics endpoints
15. Protected routes, security headers, & sensitive field scrubbing
"""

import io
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
from bson import ObjectId
from werkzeug.security import generate_password_hash

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app  # noqa: E402


class SmartShopTestSuite(unittest.TestCase):
    """End-to-end Flask + ML + security test suite."""

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.testing = True
        cls.client = cls.app.test_client()

    def setUp(self):
        self.admin_id = str(ObjectId())
        self.cust1_id = str(ObjectId())
        self.cust2_id = str(ObjectId())
        self.cat_id = str(ObjectId())
        self.prod1_id = str(ObjectId())
        self.prod2_id = str(ObjectId())

        self.users = {
            "admin@smartshop.ai": {
                "_id": self.admin_id,
                "firstName": "System",
                "lastName": "Admin",
                "email": "admin@smartshop.ai",
                "phone": "9999999999",
                "passwordHash": generate_password_hash("Admin@123"),
                "role": "admin",
                "status": "active",
            },
            "cust1@test.com": {
                "_id": self.cust1_id,
                "firstName": "Aarav",
                "lastName": "Sharma",
                "email": "cust1@test.com",
                "phone": "9876543210",
                "passwordHash": generate_password_hash("Pass123"),
                "role": "customer",
                "status": "active",
            },
            "cust2@test.com": {
                "_id": self.cust2_id,
                "firstName": "Priya",
                "lastName": "Patel",
                "email": "cust2@test.com",
                "phone": "9123456789",
                "passwordHash": generate_password_hash("Pass123"),
                "role": "customer",
                "status": "active",
            },
        }
        self.prefs = {
            self.cust1_id: {
                "userId": self.cust1_id,
                "preferredCategories": [self.cat_id],
                "preferredBrands": ["Sony"],
                "minimumPrice": 100.0,
                "maximumPrice": 600.0,
                "preferredRating": 4.0,
            }
        }
        self.categories = {
            self.cat_id: {
                "_id": self.cat_id,
                "categoryName": "Headphones & Audio",
                "description": "Wireless headphones and speakers",
                "image": "",
            }
        }
        self.products = {
            self.prod1_id: {
                "_id": self.prod1_id,
                "productName": "Sony WH-1000XM5",
                "description": "Flagship ANC headphones",
                "brand": "Sony",
                "categoryId": self.cat_id,
                "price": 400.0,
                "discount": 10.0,
                "productImage": "",
                "specifications": {"Battery": "30 Hours", "ANC": "Yes"},
                "stock": 25,
                "averageRating": 4.8,
                "totalReviews": 5,
                "positiveReviewPercentage": 90.0,
                "negativeReviewPercentage": 0.0,
                "averageSentimentScore": 0.81,
            },
            self.prod2_id: {
                "_id": self.prod2_id,
                "productName": "JBL Flip 6",
                "description": "Portable waterproof speaker",
                "brand": "JBL",
                "categoryId": self.cat_id,
                "price": 130.0,
                "discount": 0.0,
                "productImage": "",
                "specifications": {"Battery": "12 Hours", "Waterproof": "IP67"},
                "stock": 40,
                "averageRating": 4.3,
                "totalReviews": 4,
                "positiveReviewPercentage": 75.0,
                "negativeReviewPercentage": 10.0,
                "averageSentimentScore": 0.52,
            },
        }
        self.reviews = {}
        self.activities = [
            {
                "_id": str(ObjectId()),
                "userId": self.cust1_id,
                "productId": self.prod1_id,
                "activityType": "view",
                "timestamp": "2026-12-07T10:00:00+00:00",
            }
        ]
        self.recommendations = []

    def _start_patches(self):
        def find_user_by_email(email, include_password=False):
            doc = self.users.get(str(email).strip().lower())
            if not doc:
                return None
            if include_password:
                return dict(doc)
            clean = dict(doc)
            clean.pop("passwordHash", None)
            return clean

        def find_user_by_id(uid, include_password=False):
            for doc in self.users.values():
                if doc["_id"] == uid:
                    if include_password:
                        return dict(doc)
                    clean = dict(doc)
                    clean.pop("passwordHash", None)
                    return clean
            return None

        def create_user(data, password_hash, role="customer", status="active"):
            uid = str(ObjectId())
            doc = {
                "_id": uid,
                "firstName": data["firstName"].strip(),
                "lastName": data["lastName"].strip(),
                "email": data["email"].strip().lower(),
                "phone": data.get("phone", ""),
                "passwordHash": password_hash,
                "role": role,
                "status": status,
            }
            self.users[doc["email"]] = doc
            clean = dict(doc)
            clean.pop("passwordHash", None)
            return clean

        def update_user(uid, updates):
            for doc in self.users.values():
                if doc["_id"] == uid:
                    doc.update(updates)
                    clean = dict(doc)
                    clean.pop("passwordHash", None)
                    return clean
            return None

        def create_product(data):
            pid = str(ObjectId())
            doc = {
                "_id": pid,
                "productName": data["productName"],
                "description": data["description"],
                "brand": data["brand"],
                "categoryId": str(data["categoryId"]),
                "price": float(data["price"]),
                "discount": float(data.get("discount", 0)),
                "productImage": data.get("productImage", ""),
                "specifications": data.get("specifications", {}),
                "stock": int(data.get("stock", 0)),
                "averageRating": 0.0,
                "totalReviews": 0,
                "positiveReviewPercentage": 0.0,
                "negativeReviewPercentage": 0.0,
                "averageSentimentScore": 0.0,
            }
            self.products[pid] = doc
            return doc

        def update_product(pid, updates):
            if pid not in self.products:
                return None
            self.products[pid].update(updates)
            return self.products[pid]

        def delete_product(pid):
            return self.products.pop(pid, None) is not None

        def create_review(uid, pid, text, rating, analysis=None):
            rid = str(ObjectId())
            doc = {
                "_id": rid,
                "userId": uid,
                "productId": pid,
                "reviewText": text,
                "rating": rating,
                **(analysis or {}),
            }
            self.reviews[rid] = doc
            return doc

        def update_review(rid, updates):
            self.reviews[rid].update(updates)
            return self.reviews[rid]

        def delete_review(rid):
            return self.reviews.pop(rid, None) is not None

        def compute_stats(pid):
            revs = [r for r in self.reviews.values() if r["productId"] == pid]
            if not revs:
                return {
                    "totalReviews": 0,
                    "averageRating": 0.0,
                    "positiveReviewPercentage": 0.0,
                    "negativeReviewPercentage": 0.0,
                    "averageSentimentScore": 0.0,
                }
            pos = sum(1 for r in revs if r.get("vaderSentiment") == "Positive" or r.get("svmSentiment") == "Positive")
            neg = sum(1 for r in revs if r.get("vaderSentiment") == "Negative" or r.get("svmSentiment") == "Negative")
            return {
                "totalReviews": len(revs),
                "averageRating": round(sum(r["rating"] for r in revs) / len(revs), 2),
                "positiveReviewPercentage": round((pos / len(revs)) * 100.0, 2),
                "negativeReviewPercentage": round((neg / len(revs)) * 100.0, 2),
                "averageSentimentScore": round(sum(r.get("vaderCompound", 0.0) for r in revs) / len(revs), 4),
            }

        user_col_mock = MagicMock()
        user_col_mock.find.return_value = [
            {"_id": ObjectId(u["_id"]), "firstName": u["firstName"], "lastName": u["lastName"]}
            for u in self.users.values()
        ]
        prod_col_mock = MagicMock()
        prod_col_mock.find.return_value = [
            {"_id": ObjectId(p["_id"]), "productName": p["productName"]}
            for p in self.products.values()
        ]
        prod_col_mock.distinct.return_value = ["Sony", "JBL"]
        prod_col_mock.aggregate.return_value = [{"_id": ObjectId(self.cat_id), "count": 2}]
        prod_col_mock.count_documents.return_value = 2

        rev_col_mock = MagicMock()
        rev_col_mock.aggregate.return_value = []
        act_col_mock = MagicMock()
        act_col_mock.aggregate.return_value = [{"_id": ObjectId(self.prod1_id), "views": 10}]

        self.patchers = [
            patch("services.auth_service.UserModel.find_by_email", side_effect=find_user_by_email),
            patch("services.auth_service.UserModel.find_by_id", side_effect=find_user_by_id),
            patch("services.auth_service.UserModel.create", side_effect=create_user),
            patch("services.auth_service.UserModel.update_by_id", side_effect=update_user),
            patch("services.auth_service.UserPreferencesModel.get_by_user_id", side_effect=lambda u: self.prefs.get(u, {})),
            patch("services.auth_service.UserPreferencesModel.upsert_for_user", side_effect=lambda u, d: self.prefs.setdefault(u, d)),
            patch("middleware.auth_middleware.UserModel.find_by_id", side_effect=find_user_by_id),
            patch("services.category_service.CategoryModel.find_all", side_effect=lambda: list(self.categories.values())),
            patch("services.category_service.CategoryModel.find_by_id", side_effect=lambda cid: self.categories.get(cid)),
            patch("services.category_service.ProductModel.collection", return_value=prod_col_mock),
            patch("services.product_service.CategoryModel.find_all", side_effect=lambda: list(self.categories.values())),
            patch("services.product_service.CategoryModel.find_by_id", side_effect=lambda cid: self.categories.get(cid)),
            patch("services.product_service.ProductModel.find_all", side_effect=lambda search="", page=1, limit=12, **kw: {"items": [p for p in self.products.values() if search.lower() in p["productName"].lower() or search.lower() in p["brand"].lower()], "total": len(self.products), "page": page, "limit": limit}),
            patch("services.product_service.ProductModel.find_by_id", side_effect=lambda pid: self.products.get(pid)),
            patch("services.product_service.ProductModel.find_by_ids", side_effect=lambda ids: [self.products[i] for i in ids if i in self.products]),
            patch("services.product_service.ProductModel.create", side_effect=create_product),
            patch("services.product_service.ProductModel.update_by_id", side_effect=update_product),
            patch("services.product_service.ProductModel.delete_by_id", side_effect=delete_product),
            patch("services.product_service.ProductModel.collection", return_value=prod_col_mock),
            patch("services.product_service.UserActivityModel.log_activity", side_effect=lambda u, p, t: self.activities.append({"_id": str(ObjectId()), "userId": u, "productId": p, "activityType": t})),
            patch("services.review_service.ProductModel.find_by_id", side_effect=lambda pid: self.products.get(pid)),
            patch("services.review_service.ProductModel.update_sentiment_and_rating_stats", side_effect=lambda pid, st: update_product(pid, st)),
            patch("services.review_service.ReviewModel.create", side_effect=create_review),
            patch("services.review_service.ReviewModel.find_by_id", side_effect=lambda rid: self.reviews.get(rid)),
            patch("services.review_service.ReviewModel.find_by_product", side_effect=lambda pid, sentiment=None: [r for r in self.reviews.values() if r["productId"] == pid]),
            patch("services.review_service.ReviewModel.find_by_user", side_effect=lambda uid: [r for r in self.reviews.values() if r["userId"] == uid]),
            patch("services.review_service.ReviewModel.update_by_id", side_effect=update_review),
            patch("services.review_service.ReviewModel.delete_by_id", side_effect=delete_review),
            patch("services.review_service.ReviewModel.compute_product_stats", side_effect=compute_stats),
            patch("services.review_service.UserActivityModel.log_activity", side_effect=lambda u, p, t: self.activities.append({"_id": str(ObjectId()), "userId": u, "productId": p, "activityType": t})),
            patch("services.review_service.UserModel.collection", return_value=user_col_mock),
            patch("services.review_service.ProductModel.collection", return_value=prod_col_mock),
            patch("controllers.ai_controller.ProductModel.find_by_id", side_effect=lambda pid: self.products.get(pid)),
            patch("controllers.ai_controller.ReviewModel.find_by_product", side_effect=lambda pid: [r for r in self.reviews.values() if r["productId"] == pid]),
            patch("services.recommendation_service.UserPreferencesModel.get_by_user_id", side_effect=lambda u: self.prefs.get(u, {})),
            patch("services.recommendation_service.UserActivityModel.find_by_user", side_effect=lambda u, **kw: [a for a in self.activities if a["userId"] == u]),
            patch("services.recommendation_service.ReviewModel.collection", return_value=rev_col_mock),
            patch("services.recommendation_service.UserActivityModel.collection", return_value=act_col_mock),
            patch("services.recommendation_service.RecommendationModel.clear_for_user"),
            patch("services.recommendation_service.RecommendationModel.save_many", side_effect=lambda items: self.recommendations.extend(items)),
            patch("services.admin_service.CategoryModel.find_all", side_effect=lambda: list(self.categories.values())),
            patch("services.admin_service.UserModel.count_users", return_value=2),
            patch("services.admin_service.ProductModel.count", side_effect=lambda: len(self.products)),
            patch("services.admin_service.CategoryModel.count", side_effect=lambda: len(self.categories)),
            patch("services.admin_service.ReviewModel.sentiment_breakdown", return_value={"Positive": 5, "Negative": 1, "Neutral": 1, "Total": 7}),
            patch("services.admin_service.RecommendationModel.count", return_value=4),
            patch("services.admin_service.RecommendationModel.top_recommended_products", return_value=[{"productId": self.prod1_id, "recommendationCount": 3, "averageScore": 91.0}]),
            patch("services.admin_service.UserActivityModel.get_most_viewed_products", return_value=[{"productId": self.prod1_id, "viewCount": 10}]),
            patch("services.admin_service.UserModel.list_users", return_value={"items": [find_user_by_id(self.cust1_id)], "total": 1, "page": 1, "limit": 25}),
            patch("services.admin_service.UserModel.find_by_id", side_effect=find_user_by_id),
            patch("services.admin_service.UserModel.update_by_id", side_effect=update_user),
            patch("services.admin_service.ReviewModel.find_all", return_value={"items": [], "total": 0, "page": 1, "limit": 50}),
        ]
        for p in self.patchers:
            p.start()

    def _stop_patches(self):
        for p in reversed(self.patchers):
            p.stop()

    def _login(self, email, password, expected_role=None):
        payload = {"email": email, "password": password}
        if expected_role:
            payload["expectedRole"] = expected_role
        return self.client.post("/api/auth/login", json=payload)

    def test_01_auth_registration_login_and_security(self):
        self._start_patches()
        try:
            # Invalid registration
            r_bad = self.client.post("/api/auth/register", json={"email": "bad"})
            self.assertEqual(r_bad.status_code, 400)

            # Valid registration (attempts role escalation -> must remain customer!)
            r_reg = self.client.post(
                "/api/auth/register",
                json={
                    "firstName": "Neha",
                    "lastName": "Verma",
                    "email": "neha@test.com",
                    "phone": "9876501234",
                    "password": "Password1",
                    "confirmPassword": "Password1",
                    "role": "admin",
                },
            )
            self.assertEqual(r_reg.status_code, 201)
            user = r_reg.get_json()["data"]["user"]
            self.assertEqual(user["role"], "customer")
            self.assertNotIn("passwordHash", user)

            # Duplicate email rejected
            r_dup = self.client.post(
                "/api/auth/register",
                json={
                    "firstName": "Neha",
                    "lastName": "Verma",
                    "email": "neha@test.com",
                    "phone": "9876501234",
                    "password": "Password1",
                },
            )
            self.assertEqual(r_dup.status_code, 409)

            # Wrong password & admin portal role mismatch
            self.assertEqual(self._login("cust1@test.com", "WrongPass").status_code, 401)
            self.assertEqual(self._login("cust1@test.com", "Pass123", expected_role="admin").status_code, 403)

            # Valid customer & admin login
            r_adm = self._login("admin@smartshop.ai", "Admin@123", expected_role="admin")
            self.assertEqual(r_adm.status_code, 200)
            self.assertEqual(r_adm.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(r_adm.headers.get("X-Frame-Options"), "SAMEORIGIN")
        finally:
            self._stop_patches()

    def test_02_products_search_upload_and_comparison(self):
        self._start_patches()
        try:
            cust_tok = self._login("cust1@test.com", "Pass123").get_json()["data"]["token"]
            adm_tok = self._login("admin@smartshop.ai", "Admin@123").get_json()["data"]["token"]

            # Unauthorized & Customer blocked from creating products
            self.assertEqual(self.client.post("/api/products", json={}).status_code, 401)
            self.assertEqual(
                self.client.post(
                    "/api/products",
                    json={"productName": "X", "description": "Desc", "brand": "B", "categoryId": self.cat_id, "price": 10},
                    headers={"Authorization": f"Bearer {cust_tok}"},
                ).status_code,
                403,
            )

            # Reject unsafe .exe file upload
            r_exe = self.client.post(
                "/api/products",
                data={
                    "productName": "Bad Upload",
                    "description": "Testing unsafe upload rejection",
                    "brand": "Test",
                    "categoryId": self.cat_id,
                    "price": "50",
                    "productImage": (io.BytesIO(b"MZ"), "payload.exe"),
                },
                headers={"Authorization": f"Bearer {adm_tok}"},
            )
            self.assertEqual(r_exe.status_code, 400)

            # Admin CRUD
            r_cre = self.client.post(
                "/api/products",
                json={
                    "productName": "Bose QuietComfort",
                    "description": "Premium noise canceling earbuds",
                    "brand": "Bose",
                    "categoryId": self.cat_id,
                    "price": 250.0,
                    "discount": 10,
                    "stock": 15,
                },
                headers={"Authorization": f"Bearer {adm_tok}"},
            )
            self.assertEqual(r_cre.status_code, 201)
            new_pid = r_cre.get_json()["data"]["_id"]

            self.assertEqual(
                self.client.put(
                    f"/api/products/{new_pid}",
                    json={"stock": 30},
                    headers={"Authorization": f"Bearer {adm_tok}"},
                ).status_code,
                200,
            )
            self.assertEqual(self.client.get("/api/products/search?q=Sony").status_code, 200)
            self.assertEqual(self.client.get(f"/api/products/{self.prod1_id}").status_code, 200)
            self.assertEqual(
                self.client.delete(f"/api/products/{new_pid}", headers={"Authorization": f"Bearer {adm_tok}"}).status_code,
                200,
            )

            # Comparison
            self.assertEqual(self.client.post("/api/products/compare", json={"productIds": [self.prod1_id]}).status_code, 400)
            r_cmp = self.client.post("/api/products/compare", json={"productIds": [self.prod1_id, self.prod2_id]})
            self.assertEqual(r_cmp.status_code, 200)
            self.assertEqual(r_cmp.get_json()["data"]["bestProductId"], self.prod1_id)

            # External link import (SSRF guard + URL slug + sample review sentiment + cross-platform compare)
            r_ssrf = self.client.post("/api/products/import-link", json={"url": "http://127.0.0.1:5000/api/health"})
            self.assertEqual(r_ssrf.status_code, 400)

            sample_html = (
                '<html><head><title>Sony WH-1000XM5 Headphones : Amazon.in</title></head><body>'
                '<script type="application/ld+json">'
                '{"@type":"Product","name":"Sony WH-1000XM5","brand":{"name":"Sony"},'
                '"offers":{"price":"29990","priceCurrency":"INR"},'
                '"aggregateRating":{"ratingValue":"4.6","reviewCount":"120"},'
                '"review":[{"reviewBody":"Excellent sound quality and amazing noise cancellation!"}]}'
                '</script></body></html>'
            ).encode("utf-8")
            fake_resp = MagicMock()
            fake_resp.read.return_value = sample_html
            fake_resp.headers.get_content_charset.return_value = "utf-8"
            fake_resp.__enter__.return_value = fake_resp
            fake_resp.__exit__.return_value = False

            with patch("services.external_product_service.urlopen", return_value=fake_resp):
                r_imp = self.client.post(
                    "/api/products/import-link",
                    json={"url": "https://www.amazon.in/Sony-WH-1000XM5/dp/B09XS7JWHH"},
                )
            self.assertEqual(r_imp.status_code, 200)
            ext_prod = r_imp.get_json()["data"]["product"]
            self.assertEqual(ext_prod["platform"], "Amazon")
            self.assertEqual(ext_prod["price"], 29990.0)
            self.assertGreater(ext_prod["positiveReviewPercentage"], 50.0)

            r_xplat = self.client.post(
                "/api/products/compare",
                json={"productIds": [self.prod1_id], "externalProducts": [ext_prod]},
            )
            self.assertEqual(r_xplat.status_code, 200)
            self.assertEqual(len(r_xplat.get_json()["data"]["products"]), 2)
        finally:
            self._stop_patches()

    def test_04_pico_smartbuy_fake_review_and_price_prediction(self):
        self._start_patches()
        try:
            # 1. Fake review detection (TF-IDF + Random Forest)
            r_fake = self.client.post(
                "/api/ai/detect-fake-review",
                json={"reviewText": "BEST PRODUCT EVER!! BUY NOW 100% GENUINE MUST BUY AMAZING AMAZING FIVE STARS!!!!!"},
            )
            self.assertEqual(r_fake.status_code, 200)
            self.assertTrue(r_fake.get_json()["data"]["isFake"])

            r_real = self.client.post(
                "/api/ai/detect-fake-review",
                json={"reviewText": "Used these Sony headphones on a 9-hour flight. ANC worked well, earcups got slightly warm."},
            )
            self.assertEqual(r_real.status_code, 200)
            self.assertFalse(r_real.get_json()["data"]["isFake"])

            # 2. Model comparison benchmark metrics
            r_m = self.client.get("/api/ai/model-metrics")
            self.assertEqual(r_m.status_code, 200)
            comp = r_m.get_json()["data"]["modelComparison"]
            self.assertIn("SVM (LinearSVC)", comp)
            self.assertIn("Naive Bayes (MultinomialNB)", comp)

            # 3. Catalog product SmartBuy AI insights (Value Score + Buying Decision + 7-day Price Prediction)
            with patch("services.smart_buy_service.ProductModel.find_by_id", return_value=self.products[self.prod1_id]), patch(
                "services.smart_buy_service.ReviewModel.find_by_product",
                return_value=[{"reviewText": "Battery lasted 28 hours and ANC is very solid on flights."}],
            ):
                r_ins = self.client.get(f"/api/ai/product-insights/{self.prod1_id}")
            self.assertEqual(r_ins.status_code, 200)
            ins = r_ins.get_json()["data"]
            self.assertIn(ins["buyingDecision"], ("BUY NOW", "CONSIDER", "WAIT FOR SALE"))
            self.assertEqual(len(ins["pricePrediction"]["history30Days"]), 30)
            self.assertEqual(len(ins["pricePrediction"]["predictions7Days"]), 7)
            self.assertEqual(len(ins["storeLinks"]), 10)

            # 4. SmartBuy AI 3-mode analysis (name + image upload + PriceQ Amazon vs Flipkart structure + price alert)
            r_name = self.client.post(
                "/api/ai/smart-analyze",
                json={
                    "productName": "Sony WH-1000XM5",
                    "sampleReviews": "Great comfort on flights!",
                    "skipLiveLookup": True,
                },
            )
            self.assertEqual(r_name.status_code, 200)
            d_name = r_name.get_json()["data"]
            self.assertEqual(d_name["inputMode"], "name")
            self.assertIn("amazonVsFlipkart", d_name)

            r_img = self.client.post(
                "/api/ai/smart-analyze",
                data={
                    "productName": "Sony",
                    "skipLiveLookup": "true",
                    "productImage": (io.BytesIO(b"fakeimgdata"), "sony-headphones.png"),
                },
            )
            self.assertEqual(r_img.status_code, 200)
            self.assertEqual(r_img.get_json()["data"]["inputMode"], "image")

            with patch(
                "controllers.ai_controller.PriceAlertModel.create",
                return_value={"_id": str(ObjectId()), "status": "active", "targetPrice": 24000.0},
            ):
                r_alert = self.client.post(
                    "/api/ai/price-alerts",
                    json={"email": "cust1@test.com", "productName": "Sony WH-1000XM5", "targetPrice": 24000},
                )
            self.assertEqual(r_alert.status_code, 201)
        finally:
            self._stop_patches()

    def test_03_reviews_vader_svm_recommendations_and_admin(self):
        self._start_patches()
        try:
            cust1_tok = self._login("cust1@test.com", "Pass123").get_json()["data"]["token"]
            cust2_tok = self._login("cust2@test.com", "Pass123").get_json()["data"]["token"]
            adm_tok = self._login("admin@smartshop.ai", "Admin@123").get_json()["data"]["token"]

            # Real VADER & SVM endpoints
            r_vader = self.client.post(
                "/api/ai/analyze-sentiment",
                json={"reviewText": "The product quality is excellent. I really love this product!"},
            )
            self.assertEqual(r_vader.status_code, 200)
            self.assertEqual(r_vader.get_json()["data"]["sentiment"], "Positive")
            self.assertGreaterEqual(r_vader.get_json()["data"]["compound"], 0.05)

            r_svm = self.client.post(
                "/api/ai/predict-svm",
                json={"reviewText": "Terrible durability, broke quickly and not worth buying."},
            )
            self.assertEqual(r_svm.status_code, 200)
            self.assertEqual(r_svm.get_json()["data"]["sentiment"], "Negative")

            r_metrics = self.client.get("/api/ai/model-metrics")
            self.assertEqual(r_metrics.status_code, 200)
            self.assertGreater(r_metrics.get_json()["data"]["accuracy"], 0.5)

            # Review submission triggers real SVM + VADER analysis
            r_rev = self.client.post(
                "/api/reviews",
                json={
                    "productId": self.prod1_id,
                    "reviewText": "Outstanding noise cancellation and super comfortable!",
                    "rating": 5,
                },
                headers={"Authorization": f"Bearer {cust1_tok}"},
            )
            self.assertEqual(r_rev.status_code, 201)
            rev_data = r_rev.get_json()["data"]
            self.assertEqual(rev_data["analysisStatus"], "completed")
            self.assertEqual(rev_data["vaderSentiment"], "Positive")
            self.assertEqual(rev_data["svmSentiment"], "Positive")
            rid = rev_data["_id"]

            # Owner vs non-owner RBAC on review edit/delete
            self.assertEqual(
                self.client.put(
                    f"/api/reviews/{rid}",
                    json={"reviewText": "Tampered", "rating": 1},
                    headers={"Authorization": f"Bearer {cust2_tok}"},
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.put(
                    f"/api/reviews/{rid}",
                    json={"reviewText": "Updated: still awesome battery!", "rating": 5},
                    headers={"Authorization": f"Bearer {cust1_tok}"},
                ).status_code,
                200,
            )

            # Recommendations
            r_pers = self.client.get("/api/recommendations/personalized", headers={"Authorization": f"Bearer {cust1_tok}"})
            self.assertEqual(r_pers.status_code, 200)
            self.assertGreater(len(r_pers.get_json()["data"]), 0)
            self.assertEqual(self.client.get("/api/recommendations/top-rated").status_code, 200)
            self.assertEqual(self.client.get("/api/recommendations/trending").status_code, 200)
            self.assertEqual(self.client.get(f"/api/recommendations/similar/{self.prod1_id}").status_code, 200)
            self.assertEqual(
                self.client.get("/api/recommendations/history", headers={"Authorization": f"Bearer {cust1_tok}"}).status_code,
                200,
            )

            # Admin analytics & customer deactivation guard
            self.assertEqual(self.client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {cust1_tok}"}).status_code, 403)
            self.assertEqual(self.client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {adm_tok}"}).status_code, 200)
            self.assertEqual(self.client.get("/api/admin/sentiment-statistics", headers={"Authorization": f"Bearer {adm_tok}"}).status_code, 200)
            self.assertEqual(self.client.get("/api/admin/recommendation-statistics", headers={"Authorization": f"Bearer {adm_tok}"}).status_code, 200)
            self.assertEqual(
                self.client.put(
                    f"/api/admin/users/{self.admin_id}/status",
                    json={"status": "inactive"},
                    headers={"Authorization": f"Bearer {adm_tok}"},
                ).status_code,
                400,
            )
            self.assertEqual(
                self.client.put(
                    f"/api/admin/users/{self.cust2_id}/status",
                    json={"status": "inactive"},
                    headers={"Authorization": f"Bearer {adm_tok}"},
                ).status_code,
                200,
            )
            # Deactivated customer can no longer log in
            self.assertEqual(self._login("cust2@test.com", "Pass123").status_code, 403)
        finally:
            self._stop_patches()

    def test_04_cross_store_same_brand_matching(self):
        self._start_patches()
        try:
            from services.external_product_service import ExternalProductService
            from services.smart_buy_service import SmartBuyService

            # Verify brand normalization and title/slug inference
            self.assertEqual(
                ExternalProductService.clean_brand_name("Visit the Jump Cuts Store"),
                "Jump Cuts",
            )
            self.assertEqual(
                ExternalProductService.infer_brand_from_title_or_url(
                    "Jump Cuts Mens Printed Hooded Neck Full Sleeve Cotton Blend Tshirt",
                    url="https://www.amazon.in/Jump-Cuts-Printed-Hooded-Sleeve/dp/B0FH719D9W",
                    platform="Amazon",
                ),
                "Jump Cuts",
            )
            self.assertEqual(
                ExternalProductService.infer_brand_from_title_or_url(
                    "Men Regular Fit Solid Button Down Collar Formal Shirt",
                    url="https://www.flipkart.com/jump-cuts-printed-men-hooded-neck-black-purple-t-shirt/p/itm31459a40d19a1",
                    platform="Flipkart",
                ),
                "Jump Cuts",
            )
            self.assertTrue(ExternalProductService.brands_match("Jump Cuts", "JUMP CUTS"))
            self.assertTrue(ExternalProductService.brands_match("Peter England", "Peter England University"))
            self.assertFalse(ExternalProductService.brands_match("Amazon Brand - Symbol", "VeBNoR"))

            # Scenario A: Source is Amazon Jump Cuts -> picks Flipkart Jump Cuts (same brand)
            source_amz = {
                "_id": "amz-B0FH719D9W",
                "platform": "Amazon",
                "productName": "Jump Cuts Mens Printed Hooded Neck Full Sleeve Cotton Blend Tshirt",
                "brand": "Jump Cuts",
                "price": 380.0,
                "finalPrice": 380.0,
                "averageRating": 4.1,
            }
            fk_candidates = [
                {
                    "_id": "fk-other",
                    "platform": "Flipkart",
                    "productName": "VeBNoR Men Printed Hooded Tshirt",
                    "brand": "VeBNoR",
                    "price": 210.0,
                    "finalPrice": 210.0,
                    "averageRating": 3.8,
                },
                {
                    "_id": "fk-jc",
                    "platform": "Flipkart",
                    "productName": "Jump Cuts Printed Men Hooded Neck Black Purple T-Shirt",
                    "brand": "Jump Cuts",
                    "price": 220.0,
                    "finalPrice": 220.0,
                    "averageRating": 4.2,
                },
            ]
            with patch(
                "services.external_product_service.ExternalProductService.search_flipkart",
                return_value=fk_candidates,
            ):
                cmp_jump = SmartBuyService.build_amazon_vs_flipkart_comparison(
                    source_amz["productName"],
                    source_product=source_amz,
                    preferred_brand="Jump Cuts",
                )
            self.assertTrue(cmp_jump["isSameBrand"])
            self.assertEqual(cmp_jump["matchStatus"], "EXACT_SAME_BRAND")
            self.assertEqual(cmp_jump["flipkartDeal"]["brand"], "Jump Cuts")
            self.assertEqual(cmp_jump["cheaperStore"], "Flipkart")

            # Scenario B: Generic "formal shirt" pairs shared brand even when top items differ
            amz_shirts = [
                {
                    "_id": "amz-sym",
                    "platform": "Amazon",
                    "productName": "Amazon Brand - Symbol Men's Solid Formal Shirt",
                    "brand": "Amazon Brand - Symbol",
                    "price": 549.0,
                    "finalPrice": 549.0,
                    "averageRating": 3.9,
                },
                {
                    "_id": "amz-pe",
                    "platform": "Amazon",
                    "productName": "Peter England Men's Solid Regular Fit Formal Shirt",
                    "brand": "Peter England",
                    "price": 999.0,
                    "finalPrice": 999.0,
                    "averageRating": 4.3,
                },
            ]
            fk_shirts = [
                {
                    "_id": "fk-veb",
                    "platform": "Flipkart",
                    "productName": "VeBNoR Men Regular Fit Solid Formal Shirt",
                    "brand": "VeBNoR",
                    "price": 306.0,
                    "finalPrice": 306.0,
                    "averageRating": 3.7,
                },
                {
                    "_id": "fk-pe",
                    "platform": "Flipkart",
                    "productName": "Peter England Men Solid Formal Shirt",
                    "brand": "Peter England",
                    "price": 849.0,
                    "finalPrice": 849.0,
                    "averageRating": 4.2,
                },
            ]
            with (
                patch(
                    "services.external_product_service.ExternalProductService.search_amazon_in",
                    return_value=amz_shirts,
                ),
                patch(
                    "services.external_product_service.ExternalProductService.search_flipkart",
                    return_value=fk_shirts,
                ),
            ):
                cmp_formal = SmartBuyService.build_amazon_vs_flipkart_comparison("formal shirt")
            self.assertTrue(cmp_formal["isSameBrand"])
            self.assertEqual(cmp_formal["matchStatus"], "EXACT_SAME_BRAND")
            self.assertEqual(cmp_formal["amazonBrand"], "Peter England")
            self.assertEqual(cmp_formal["flipkartBrand"], "Peter England")

            # Scenario C: Exclusive brands flag SIMILAR_PRODUCT_DIFFERENT_BRAND honestly
            with (
                patch(
                    "services.external_product_service.ExternalProductService.search_amazon_in",
                    return_value=[amz_shirts[0]],
                ),
                patch(
                    "services.external_product_service.ExternalProductService.search_flipkart",
                    return_value=[fk_shirts[0]],
                ),
            ):
                cmp_diff = SmartBuyService.build_amazon_vs_flipkart_comparison("formal shirt")
            self.assertFalse(cmp_diff["isSameBrand"])
            self.assertEqual(cmp_diff["matchStatus"], "SIMILAR_PRODUCT_DIFFERENT_BRAND")
        finally:
            self._stop_patches()


if __name__ == "__main__":
    unittest.main(verbosity=2)
