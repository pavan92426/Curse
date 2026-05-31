"""Seed default categories and sample data for first-run experience."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.expense import Expense
from app.repositories.category_repository import CategoryRepository


DEFAULT_CATEGORIES = [
    ("Groceries", "🛒", "#22c55e"),
    ("Dining", "🍽️", "#f59e0b"),
    ("Transport", "🚗", "#3b82f6"),
    ("Utilities", "💡", "#8b5cf6"),
    ("Entertainment", "🎬", "#ec4899"),
    ("Health", "💊", "#ef4444"),
    ("Shopping", "🛍️", "#14b8a6"),
    ("Subscriptions", "📱", "#6366f1"),
]


class SeedService:
    def __init__(self, db: Session):
        self.db = db
        self.categories = CategoryRepository(db)

    def seed_categories(self) -> int:
        count = 0
        for name, icon, color in DEFAULT_CATEGORIES:
            if not self.categories.get_by_name(name):
                self.categories.get_or_create(name, icon=icon, color=color)
                count += 1
        self.db.commit()
        return count

    def seed_demo_expenses(self) -> int:
        if self.db.scalar(select(Expense.id).limit(1)):
            return 0

        from app.repositories.item_repository import ItemRepository

        items = ItemRepository(self.db)
        today = date.today()
        samples = [
            ("Groceries", "Organic Milk", Decimal("5.49"), 2),
            ("Groceries", "Chicken Breast", Decimal("12.99"), 5),
            ("Dining", "Coffee", Decimal("4.75"), 7),
            ("Transport", "Gas", Decimal("45.00"), 3),
            ("Shopping", "USB-C Cable", Decimal("14.99"), 10),
            ("Subscriptions", "Streaming", Decimal("15.99"), 1),
            ("Health", "Vitamins", Decimal("22.50"), 14),
            ("Entertainment", "Movie Tickets", Decimal("28.00"), 4),
        ]
        for cat_name, item_name, amount, days_ago in samples:
            cat = self.categories.get_or_create(cat_name)
            item = items.get_or_create(item_name, category_id=cat.id)
            self.db.add(
                Expense(
                    amount=amount,
                    spent_on=today - timedelta(days=days_ago),
                    category_id=cat.id,
                    item_id=item.id,
                    merchant="Demo Store",
                    quantity=Decimal("1"),
                    source="manual",
                )
            )
        self.db.commit()
        return len(samples)
