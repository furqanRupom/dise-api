"""
Seed database with realistic development data.

Run:
    python scripts/seed_data.py

Make sure migrations have already been applied:
    alembic upgrade head
"""

import random
import sys
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from faker import Faker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


from app.db.database import SessionLocal
from app.models.audit_logs import AuditLog
from app.models.booking import Booking, BookingStatusHistory
from app.models.condition_reports import (
    ConditionReport,
    ConditionReportImage,
)
from app.models.coupons import Coupon, CouponUsage
from app.models.enums import (
    BookingStatus,
    DiscountType,
    FuelType,
    LicenseStatus,
    NotificationChannel,
    NotificationStatus,
    PaymentStatus,
    PaymentType,
    ReportType,
    TransmissionType,
    UserRole,
    VehicleStatus,
)
from app.models.location import Location
from app.models.maintenance import MaintenanceBlock
from app.models.notifications import Notification
from app.models.payments import Payment, ProcessedWebhookEvent
from app.models.refund_policy import RefundPolicyTier
from app.models.reviews import Review
from app.models.user import User
from app.models.vehicle import Vehicle, VehicleCategory, VehicleImage

fake = Faker()
Faker.seed(42)
random.seed(42)

SEED_PASSWORD = "Password123!"


try:
    from app.core.security import hash_password
except ImportError:
    from passlib.context import CryptContext

    pwd_context = CryptContext(
        schemes=["bcrypt"],
        deprecated="auto",
    )

    def hash_password(password: str) -> str:
        return pwd_context.hash(password)


def money(value: int | float | str | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


def coordinate(value: int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.000001"))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def at_utc(day: date, hour: int = 10, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour=hour, minute=minute), tzinfo=timezone.utc)


def seed_users(session) -> dict[str, list[User]]:
    users: dict[str, list[User]] = {
        "admin": [],
        "support": [],
        "fleet_staff": [],
        "customer": [],
    }

    fixed_users = [
        (
            "Admin User",
            "admin@example.com",
            UserRole.admin,
        ),
        (
            "Support Agent",
            "support@example.com",
            UserRole.support,
        ),
        (
            "Fleet Manager",
            "fleet@example.com",
            UserRole.fleet_staff,
        ),
    ]

    password_hash = hash_password(SEED_PASSWORD)

    for name, email, role in fixed_users:
        user_id = uuid.uuid4()
        user = User(
            id=user_id,
            name=name,
            email=email,
            password=password_hash,
            avatar_url=f"https://picsum.photos/seed/{user_id}/200/200",
            role=role,
            date_of_birth=fake.date_of_birth(
                minimum_age=25,
                maximum_age=55,
            ),
            is_active=True,
            is_verified=True,
            license_status=LicenseStatus.approved,
        )

        session.add(user)
        users[role.value].append(user)

    for index in range(15):
        license_status = random.choice(
            [
                LicenseStatus.approved,
                LicenseStatus.approved,
                LicenseStatus.pending,
                LicenseStatus.rejected,
                LicenseStatus.unsubmitted,
            ]
        )
        is_verified = random.choice([True, True, True, False])
        user_id = uuid.uuid4()
        has_license_submission = license_status != LicenseStatus.unsubmitted

        user = User(
            id=user_id,
            name=fake.name(),
            email=f"customer{index + 1}@example.com",
            password=password_hash,
            avatar_url=(
                f"https://picsum.photos/seed/{user_id}/200/200"
                if index % 2 == 0
                else None
            ),
            role=UserRole.customer,
            date_of_birth=fake.date_of_birth(
                minimum_age=20,
                maximum_age=65,
            ),
            is_active=True,
            is_verified=is_verified,
            license_number=(
                fake.bothify("DL########") if has_license_submission else None
            ),
            license_document_url=(
                f"https://picsum.photos/seed/dl-{user_id}/800/500"
                if has_license_submission
                else None
            ),
            license_status=license_status,
            stripe_customer_id=(
                f"cus_seed_{user_id.hex[:14]}" if is_verified else None
            ),
        )

        session.add(user)
        users["customer"].append(user)

    session.flush()

    return users


def seed_locations(session) -> list[Location]:
    locations = []

    cities = {
        "Dhaka": (23.8103, 90.4125),
        "Chittagong": (22.3569, 91.7832),
        "Sylhet": (24.8949, 91.8687),
        "Khulna": (22.8456, 89.5403),
        "Rajshahi": (24.3745, 88.6042),
    }

    for city, (latitude, longitude) in cities.items():
        location = Location(
            id=uuid.uuid4(),
            name=f"{city} Downtown Branch",
            city=city,
            address=f"{fake.street_address()}, {city}, Bangladesh",
            latitude=coordinate(latitude),
            longitude=coordinate(longitude),
            is_active=True,
        )

        session.add(location)
        locations.append(location)

    session.flush()

    return locations


def seed_categories(session) -> list[VehicleCategory]:
    categories = [
        VehicleCategory(
            id=uuid.uuid4(),
            name="Economy",
            description="Affordable compact cars for city travel.",
            is_active=True,
        ),
        VehicleCategory(
            id=uuid.uuid4(),
            name="Sedan",
            description="Comfortable cars for business and family trips.",
            is_active=True,
        ),
        VehicleCategory(
            id=uuid.uuid4(),
            name="SUV",
            description="Spacious vehicles for longer trips.",
            is_active=True,
        ),
        VehicleCategory(
            id=uuid.uuid4(),
            name="Luxury",
            description="Premium vehicles for a comfortable experience.",
            is_active=True,
        ),
        VehicleCategory(
            id=uuid.uuid4(),
            name="Van / Minivan",
            description="Large vehicles suitable for groups and families.",
            is_active=True,
        ),
        VehicleCategory(
            id=uuid.uuid4(),
            name="Pickup Truck",
            description="Utility vehicles for cargo and heavy loads.",
            is_active=True,
        ),
    ]

    session.add_all(categories)
    session.flush()

    return categories


def seed_vehicles(
    session,
    categories: list[VehicleCategory],
    locations: list[Location],
) -> list[Vehicle]:
    vehicles = []

    car_models = [
        ("Toyota", "Corolla"),
        ("Toyota", "Premio"),
        ("Toyota", "RAV4"),
        ("Honda", "Civic"),
        ("Honda", "CR-V"),
        ("Nissan", "Sunny"),
        ("Nissan", "X-Trail"),
        ("Hyundai", "Elantra"),
        ("Hyundai", "Tucson"),
        ("Mitsubishi", "Pajero"),
        ("BMW", "5 Series"),
        ("Mercedes-Benz", "E-Class"),
        ("Suzuki", "Alto"),
        ("Suzuki", "Ertiga"),
    ]

    daily_rates = [
        1500,
        1800,
        2000,
        2500,
        3000,
        3500,
        5000,
        7000,
        9000,
    ]

    for index in range(20):
        make, model = random.choice(car_models)
        # Keep the last vehicle retired (no future/active bookings will be assigned to it).
        status = (
            VehicleStatus.retired if index == 19 else VehicleStatus.available
        )

        vehicle = Vehicle(
            id=uuid.uuid4(),
            category_id=random.choice(categories).id,
            location_id=random.choice(locations).id,
            make=make,
            model=model,
            year=random.randint(2017, 2025),
            license_plate=fake.unique.bothify("DHA-####"),
            transmission=random.choice(list(TransmissionType)),
            fuel_type=random.choice(list(FuelType)),
            seats=random.choice([4, 5, 5, 5, 7]),
            daily_rate=money(random.choice(daily_rates)),
            currency="BDT",
            deposit_amount=money(
                random.choice(
                    [
                        5000,
                        10000,
                        15000,
                        20000,
                    ]
                )
            ),
            requires_approval=random.choice(
                [
                    False,
                    False,
                    False,
                    True,
                ]
            ),
            status=status,
            odometer_km=random.randint(
                1000,
                80000,
            ),
        )

        session.add(vehicle)
        vehicles.append(vehicle)

    session.flush()

    for vehicle in vehicles:
        for sort_order in range(2):
            image = VehicleImage(
                id=uuid.uuid4(),
                vehicle_id=vehicle.id,
                image_url=(
                    f"https://picsum.photos/seed/{vehicle.id}-{sort_order}/800/600"
                ),
                sort_order=sort_order,
            )

            session.add(image)

    session.flush()

    return vehicles


def seed_refund_policy_tiers(session) -> list[RefundPolicyTier]:
    tiers = [
        RefundPolicyTier(
            id=uuid.uuid4(),
            hours_before_pickup=72,
            refund_percentage=money("100"),
            is_active=True,
        ),
        RefundPolicyTier(
            id=uuid.uuid4(),
            hours_before_pickup=24,
            refund_percentage=money("50"),
            is_active=True,
        ),
        RefundPolicyTier(
            id=uuid.uuid4(),
            hours_before_pickup=0,
            refund_percentage=money("0"),
            is_active=True,
        ),
    ]

    session.add_all(tiers)
    session.flush()

    return tiers


def seed_coupons(session) -> list[Coupon]:
    now = now_utc()
    coupons = [
        Coupon(
            id=uuid.uuid4(),
            code="WELCOME10",
            discount_type=DiscountType.percentage,
            discount_value=money("10"),
            max_usage=100,
            usage_count=0,
            valid_from=now - timedelta(days=30),
            valid_to=now + timedelta(days=90),
            is_active=True,
        ),
        Coupon(
            id=uuid.uuid4(),
            code="SAVE500",
            discount_type=DiscountType.fixed_amount,
            discount_value=money("500"),
            max_usage=100,
            usage_count=0,
            valid_from=now - timedelta(days=30),
            valid_to=now + timedelta(days=90),
            is_active=True,
        ),
        Coupon(
            id=uuid.uuid4(),
            code="EID2026",
            discount_type=DiscountType.percentage,
            discount_value=money("15"),
            max_usage=100,
            usage_count=0,
            valid_from=now - timedelta(days=30),
            valid_to=now + timedelta(days=90),
            is_active=True,
        ),
        Coupon(
            id=uuid.uuid4(),
            code="EXPIRED20",
            discount_type=DiscountType.percentage,
            discount_value=money("20"),
            max_usage=50,
            usage_count=0,
            valid_from=now - timedelta(days=120),
            valid_to=now - timedelta(days=10),
            is_active=False,
        ),
    ]

    session.add_all(coupons)
    session.flush()

    return coupons


def calculate_discount(
    base_price: Decimal,
    coupon: Coupon | None,
) -> Decimal:
    if coupon is None:
        return Decimal("0.00")

    if coupon.discount_type == DiscountType.percentage:
        discount = base_price * coupon.discount_value / Decimal("100")
    else:
        discount = coupon.discount_value

    discount = discount.quantize(Decimal("0.01"))

    return min(
        discount,
        base_price,
    )


def _record_status_history(
    session,
    booking: Booking,
    staff_id: uuid.UUID,
) -> None:
    """Create a realistic status transition chain for a booking."""
    transitions: list[tuple[str | None, str, uuid.UUID, str]] = []

    if booking.status == BookingStatus.pending_payment:
        transitions.append(
            (None, BookingStatus.pending_payment.value, booking.created_by, "Booking created")
        )
    elif booking.status == BookingStatus.pending_approval:
        transitions.append(
            (None, BookingStatus.pending_approval.value, booking.created_by, "Booking created; awaiting host/staff approval")
        )
    elif booking.status == BookingStatus.confirmed:
        first = (
            BookingStatus.pending_approval.value
            if booking.vehicle.requires_approval
            else BookingStatus.pending_payment.value
        )
        transitions.append((None, first, booking.created_by, "Booking created"))
        transitions.append(
            (first, BookingStatus.confirmed.value, staff_id, "Payment and verification confirmed")
        )
    elif booking.status == BookingStatus.active:
        transitions.append(
            (None, BookingStatus.pending_payment.value, booking.created_by, "Booking created")
        )
        transitions.append(
            (BookingStatus.pending_payment.value, BookingStatus.confirmed.value, booking.created_by, "Payment succeeded")
        )
        transitions.append(
            (BookingStatus.confirmed.value, BookingStatus.active.value, staff_id, "Vehicle checked in and handed over")
        )
    elif booking.status == BookingStatus.completed:
        transitions.append(
            (None, BookingStatus.pending_payment.value, booking.created_by, "Booking created")
        )
        transitions.append(
            (BookingStatus.pending_payment.value, BookingStatus.confirmed.value, booking.created_by, "Payment succeeded")
        )
        transitions.append(
            (BookingStatus.confirmed.value, BookingStatus.active.value, staff_id, "Vehicle checked in")
        )
        transitions.append(
            (BookingStatus.active.value, BookingStatus.completed.value, staff_id, "Vehicle returned and checked out")
        )
    else:
        transitions.append(
            (None, BookingStatus.pending_payment.value, booking.created_by, "Booking created")
        )
        transitions.append(
            (
                BookingStatus.pending_payment.value,
                booking.status.value,
                staff_id if booking.status in (BookingStatus.rejected, BookingStatus.no_show) else booking.created_by,
                f"Booking moved to {booking.status.value}",
            )
        )

    for from_status, to_status, changed_by, reason in transitions:
        session.add(
            BookingStatusHistory(
                id=uuid.uuid4(),
                booking_id=booking.id,
                from_status=from_status,
                to_status=to_status,
                changed_by=changed_by,
                reason=reason,
            )
        )


def _seed_booking_payments(
    session,
    booking: Booking,
) -> None:
    """Create payments and corresponding ProcessedWebhookEvent rows for a booking."""
    now = now_utc()

    if booking.status in (BookingStatus.pending_approval, BookingStatus.rejected):
        return

    if booking.status in (BookingStatus.pending_payment, BookingStatus.expired):
        session.add(
            Payment(
                id=uuid.uuid4(),
                booking_id=booking.id,
                type=PaymentType.charge,
                amount=booking.total_price,
                currency=booking.currency,
                status=(
                    PaymentStatus.pending
                    if booking.status == BookingStatus.pending_payment
                    else PaymentStatus.cancelled
                ),
                stripe_payment_intent_id=f"pi_{uuid.uuid4().hex}",
                idempotency_key=f"seed_charge_{booking.id}",
                note=(
                    "Awaiting customer payment"
                    if booking.status == BookingStatus.pending_payment
                    else "Payment window expired"
                ),
            )
        )
        return

    if booking.status == BookingStatus.cancelled:
        # Some cancelled bookings failed payment; others were paid then refunded.
        was_paid_before_cancel = random.random() < 0.5
        if not was_paid_before_cancel:
            session.add(
                Payment(
                    id=uuid.uuid4(),
                    booking_id=booking.id,
                    type=PaymentType.charge,
                    amount=booking.total_price,
                    currency=booking.currency,
                    status=PaymentStatus.failed,
                    stripe_payment_intent_id=f"pi_{uuid.uuid4().hex}",
                    idempotency_key=f"seed_charge_{booking.id}",
                    failure_reason="card_declined",
                )
            )
            return

        charge_pi = f"pi_{uuid.uuid4().hex}"
        session.add(
            Payment(
                id=uuid.uuid4(),
                booking_id=booking.id,
                type=PaymentType.charge,
                amount=booking.total_price,
                currency=booking.currency,
                status=PaymentStatus.succeeded,
                stripe_payment_intent_id=charge_pi,
                idempotency_key=f"seed_charge_{booking.id}",
            )
        )
        session.add(
            ProcessedWebhookEvent(
                event_id=f"evt_{uuid.uuid4().hex[:24]}",
                event_type="payment_intent.succeeded",
            )
        )
        refund_amount = (booking.total_price * Decimal("0.50")).quantize(Decimal("0.01"))
        session.add(
            Payment(
                id=uuid.uuid4(),
                booking_id=booking.id,
                type=PaymentType.refund,
                amount=refund_amount,
                currency=booking.currency,
                status=PaymentStatus.succeeded,
                stripe_refund_id=f"re_{uuid.uuid4().hex}",
                idempotency_key=f"seed_refund_{booking.id}",
                note="50% refund applied per cancellation policy tier",
            )
        )
        return

    # confirmed, active, completed, no_show
    charge_pi = f"pi_{uuid.uuid4().hex}"
    session.add(
        Payment(
            id=uuid.uuid4(),
            booking_id=booking.id,
            type=PaymentType.charge,
            amount=booking.total_price,
            currency=booking.currency,
            status=PaymentStatus.succeeded,
            stripe_payment_intent_id=charge_pi,
            idempotency_key=f"seed_charge_{booking.id}",
        )
    )
    session.add(
        ProcessedWebhookEvent(
            event_id=f"evt_{uuid.uuid4().hex[:24]}",
            event_type="payment_intent.succeeded",
        )
    )

    if booking.status in (
        BookingStatus.confirmed,
        BookingStatus.active,
        BookingStatus.completed,
    ):
        auth_at = booking.actual_pickup_at or now - timedelta(days=1)
        session.add(
            Payment(
                id=uuid.uuid4(),
                booking_id=booking.id,
                type=PaymentType.deposit_hold,
                amount=booking.deposit_hold_amount,
                currency=booking.currency,
                status=PaymentStatus.succeeded,
                stripe_payment_intent_id=f"pi_{uuid.uuid4().hex}",
                idempotency_key=f"seed_deposit_{booking.id}",
                authorized_at=auth_at,
                authorization_expires_at=auth_at + timedelta(days=7),
            )
        )

    if booking.status == BookingStatus.completed:
        # Capture a small portion of the deposit on ~15% of completed bookings; release the rest.
        if random.random() < 0.15:
            capture_amount = min(money("1500"), booking.deposit_hold_amount)
            session.add(
                Payment(
                    id=uuid.uuid4(),
                    booking_id=booking.id,
                    type=PaymentType.deposit_capture,
                    amount=capture_amount,
                    currency=booking.currency,
                    status=PaymentStatus.succeeded,
                    stripe_payment_intent_id=f"pi_{uuid.uuid4().hex}",
                    idempotency_key=f"seed_capture_{booking.id}",
                    note="Captured for interior cleaning / minor scratch",
                )
            )
        else:
            session.add(
                Payment(
                    id=uuid.uuid4(),
                    booking_id=booking.id,
                    type=PaymentType.deposit_release,
                    amount=booking.deposit_hold_amount,
                    currency=booking.currency,
                    status=PaymentStatus.succeeded,
                    stripe_payment_intent_id=f"pi_{uuid.uuid4().hex}",
                    idempotency_key=f"seed_release_{booking.id}",
                )
            )


def seed_bookings(
    session,
    users: dict[str, list[User]],
    vehicles: list[Vehicle],
    locations: list[Location],
    coupons: list[Coupon],
) -> list[Booking]:
    bookings: list[Booking] = []
    active_coupons = [c for c in coupons if c.is_active]
    fleet_staff = users["fleet_staff"][0]
    today = date.today()

    past_statuses = [
        BookingStatus.completed,
        BookingStatus.completed,
        BookingStatus.completed,
        BookingStatus.cancelled,
        BookingStatus.rejected,
        BookingStatus.expired,
        BookingStatus.no_show,
    ]
    future_statuses = [
        BookingStatus.confirmed,
        BookingStatus.confirmed,
        BookingStatus.pending_payment,
        BookingStatus.pending_approval,
        BookingStatus.cancelled,
    ]

    for vehicle_idx, vehicle in enumerate(vehicles):
        # Retired vehicles only get historical bookings.
        if vehicle.status == VehicleStatus.retired:
            slots = [
                (today - timedelta(days=45), today - timedelta(days=41), BookingStatus.completed),
                (today - timedelta(days=30), today - timedelta(days=27), BookingStatus.completed),
            ]
        else:
            slots = []
            # Ensure the first 2 vehicles have an active rental straddling today.
            if vehicle_idx < 2:
                past_start = today - timedelta(days=random.randint(20, 35))
                past_end = past_start + timedelta(days=random.randint(2, 4))
                slots.append((past_start, past_end, BookingStatus.completed))

                active_start = today - timedelta(days=1)
                active_end = today + timedelta(days=random.randint(2, 4))
                slots.append((active_start, active_end, BookingStatus.active))
                vehicle.status = VehicleStatus.rented
            else:
                cursor = today - timedelta(days=random.randint(35, 65))
                number_of_bookings = random.randint(2, 3)

                for _ in range(number_of_bookings):
                    duration = random.randint(1, 5)
                    start_date = cursor
                    end_date = start_date + timedelta(days=duration)
                    # Keep bookings non-overlapping.
                    cursor = end_date + timedelta(days=random.randint(3, 8))

                    if end_date <= today:
                        status = random.choice(past_statuses)
                    elif start_date <= today < end_date:
                        status = BookingStatus.active
                        vehicle.status = VehicleStatus.rented
                    else:
                        status = random.choice(future_statuses)

                    slots.append((start_date, end_date, status))

        for start_date, end_date, status in slots:
            duration = (end_date - start_date).days
            customer = random.choice(users["customer"])
            base_price = (vehicle.daily_rate * Decimal(duration)).quantize(Decimal("0.01"))

            eligible_coupons = [
                c
                for c in active_coupons
                if c.max_usage is None or c.usage_count < c.max_usage
            ]
            coupon = (
                random.choice(eligible_coupons + [None, None, None])
                if eligible_coupons
                else None
            )
            discount_amount = calculate_discount(base_price, coupon)
            total_price = max(base_price - discount_amount, Decimal("0.00"))

            approval_deadline = (
                now_utc() + timedelta(hours=24)
                if status == BookingStatus.pending_approval
                else None
            )

            actual_pickup_at = None
            actual_return_at = None
            checked_in_by = None
            checked_out_by = None

            if status in (BookingStatus.active, BookingStatus.completed):
                actual_pickup_at = at_utc(start_date, hour=10)
                checked_in_by = fleet_staff.id
            if status == BookingStatus.completed:
                actual_return_at = at_utc(end_date, hour=11)
                checked_out_by = fleet_staff.id

            booking = Booking(
                id=uuid.uuid4(),
                customer_id=customer.id,
                vehicle_id=vehicle.id,
                pickup_location_id=vehicle.location_id,
                dropoff_location_id=random.choice(locations).id,
                start_date=start_date,
                end_date=end_date,
                status=status,
                base_price=base_price,
                discount_amount=discount_amount,
                total_price=total_price,
                currency="BDT",
                coupon_id=coupon.id if coupon else None,
                deposit_hold_amount=vehicle.deposit_amount,
                approval_deadline=approval_deadline,
                created_by=customer.id,
                actual_pickup_at=actual_pickup_at,
                actual_return_at=actual_return_at,
                checked_in_by=checked_in_by,
                checked_out_by=checked_out_by,
            )

            session.add(booking)
            bookings.append(booking)

            if coupon:
                coupon.usage_count += 1

    session.flush()

    for booking in bookings:
        if booking.coupon_id:
            session.add(
                CouponUsage(
                    id=uuid.uuid4(),
                    coupon_id=booking.coupon_id,
                    customer_id=booking.customer_id,
                    booking_id=booking.id,
                )
            )
        _record_status_history(session, booking, fleet_staff.id)
        _seed_booking_payments(session, booking)

    session.flush()

    return bookings


def seed_reviews(
    session,
    bookings: list[Booking],
) -> None:
    for booking in bookings:
        if booking.status != BookingStatus.completed:
            continue

        if random.random() > 0.7:
            continue

        review = Review(
            id=uuid.uuid4(),
            booking_id=booking.id,
            customer_id=booking.customer_id,
            vehicle_id=booking.vehicle_id,
            rating=random.randint(3, 5),
            comment=fake.sentence(nb_words=12),
        )

        session.add(review)

    session.flush()


def seed_condition_reports(
    session,
    bookings: list[Booking],
    staff_id: uuid.UUID,
) -> None:
    for booking in bookings:
        if booking.status not in (
            BookingStatus.active,
            BookingStatus.completed,
        ):
            continue

        check_in_odometer = max(1000, booking.vehicle.odometer_km - random.randint(200, 1500))

        check_in = ConditionReport(
            id=uuid.uuid4(),
            booking_id=booking.id,
            type=ReportType.check_in,
            odometer_km=check_in_odometer,
            fuel_level_pct=random.choice([50, 75, 100]),
            notes="Vehicle inspected and handed over to customer.",
            recorded_by=staff_id,
        )

        session.add(check_in)
        session.flush()

        session.add(
            ConditionReportImage(
                id=uuid.uuid4(),
                condition_report_id=check_in.id,
                image_url=f"https://picsum.photos/seed/{check_in.id}/800/600",
            )
        )

        if booking.status == BookingStatus.completed:
            check_out = ConditionReport(
                id=uuid.uuid4(),
                booking_id=booking.id,
                type=ReportType.check_out,
                odometer_km=check_in_odometer + random.randint(50, 500),
                fuel_level_pct=random.choice([25, 50, 75]),
                notes="Vehicle returned and inspected after rental.",
                recorded_by=staff_id,
            )

            session.add(check_out)
            session.flush()

            session.add(
                ConditionReportImage(
                    id=uuid.uuid4(),
                    condition_report_id=check_out.id,
                    image_url=f"https://picsum.photos/seed/{check_out.id}/800/600",
                )
            )

    session.flush()


def seed_maintenance_blocks(
    session,
    vehicles: list[Vehicle],
    staff_id: uuid.UUID,
) -> None:
    eligible_vehicles = [
        v for v in vehicles if v.status != VehicleStatus.retired
    ]
    selected_vehicles = random.sample(
        eligible_vehicles,
        k=max(1, len(eligible_vehicles) // 4),
    )

    # Put one available vehicle into active maintenance today.
    in_maint_candidates = [
        v for v in eligible_vehicles if v.status == VehicleStatus.available
    ]
    if in_maint_candidates:
        maint_vehicle = in_maint_candidates[0]
        maint_vehicle.status = VehicleStatus.in_maintenance
        session.add(
            MaintenanceBlock(
                id=uuid.uuid4(),
                vehicle_id=maint_vehicle.id,
                start_date=date.today() - timedelta(days=1),
                end_date=date.today() + timedelta(days=3),
                reason="Scheduled 30,000 km service",
                created_by=staff_id,
            )
        )

    for vehicle in selected_vehicles:
        start_date = date.today() + timedelta(days=random.randint(60, 90))
        end_date = start_date + timedelta(days=random.randint(1, 4))

        maintenance = MaintenanceBlock(
            id=uuid.uuid4(),
            vehicle_id=vehicle.id,
            start_date=start_date,
            end_date=end_date,
            reason=random.choice(
                [
                    "Scheduled service",
                    "Brake inspection",
                    "Oil change",
                    "Tire replacement",
                    "General maintenance",
                ]
            ),
            created_by=staff_id,
        )

        session.add(maintenance)

    session.flush()


def seed_notifications(
    session,
    bookings: list[Booking],
) -> None:
    if not bookings:
        return

    selected_bookings = random.sample(
        bookings,
        k=min(12, len(bookings)),
    )

    for booking in selected_bookings:
        status = random.choice(
            [
                NotificationStatus.sent,
                NotificationStatus.sent,
                NotificationStatus.queued,
                NotificationStatus.failed,
            ]
        )

        notification = Notification(
            id=uuid.uuid4(),
            user_id=booking.customer_id,
            channel=random.choice(list(NotificationChannel)),
            type="booking_status_update",
            payload={
                "booking_id": str(booking.id),
                "status": booking.status.value,
            },
            status=status,
            sent_at=(now_utc() if status == NotificationStatus.sent else None),
        )

        session.add(notification)

    session.flush()


def seed_audit_logs(
    session,
    users: dict[str, list[User]],
    vehicles: list[Vehicle],
    bookings: list[Booking],
    tiers: list[RefundPolicyTier],
) -> None:
    admin = users["admin"][0]
    fleet_staff = users["fleet_staff"][0]

    for vehicle in random.sample(vehicles, k=min(5, len(vehicles))):
        session.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=admin.id,
                action="vehicle.created",
                entity_type="vehicle",
                entity_id=vehicle.id,
                meta={"source": "seed_script"},
            )
        )

    for tier in tiers:
        session.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=admin.id,
                action="refund_policy_tier.created",
                entity_type="refund_policy_tier",
                entity_id=tier.id,
                meta={
                    "hours_before_pickup": tier.hours_before_pickup,
                    "refund_percentage": str(tier.refund_percentage),
                    "source": "seed_script",
                },
            )
        )

    for booking in random.sample(bookings, k=min(5, len(bookings))):
        session.add(
            AuditLog(
                id=uuid.uuid4(),
                actor_id=fleet_staff.id,
                action="booking.status_updated",
                entity_type="booking",
                entity_id=booking.id,
                meta={"status": booking.status.value, "source": "seed_script"},
            )
        )

    session.flush()


def main() -> None:
    print("Starting database seed...")

    with SessionLocal() as session:
        with session.begin():
            print("Creating users...")
            users = seed_users(session)

            print("Creating locations...")
            locations = seed_locations(session)

            print("Creating vehicle categories...")
            categories = seed_categories(session)

            print("Creating vehicles and images...")
            vehicles = seed_vehicles(
                session,
                categories,
                locations,
            )

            print("Creating refund policy tiers...")
            tiers = seed_refund_policy_tiers(session)

            print("Creating coupons...")
            coupons = seed_coupons(session)

            print("Creating bookings, status history, payments and webhook events...")
            bookings = seed_bookings(
                session,
                users,
                vehicles,
                locations,
                coupons,
            )

            print("Creating reviews...")
            seed_reviews(
                session,
                bookings,
            )

            print("Creating condition reports...")
            fleet_staff = users["fleet_staff"][0]

            seed_condition_reports(
                session,
                bookings,
                fleet_staff.id,
            )

            print("Creating maintenance blocks...")
            seed_maintenance_blocks(
                session,
                vehicles,
                fleet_staff.id,
            )

            print("Creating notifications...")
            seed_notifications(
                session,
                bookings,
            )

            print("Creating audit logs...")
            seed_audit_logs(
                session,
                users,
                vehicles,
                bookings,
                tiers,
            )

    print()
    print("Database seed completed successfully.")
    print()
    print("Seed summary:")
    print(f"  Users: {sum(len(group) for group in users.values())}")
    print(f"  Locations: {len(locations)}")
    print(f"  Categories: {len(categories)}")
    print(f"  Vehicles: {len(vehicles)}")
    print(f"  Refund Policy Tiers: {len(tiers)}")
    print(f"  Coupons: {len(coupons)}")
    print(f"  Bookings: {len(bookings)}")
    print()
    print("Development password:")
    print(f"  {SEED_PASSWORD}")


if __name__ == "__main__":
    main()
