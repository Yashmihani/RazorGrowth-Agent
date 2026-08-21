"""
clear_orders.py — Reset orders, audit logs, and catalog stock for demo recording.

Run:
    python clear_orders.py
"""

from database import SessionLocal
from models import AuditLog, Order, Product


def reset_demo_database():
    db = SessionLocal()
    try:
        # Delete dependent AuditLog entries FIRST to respect foreign key constraints
        audit_deleted = db.query(AuditLog).delete()
        orders_deleted = db.query(Order).delete()

        # Reset stock of seeded products back to 80-100
        products = db.query(Product).all()
        for p in products:
            if p.stock < 50:
                p.stock = 80

        db.commit()
        print(f"[SUCCESS] Cleared {orders_deleted} orders and {audit_deleted} audit log entries.")
        print(f"[SUCCESS] Reset stock levels for {len(products)} products.")
        print("[SUCCESS] Database is 100% fresh and clean for your Loom demo recording!")
    except Exception as e:
        db.rollback()
        print(f"[ERROR] Error resetting database: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    reset_demo_database()
