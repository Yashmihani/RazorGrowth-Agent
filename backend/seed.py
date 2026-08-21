"""
seed.py — Populate the products table with 25 skincare items.

Idempotent: skips seeding if products already exist.
Run:  python seed.py
"""

from database import Base, SessionLocal, engine
from models import Product


PRODUCTS = [
    # ── Cleansers ──────────────────────────────────────────────────────────
    {
        "name": "Gentle Foaming Cleanser",
        "brand": "ClearSkin",
        "category": "cleanser",
        "skin_type": "all",
        "concern": "daily cleansing",
        "price": 34900,          # ₹349
        "stock": 100,
        "description": "A pH-balanced foaming cleanser suitable for all skin types. Removes impurities without stripping moisture.",
    },
    {
        "name": "Salicylic Acid Face Wash",
        "brand": "AcneClear",
        "category": "cleanser",
        "skin_type": "oily",
        "concern": "acne",
        "price": 44900,          # ₹449
        "stock": 80,
        "description": "2% salicylic acid gel cleanser that unclogs pores and reduces breakouts.",
    },
    {
        "name": "Cream Cleanser Hydra-Melt",
        "brand": "DewDrop",
        "category": "cleanser",
        "skin_type": "dry",
        "concern": "hydration",
        "price": 52900,          # ₹529
        "stock": 60,
        "description": "Rich cream cleanser with ceramides and hyaluronic acid for dry, dehydrated skin.",
    },
    {
        "name": "Micellar Cleansing Water",
        "brand": "PureSoft",
        "category": "cleanser",
        "skin_type": "sensitive",
        "concern": "gentle cleansing",
        "price": 29900,          # ₹299
        "stock": 120,
        "description": "No-rinse micellar water with chamomile extract. Removes makeup without irritation.",
    },
    {
        "name": "Oil Control Clay Wash",
        "brand": "AcneClear",
        "category": "cleanser",
        "skin_type": "oily",
        "concern": "oil control",
        "price": 39900,          # ₹399
        "stock": 70,
        "description": "Kaolin clay face wash that absorbs excess sebum and tightens pores.",
    },

    # ── Moisturizers ───────────────────────────────────────────────────────
    {
        "name": "Oil-Free Gel Moisturizer",
        "brand": "AcneClear",
        "category": "moisturizer",
        "skin_type": "oily",
        "concern": "hydration",
        "price": 59900,          # ₹599
        "stock": 90,
        "description": "Lightweight gel moisturizer with niacinamide. Hydrates without clogging pores.",
    },
    {
        "name": "Intense Repair Night Cream",
        "brand": "DewDrop",
        "category": "moisturizer",
        "skin_type": "dry",
        "concern": "hydration",
        "price": 89900,          # ₹899
        "stock": 45,
        "description": "Rich night cream with shea butter and squalane for overnight skin repair.",
    },
    {
        "name": "Barrier Repair Moisturizer",
        "brand": "PureSoft",
        "category": "moisturizer",
        "skin_type": "sensitive",
        "concern": "barrier repair",
        "price": 74900,          # ₹749
        "stock": 55,
        "description": "Ceramide-rich moisturizer that strengthens the skin barrier and reduces redness.",
    },
    {
        "name": "Daily Balance Lotion SPF 15",
        "brand": "ClearSkin",
        "category": "moisturizer",
        "skin_type": "combination",
        "concern": "daily care",
        "price": 49900,          # ₹499
        "stock": 110,
        "description": "Balanced moisturizer with SPF 15 for combination skin. Light yet effective.",
    },
    {
        "name": "Aloe Vera Soothing Gel",
        "brand": "PureSoft",
        "category": "moisturizer",
        "skin_type": "all",
        "concern": "soothing",
        "price": 24900,          # ₹249
        "stock": 150,
        "description": "97% pure aloe vera gel that soothes irritation, sunburn, and post-procedure skin.",
    },

    # ── Serums ─────────────────────────────────────────────────────────────
    {
        "name": "Vitamin C Brightening Serum",
        "brand": "GlowLab",
        "category": "serum",
        "skin_type": "all",
        "concern": "pigmentation",
        "price": 129900,         # ₹1299
        "stock": 40,
        "description": "20% L-ascorbic acid serum with ferulic acid. Fades dark spots and boosts radiance.",
    },
    {
        "name": "Hyaluronic Acid Hydra Serum",
        "brand": "DewDrop",
        "category": "serum",
        "skin_type": "all",
        "concern": "hydration",
        "price": 79900,          # ₹799
        "stock": 65,
        "description": "Multi-weight hyaluronic acid serum for deep and surface-level hydration.",
    },
    {
        "name": "Retinol 0.5% Night Serum",
        "brand": "GlowLab",
        "category": "serum",
        "skin_type": "combination",
        "concern": "aging",
        "price": 149900,         # ₹1499
        "stock": 30,
        "description": "Encapsulated retinol serum for fine lines and uneven texture. Use at night only.",
    },
    {
        "name": "Niacinamide 10% Pore Minimizer",
        "brand": "AcneClear",
        "category": "serum",
        "skin_type": "oily",
        "concern": "acne",
        "price": 64900,          # ₹649
        "stock": 75,
        "description": "High-strength niacinamide serum that controls oil, minimizes pores, and calms acne.",
    },
    {
        "name": "Alpha Arbutin Dark Spot Corrector",
        "brand": "GlowLab",
        "category": "serum",
        "skin_type": "all",
        "concern": "pigmentation",
        "price": 84900,          # ₹849
        "stock": 50,
        "description": "2% alpha arbutin serum that visibly reduces hyperpigmentation and acne marks.",
    },

    # ── Sunscreens ─────────────────────────────────────────────────────────
    {
        "name": "Ultra-Light SPF 50 Gel",
        "brand": "SunShield",
        "category": "sunscreen",
        "skin_type": "oily",
        "concern": "sun protection",
        "price": 54900,          # ₹549
        "stock": 85,
        "description": "Gel-based SPF 50 PA++++ sunscreen. No white cast, no greasiness.",
    },
    {
        "name": "Mineral Sunscreen SPF 40",
        "brand": "PureSoft",
        "category": "sunscreen",
        "skin_type": "sensitive",
        "concern": "sun protection",
        "price": 69900,          # ₹699
        "stock": 60,
        "description": "100% mineral (zinc oxide) sunscreen for sensitive and acne-prone skin.",
    },
    {
        "name": "Tinted Moisturizing Sunscreen SPF 30",
        "brand": "GlowLab",
        "category": "sunscreen",
        "skin_type": "all",
        "concern": "sun protection",
        "price": 79900,          # ₹799
        "stock": 50,
        "description": "Tinted sunscreen with a dewy finish. Evens skin tone while protecting from UV.",
    },

    # ── Toners ─────────────────────────────────────────────────────────────
    {
        "name": "Glycolic Acid Exfoliating Toner",
        "brand": "GlowLab",
        "category": "toner",
        "skin_type": "combination",
        "concern": "exfoliation",
        "price": 59900,          # ₹599
        "stock": 70,
        "description": "7% glycolic acid toner for gentle daily exfoliation. Improves texture and glow.",
    },
    {
        "name": "Rose Water Hydrating Mist",
        "brand": "PureSoft",
        "category": "toner",
        "skin_type": "all",
        "concern": "hydration",
        "price": 19900,          # ₹199
        "stock": 200,
        "description": "Pure rose water face mist. Refreshes and sets makeup throughout the day.",
    },
    {
        "name": "BHA Pore-Refining Toner",
        "brand": "AcneClear",
        "category": "toner",
        "skin_type": "oily",
        "concern": "acne",
        "price": 49900,          # ₹499
        "stock": 80,
        "description": "2% BHA (salicylic acid) toner that keeps pores clear and prevents breakouts.",
    },

    # ── Masks ──────────────────────────────────────────────────────────────
    {
        "name": "Charcoal Detox Face Mask",
        "brand": "AcneClear",
        "category": "mask",
        "skin_type": "oily",
        "concern": "deep cleansing",
        "price": 44900,          # ₹449
        "stock": 55,
        "description": "Activated charcoal clay mask. Draws out impurities and excess oil in 10 minutes.",
    },
    {
        "name": "Hydrating Sheet Mask — Ceramide",
        "brand": "DewDrop",
        "category": "mask",
        "skin_type": "dry",
        "concern": "hydration",
        "price": 14900,          # ₹149
        "stock": 300,
        "description": "Single-use sheet mask soaked in ceramide essence for instant hydration boost.",
    },
    {
        "name": "Brightening Turmeric Face Pack",
        "brand": "GlowLab",
        "category": "mask",
        "skin_type": "all",
        "concern": "pigmentation",
        "price": 34900,          # ₹349
        "stock": 90,
        "description": "Traditional turmeric + vitamin C face pack for brighter, even-toned skin.",
    },
    {
        "name": "Overnight Sleeping Mask",
        "brand": "DewDrop",
        "category": "mask",
        "skin_type": "all",
        "concern": "hydration",
        "price": 69900,          # ₹699
        "stock": 40,
        "description": "Leave-on sleeping mask with probiotics and peptides. Wake up with plump skin.",
    },
]


def seed():
    """Insert seed products if the table is empty."""
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        existing = db.query(Product).count()
        if existing > 0:
            print(f"[SKIP] Skipping seed -- {existing} products already exist.")
            return

        for item in PRODUCTS:
            db.add(Product(**item))
        db.commit()
        print(f"[OK] Seeded {len(PRODUCTS)} products into the database.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
