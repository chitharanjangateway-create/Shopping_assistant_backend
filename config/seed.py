"""Idempotent seed script for initializing MongoDB collections with Amazon & Flipkart catalog data."""

import os
import sys
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

# Ensure backend root is importable when executed directly
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

load_dotenv(os.path.join(BACKEND_DIR, ".env"))

from config.database import init_db  # noqa: E402
from models import (  # noqa: E402
    CategoryModel,
    ProductModel,
    ReviewModel,
    UserActivityModel,
    UserModel,
    UserPreferencesModel,
)


SEED_CATEGORIES = [
    {
        "categoryName": "Headphones & Audio",
        "description": "Wireless headphones, earbuds, studio monitors, and portable speakers.",
        "image": "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Smartphones",
        "description": "5G flagship smartphones, camera phones, and mobile accessories.",
        "image": "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Laptops & Computing",
        "description": "Ultrabooks, creator laptops, mechanical keyboards, and displays.",
        "image": "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Wearables",
        "description": "Smartwatches, fitness trackers, and health monitoring bands.",
        "image": "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Smart Home",
        "description": "Smart speakers, security cameras, and connected home appliances.",
        "image": "https://images.unsplash.com/photo-1558002038-1055907df827?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Fashion & Footwear",
        "description": "Running shoes, sneakers, backpacks, and everyday lifestyle gear.",
        "image": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Home & Kitchen Appliances",
        "description": "Air fryers, espresso makers, robotic vacuums, and smart kitchen essentials.",
        "image": "https://images.unsplash.com/photo-1570222094114-d054a817e56b?auto=format&fit=crop&w=800&q=80",
    },
    {
        "categoryName": "Cameras & Accessories",
        "description": "Mirrorless cameras, action cams, gimbals, and creator lenses.",
        "image": "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=800&q=80",
    },
]


SEED_PRODUCTS = [
    {
        "productName": "Sony WH-1000XM5 Wireless Noise Canceling Headphones",
        "description": "Industry-leading noise cancellation with dual processors, 30-hour battery life, and crystal-clear hands-free calling.",
        "brand": "Sony",
        "categoryName": "Headphones & Audio",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Sony+WH-1000XM5",
        "amazonPrice": 299.99,
        "flipkartPrice": 319.00,
        "price": 349.99,
        "discount": 12,
        "productImage": "https://images.unsplash.com/photo-1618366712010-f4ae9c647dcb?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Battery Life": "30 Hours",
            "Connectivity": "Bluetooth 5.2, 3.5mm",
            "Weight": "250 g",
            "Driver Size": "30 mm",
        },
        "stock": 42,
    },
    {
        "productName": "JBL Flip 6 Portable Waterproof Speaker",
        "description": "Bold JBL Original Pro Sound with two-way speaker system, IP67 waterproof and dustproof build.",
        "brand": "JBL",
        "categoryName": "Headphones & Audio",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=JBL+Flip+6",
        "amazonPrice": 115.00,
        "flipkartPrice": 109.95,
        "price": 129.95,
        "discount": 15,
        "productImage": "https://images.unsplash.com/photo-1608043152269-423dbba4e7e1?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Battery Life": "12 Hours",
            "Water Resistance": "IP67",
            "Bluetooth": "5.1",
            "Output Power": "30 W",
        },
        "stock": 65,
    },
    {
        "productName": "Samsung Galaxy S24 Ultra 5G (256GB)",
        "description": "6.8-inch QHD+ Dynamic AMOLED 2X display, 200MP pro-grade camera, titanium frame, and built-in S Pen.",
        "brand": "Samsung",
        "categoryName": "Smartphones",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Samsung+Galaxy+S24+Ultra",
        "amazonPrice": 1099.00,
        "flipkartPrice": 1129.00,
        "price": 1199.00,
        "discount": 8,
        "productImage": "https://images.unsplash.com/photo-1610945265064-0e34e5519bbf?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Display": "6.8-inch QHD+ AMOLED 120Hz",
            "Storage": "256 GB",
            "RAM": "12 GB",
            "Battery": "5000 mAh",
        },
        "stock": 25,
    },
    {
        "productName": "Google Pixel 9 Pro Smartphone",
        "description": "Triple rear camera system with Super Actua display and fast all-day adaptive battery.",
        "brand": "Google",
        "categoryName": "Smartphones",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=Google+Pixel+9+Pro",
        "amazonPrice": 929.00,
        "flipkartPrice": 899.00,
        "price": 999.00,
        "discount": 10,
        "productImage": "https://images.unsplash.com/photo-1598327105666-5b89351aff97?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Display": "6.3-inch LTPO OLED",
            "Storage": "128 GB",
            "RAM": "16 GB",
            "Battery": "4700 mAh",
        },
        "stock": 30,
    },
    {
        "productName": "Apple iPhone 15 (128GB, Black)",
        "description": "Dynamic Island, 48MP Main camera with 2x Telephoto, A16 Bionic chip, and USB-C connectivity.",
        "brand": "Apple",
        "categoryName": "Smartphones",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=Apple+iPhone+15+128GB",
        "amazonPrice": 749.00,
        "flipkartPrice": 699.00,
        "price": 799.00,
        "discount": 12,
        "productImage": "https://images.unsplash.com/photo-1695048133142-1a20484d2569?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Display": "6.1-inch Super Retina XDR",
            "Processor": "A16 Bionic",
            "Storage": "128 GB",
            "Connector": "USB-C",
        },
        "stock": 38,
    },
    {
        "productName": "Apple MacBook Air 13-inch M3",
        "description": "Supercharged by the M3 chip with Liquid Retina display, fanless silent design, and up to 18 hours battery life.",
        "brand": "Apple",
        "categoryName": "Laptops & Computing",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Apple+MacBook+Air+M3",
        "amazonPrice": 1039.00,
        "flipkartPrice": 1059.00,
        "price": 1099.00,
        "discount": 5,
        "productImage": "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Processor": "Apple M3 8-Core",
            "Memory": "16 GB Unified",
            "Storage": "256 GB SSD",
            "Weight": "1.24 kg",
        },
        "stock": 18,
    },
    {
        "productName": "Dell XPS 13 OLED Ultrabook",
        "description": "Precision CNC aluminum chassis with 3K OLED touch display, Intel Core Ultra processor, and ultra-thin bezels.",
        "brand": "Dell",
        "categoryName": "Laptops & Computing",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=Dell+XPS+13+OLED",
        "amazonPrice": 1149.00,
        "flipkartPrice": 1124.00,
        "price": 1249.00,
        "discount": 10,
        "productImage": "https://images.unsplash.com/photo-1593642632559-0c6d3fc62b89?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Processor": "Intel Core Ultra 7",
            "Memory": "16 GB LPDDR5x",
            "Storage": "512 GB NVMe SSD",
            "Display": "13.4-inch 3K OLED",
        },
        "stock": 14,
    },
    {
        "productName": "ASUS ROG Strix G16 Gaming Laptop",
        "description": "16-inch FHD+ 165Hz display with Intel Core i7 and RTX 4060 GPU engineered for high-FPS gaming.",
        "brand": "ASUS",
        "categoryName": "Laptops & Computing",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=ASUS+ROG+Strix+G16",
        "amazonPrice": 1349.00,
        "flipkartPrice": 1299.00,
        "price": 1449.00,
        "discount": 10,
        "productImage": "https://images.unsplash.com/photo-1603302576837-37561b2e2302?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "GPU": "NVIDIA RTX 4060 8GB",
            "Display": "16-inch 165Hz",
            "RAM": "16 GB DDR5",
            "Storage": "1 TB SSD",
        },
        "stock": 11,
    },
    {
        "productName": "Garmin Venu 3 GPS Smartwatch",
        "description": "Bright AMOLED touchscreen smartwatch with advanced sleep coaching, body battery energy monitoring, and 14-day battery.",
        "brand": "Garmin",
        "categoryName": "Wearables",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Garmin+Venu+3",
        "amazonPrice": 399.99,
        "flipkartPrice": 419.00,
        "price": 449.99,
        "discount": 11,
        "productImage": "https://images.unsplash.com/photo-1579586337278-3befd40fd17a?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Battery Life": "Up to 14 Days",
            "Water Rating": "5 ATM",
            "Display": "1.4-inch AMOLED",
            "GPS": "Multi-band GNSS",
        },
        "stock": 36,
    },
    {
        "productName": "boAt Airdopes 141 ANC TWS Earbuds",
        "description": "Active noise cancellation earbuds with 42 hours playback, BEAST low-latency mode, and ASAP fast charging.",
        "brand": "boAt",
        "categoryName": "Headphones & Audio",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=boAt+Airdopes+141+ANC",
        "amazonPrice": 29.99,
        "flipkartPrice": 24.99,
        "price": 39.99,
        "discount": 25,
        "productImage": "https://images.unsplash.com/photo-1590658268037-6bf12165a8df?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Playback": "42 Hours",
            "ANC": "Up to 32 dB",
            "Bluetooth": "5.3",
            "Water Resistance": "IPX5",
        },
        "stock": 120,
    },
    {
        "productName": "Amazon Echo Show 8 Smart Display",
        "description": "8-inch HD smart display with spatial audio, 13MP auto-framing camera, and built-in smart home hub.",
        "brand": "Amazon",
        "categoryName": "Smart Home",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Amazon+Echo+Show+8",
        "amazonPrice": 119.99,
        "flipkartPrice": 134.99,
        "price": 149.99,
        "discount": 20,
        "productImage": "https://images.unsplash.com/photo-1543512214-318c7553f230?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Screen": "8-inch HD Touch",
            "Audio": "Dual 2-inch Neodymium",
            "Connectivity": "Wi-Fi, Zigbee, Matter",
            "Camera": "13 MP Centered",
        },
        "stock": 50,
    },
    {
        "productName": "TP-Link Tapo C210 360 Smart Security Camera",
        "description": "2K QHD pan/tilt indoor Wi-Fi security camera with night vision, motion alerts, and two-way audio.",
        "brand": "TP-Link",
        "categoryName": "Smart Home",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=TP-Link+Tapo+C210",
        "amazonPrice": 34.99,
        "flipkartPrice": 37.99,
        "price": 44.99,
        "discount": 22,
        "productImage": "https://images.unsplash.com/photo-1557324232-b8917d3c3dcb?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Resolution": "2K 3MP QHD",
            "Rotation": "360 Horizontal",
            "Storage": "microSD up to 512GB",
            "Audio": "Two-Way Mic & Speaker",
        },
        "stock": 85,
    },
    {
        "productName": "Nike Air Zoom Pegasus 40 Running Shoes",
        "description": "Responsive React foam cushioning with dual Zoom Air units and breathable engineered mesh upper.",
        "brand": "Nike",
        "categoryName": "Fashion & Footwear",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=Nike+Air+Zoom+Pegasus+40",
        "amazonPrice": 118.00,
        "flipkartPrice": 108.00,
        "price": 135.00,
        "discount": 20,
        "productImage": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Midsole": "Nike React + Zoom Air",
            "Upper": "Breathable Mesh",
            "Outsole": "Waffle Rubber",
            "Category": "Road Running",
        },
        "stock": 44,
    },
    {
        "productName": "Puma Velocity Nitro 2 Sneakers",
        "description": "Nitrogen-infused NITRO foam for lightweight cushioning and PUMAGRIP all-surface rubber traction.",
        "brand": "Puma",
        "categoryName": "Fashion & Footwear",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Puma+Velocity+Nitro+2",
        "amazonPrice": 94.00,
        "flipkartPrice": 99.00,
        "price": 119.00,
        "discount": 21,
        "productImage": "https://images.unsplash.com/photo-1608231387042-66d1773070a5?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Cushioning": "NITRO Foam",
            "Grip": "PUMAGRIP Rubber",
            "Drop": "8 mm",
            "Weight": "255 g",
        },
        "stock": 52,
    },
    {
        "productName": "Philips HD9252 Digital Air Fryer (4.1L)",
        "description": "Rapid Air technology fries, bakes, grills, and roasts with up to 90% less fat and digital presets.",
        "brand": "Philips",
        "categoryName": "Home & Kitchen Appliances",
        "platform": "Amazon",
        "sourceUrl": "https://www.amazon.in/s?k=Philips+HD9252+Air+Fryer",
        "amazonPrice": 109.00,
        "flipkartPrice": 114.00,
        "price": 139.00,
        "discount": 21,
        "productImage": "https://images.unsplash.com/photo-1585515320310-259814833e62?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Capacity": "4.1 Liters",
            "Power": "1400 W",
            "Controls": "Digital Touchscreen",
            "Presets": "7 Cooking Modes",
        },
        "stock": 31,
    },
    {
        "productName": "Sony Alpha ZV-E10 Mirrorless Vlog Camera",
        "description": "24.2MP APS-C sensor interchangeable-lens vlog camera with fast Hybrid AF and vari-angle LCD.",
        "brand": "Sony",
        "categoryName": "Cameras & Accessories",
        "platform": "Flipkart",
        "sourceUrl": "https://www.flipkart.com/search?q=Sony+Alpha+ZV-E10",
        "amazonPrice": 699.00,
        "flipkartPrice": 669.00,
        "price": 749.00,
        "discount": 11,
        "productImage": "https://images.unsplash.com/photo-1516035069371-29a1b244cc32?auto=format&fit=crop&w=800&q=80",
        "specifications": {
            "Sensor": "24.2 MP APS-C Exmor CMOS",
            "Video": "4K UHD 30fps",
            "Mount": "Sony E-Mount",
            "Microphone": "3-Capsule Directional",
        },
        "stock": 16,
    },
]


def seed_database():
    """Connect to MongoDB, ensure indexes, and insert/update Amazon & Flipkart sample records."""
    ok, msg = init_db()
    if not ok:
        print(f"[ERROR] {msg}")
        sys.exit(1)
    print(f"[OK] {msg}")

    # 1. Seed Users (Admin + Demo Customer)
    admin = UserModel.find_by_email("admin@smartshop.ai")
    if not admin:
        admin = UserModel.create(
            {
                "firstName": "System",
                "lastName": "Admin",
                "email": "admin@smartshop.ai",
                "phone": "9876543210",
            },
            password_hash=generate_password_hash("Admin@123"),
            role="admin",
            status="active",
        )
        print("[SEED] Created admin user: admin@smartshop.ai / Admin@123")

    customer = UserModel.find_by_email("customer@smartshop.ai")
    if not customer:
        customer = UserModel.create(
            {
                "firstName": "Aarav",
                "lastName": "Sharma",
                "email": "customer@smartshop.ai",
                "phone": "9123456789",
            },
            password_hash=generate_password_hash("Customer@123"),
            role="customer",
            status="active",
        )
        print("[SEED] Created customer user: customer@smartshop.ai / Customer@123")

    # 2. Seed Categories
    category_map = {}
    for cat_data in SEED_CATEGORIES:
        existing = CategoryModel.find_by_name(cat_data["categoryName"])
        if not existing:
            existing = CategoryModel.create(cat_data)
            print(f"[SEED] Created category: {existing['categoryName']}")
        category_map[existing["categoryName"]] = existing["_id"]

    # 3. Seed Preferences for Demo Customer
    UserPreferencesModel.upsert_for_user(
        customer["_id"],
        {
            "preferredCategories": [
                category_map["Headphones & Audio"],
                category_map["Laptops & Computing"],
                category_map["Smartphones"],
            ],
            "preferredBrands": ["Sony", "Apple", "Dell", "Nike"],
            "minimumPrice": 20,
            "maximumPrice": 1400,
            "preferredRating": 4.0,
        },
    )

    # 4. Seed or update Products (ensure platform, amazonPrice, flipkartPrice, sourceUrl are populated)
    existing_products = ProductModel.find_all(limit=200)["items"]
    existing_names = {p["productName"]: p for p in existing_products}
    seeded_products = []

    for prod in SEED_PRODUCTS:
        if prod["productName"] in existing_names:
            existing = existing_names[prod["productName"]]
            updated = ProductModel.update_by_id(
                existing["_id"],
                {
                    "platform": prod["platform"],
                    "sourceUrl": prod["sourceUrl"],
                    "amazonPrice": prod["amazonPrice"],
                    "flipkartPrice": prod["flipkartPrice"],
                },
            )
            seeded_products.append(updated or existing)
            continue
        payload = {**prod, "categoryId": category_map[prod["categoryName"]]}
        payload.pop("categoryName", None)
        created = ProductModel.create(payload)
        seeded_products.append(created)
        print(f"[SEED] Created {prod['platform']} product: {created['productName']}")

    # 5. Seed initial customer reviews with real SVM & VADER analysis for products that have 0 reviews
    from services.review_service import ReviewService  # noqa: E402

    sample_review_by_name = {
        "Sony WH-1000XM5 Wireless Noise Canceling Headphones": (
            "Outstanding noise cancellation and super comfortable for long flights!",
            5,
        ),
        "JBL Flip 6 Portable Waterproof Speaker": (
            "Great punchy bass for its size and battery lasts all weekend.",
            5,
        ),
        "Samsung Galaxy S24 Ultra 5G (256GB)": (
            "Incredible 200MP camera zoom and bright AMOLED display, though a bit heavy.",
            4,
        ),
        "Apple iPhone 15 (128GB, Black)": (
            "Smooth performance, crisp 48MP photos, and convenient USB-C charging!",
            5,
        ),
        "Apple MacBook Air 13-inch M3": (
            "Fast, completely silent, and battery easily gets me through two workdays.",
            5,
        ),
        "ASUS ROG Strix G16 Gaming Laptop": (
            "Runs modern games smoothly at high FPS; fans are audible under heavy load.",
            4,
        ),
        "boAt Airdopes 141 ANC TWS Earbuds": (
            "Great budget earbuds with solid battery backup and quick charging.",
            4,
        ),
        "Amazon Echo Show 8 Smart Display": (
            "Decent display for kitchen timers, but microphone sensitivity could be better.",
            3,
        ),
        "Nike Air Zoom Pegasus 40 Running Shoes": (
            "Very comfortable cushioning for daily 5K runs and breathable fit.",
            5,
        ),
        "Philips HD9252 Digital Air Fryer (4.1L)": (
            "Cooks evenly with minimal oil and cleans up quickly after dinner.",
            5,
        ),
        "Sony Alpha ZV-E10 Mirrorless Vlog Camera": (
            "Sharp 4K video and fast autofocus, awesome upgrade for YouTube content.",
            5,
        ),
    }

    for prod in seeded_products:
        if int(prod.get("totalReviews", 0) or 0) == 0 and prod["productName"] in sample_review_by_name:
            text, rating = sample_review_by_name[prod["productName"]]
            analysis = ReviewService._run_sentiment_analysis(text)
            ReviewModel.create(customer["_id"], prod["_id"], text, rating, analysis=analysis)
            stats = ReviewModel.compute_product_stats(prod["_id"])
            ProductModel.update_sentiment_and_rating_stats(prod["_id"], stats)
            UserActivityModel.log_activity(customer["_id"], prod["_id"], "review")

    print(f"[DONE] MongoDB seed completed: {len(category_map)} categories, {len(seeded_products)} products.")


if __name__ == "__main__":
    seed_database()
