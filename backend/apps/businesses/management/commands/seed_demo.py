"""
Демо данни за презентация: потребител, пекарна и 90 дни история.

    python manage.py seed_demo                     # парола от DEMO_PASSWORD или случайна
    python manage.py seed_demo --password '...'    # своя парола
    python manage.py seed_demo --reset             # изтрива демо бизнеса и го създава наново

Данните са детерминирани (фиксиран seed) и разказват историята от описанието
на проекта: поръчките са почти същите, но разходите за съставки растат през
последния месец; един продукт се продава под себестойността; в отзивите
качеството се хвали, а доставката се критикува.
"""
import os
import random
import secrets
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.businesses.models import Business, BusinessCategory, BusinessMembership, Currency, MembershipRole
from apps.expenses.models import Expense, ExpenseCategory
from apps.products.models import Product
from apps.reviews.models import Review
from apps.sales.models import Sale, compute_total

DEMO_EMAIL = "demo@example.com"
DEMO_BUSINESS = "Пекарна „Слънце“ (демо)"
DAYS = 90
SEED = 20260301

# име, категория, цена, себестойност, средно бройки на ден
PRODUCTS = [
    ("Бял хляб", "Хляб", "1.80", "0.70", 30),
    ("Пълнозърнест хляб", "Хляб", "2.60", "1.10", 14),
    ("Кроасан с масло", "Закуски", "1.90", "0.85", 22),
    ("Баница със сирене", "Закуски", "2.40", "1.05", 18),
    ("Шоколадови бисквити", "Сладкиши", "4.50", "1.60", 8),
    # Продава се под себестойността — сигнал за ценовия асистент и препоръките.
    ("Торта „Гараш“", "Торти", "18.00", "21.50", 1),
]

REVIEWS = [
    (5, "Бисквитките са невероятни, а кроасаните са най-добрите в квартала."),
    (4, "Много вкусен хляб, но доставката закъсня с час."),
    (2, "Поръчах торта за рожден ден — пристигна с два часа закъснение."),
    (5, "Винаги пресни закуски и любезен персонал."),
    (3, "Качеството е добро, но доставката е твърде бавна."),
    (5, "Баницата е като домашна. Препоръчвам!"),
    (2, "Чаках доставката почти два часа, хлябът беше изстинал."),
    (4, "Хубав асортимент, бих искал повече пълнозърнести продукти."),
    (5, "Тортата „Гараш“ е страхотна, но е скъпа за размера си."),
    (3, "Вкусно, но опашката сутрин е дълга."),
    (4, "Бисквитките са отлични, доставката можеше да е по-бърза."),
    (5, "Най-добрата пекарна в района, идвам всеки ден."),
]


class Command(BaseCommand):
    help = "Създава демо потребител и пекарна с продукти, продажби, разходи и отзиви за 90 дни."

    def add_arguments(self, parser):
        parser.add_argument("--email", default=DEMO_EMAIL, help=f"Имейл на демо потребителя (по подразбиране {DEMO_EMAIL}).")
        parser.add_argument("--password", help="Парола на демо потребителя (иначе DEMO_PASSWORD или случайна).")
        parser.add_argument("--reset", action="store_true", help="Изтрива демо бизнеса и го създава наново.")

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        email = options["email"]
        password = options["password"] or os.environ.get("DEMO_PASSWORD")
        generated = not password
        if generated:
            password = secrets.token_urlsafe(12)

        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            user = User.objects.create_user(email=email, password=password, first_name="Демо", last_name="Потребител")
        else:
            user.set_password(password)
            user.save(update_fields=["password"])

        existing = Business.objects.filter(name=DEMO_BUSINESS, memberships__user=user)
        if existing.exists():
            if not options["reset"]:
                self.stdout.write(self.style.WARNING("Демо бизнесът вече съществува. Използвайте --reset, за да го създадете наново."))
                self._report(email, password, generated)
                return
            existing.delete()

        business = Business.objects.create(
            name=DEMO_BUSINESS,
            category=BusinessCategory.BAKERY,
            description="Квартална пекарна с хляб, закуски, сладкиши и торти по поръчка. Доставка до адрес.",
            city="София",
            country="BG",
            currency=Currency.EUR,
        )
        BusinessMembership.objects.create(user=user, business=business, role=MembershipRole.OWNER)

        rng = random.Random(SEED)
        today = timezone.localdate()
        start = today - timedelta(days=DAYS)
        tz = timezone.get_current_timezone()

        products = [
            Product.objects.create(
                business=business,
                name=name,
                category=category,
                selling_price=Decimal(price),
                unit_cost=Decimal(cost),
            )
            for name, category, price, cost, _ in PRODUCTS
        ]

        sales = []
        for offset in range(DAYS):
            day = start + timedelta(days=offset)
            weekend = day.weekday() >= 5
            for product, (_, _, _, _, per_day) in zip(products, PRODUCTS):
                base = per_day * (1.25 if weekend else 1.0)
                left = max(0, round(rng.gauss(base, base * 0.2)))
                # Дневното количество се разделя на отделни покупки по 1–4 броя.
                while left > 0:
                    quantity = Decimal(min(left, rng.randint(1, 4)))
                    left -= int(quantity)
                    sold_at = datetime.combine(day, time(rng.randint(7, 18), rng.randint(0, 59)), tzinfo=tz)
                    sales.append(Sale(
                        business=business,
                        product=product,
                        quantity=quantity,
                        unit_price=product.selling_price,
                        total_amount=compute_total(quantity, product.selling_price),
                        sold_at=sold_at,
                    ))
        # bulk_create не вика save(), затова total_amount е попълнен по-горе.
        Sale.objects.bulk_create(sales)

        expenses = []
        month_starts = sorted({(start + timedelta(days=d)).replace(day=1) for d in range(DAYS)})
        for month_start in month_starts:
            expense_date = max(month_start, start)
            expenses += [
                Expense(business=business, category=ExpenseCategory.RENT, amount=Decimal("900.00"),
                        expense_date=expense_date, description="Наем на обекта"),
                Expense(business=business, category=ExpenseCategory.SALARIES, amount=Decimal("2600.00"),
                        expense_date=expense_date, description="Заплати"),
                Expense(business=business, category=ExpenseCategory.UTILITIES, amount=Decimal("310.00"),
                        expense_date=expense_date, description="Ток, вода, газ"),
            ]
        last_month = today - timedelta(days=30)
        for offset in range(0, DAYS, 7):
            day = start + timedelta(days=offset)
            # През последния месец съставките поскъпват с ~15 %.
            amount = Decimal("620.00") * (Decimal("1.15") if day >= last_month else Decimal("1"))
            expenses.append(Expense(business=business, category=ExpenseCategory.INGREDIENTS,
                                    amount=amount.quantize(Decimal("0.01")), expense_date=day,
                                    description="Брашно, масло, яйца"))
            expenses.append(Expense(business=business, category=ExpenseCategory.DELIVERY,
                                    amount=Decimal("85.00"), expense_date=day, description="Куриерска фирма"))
        expenses.append(Expense(business=business, category=ExpenseCategory.MARKETING, amount=Decimal("150.00"),
                                expense_date=start + timedelta(days=40), description="Реклама във Facebook"))
        Expense.objects.bulk_create(expenses)

        reviews = [
            Review(business=business, rating=rating, review_text=text,
                   review_date=start + timedelta(days=int((index + 1) * DAYS / (len(REVIEWS) + 1))))
            for index, (rating, text) in enumerate(REVIEWS)
        ]
        Review.objects.bulk_create(reviews)

        self.stdout.write(self.style.SUCCESS(
            f"Създаден е „{business.name}“ (id={business.pk}): {len(products)} продукта, "
            f"{len(sales)} продажби, {len(expenses)} разхода, {len(reviews)} отзива "
            f"за периода {start:%d.%m.%Y} – {today - timedelta(days=1):%d.%m.%Y}."
        ))
        self._report(email, password, generated)

    def _report(self, email, password, generated):
        self.stdout.write(f"Вход: {email}")
        if generated:
            # Случайната парола се показва само веднъж — само за локалната демонстрация.
            self.stdout.write(f"Парола (генерирана): {password}")
        else:
            self.stdout.write("Парола: зададената с --password или DEMO_PASSWORD.")
