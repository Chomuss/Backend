from __future__ import annotations

from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from ..models.domain import (
    Author,
    Publisher,
    CategoryTag,
    Book,
    BookCopy,
    Reader,
    CirculationPolicy,
    Loan,
    Reservation,
    FineTransaction,
)
from ..services import commands as cmd
from ..services.validators import CommandResult, validate_isbn13

User = get_user_model()


# ======================================================
# Helpers
# ======================================================
def _ensure_ok(res: CommandResult):
    if not res.ok:
        raise ValidationError(res.detail or "Operación no permitida.")
    return res.data


# ======================================================
# Catálogos base
# ======================================================
class AuthorReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "full_name", "created_at", "updated_at"]
        read_only_fields = fields


class PublisherReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Publisher
        fields = ["id", "name", "created_at", "updated_at"]
        read_only_fields = fields


class CategoryTagReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoryTag
        fields = ["id", "name", "slug", "created_at", "updated_at"]
        read_only_fields = fields


# =======================
# Catálogos (write)
# =======================
class AuthorWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Author
        fields = ["id", "full_name"]

    def create(self, validated_data):
        return Author.objects.create(**validated_data)

    def update(self, instance: Author, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance


class PublisherWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Publisher
        fields = ["id", "name"]

    def create(self, validated_data):
        return Publisher.objects.create(**validated_data)

    def update(self, instance: Publisher, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance


class CategoryTagWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoryTag
        fields = ["id", "name", "slug"]

    def create(self, validated_data):
        return CategoryTag.objects.create(**validated_data)

    def update(self, instance: CategoryTag, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance


# ======================================================
# Book
# ======================================================
class BookReadSerializer(serializers.ModelSerializer):
    authors = AuthorReadSerializer(many=True, read_only=True)
    categories = CategoryTagReadSerializer(many=True, read_only=True)
    publisher_name = serializers.CharField(source="publisher.name", read_only=True)

    class Meta:
        model = Book
        fields = [
            "id",
            "isbn13",
            "title",
            "subtitle",
            "publisher",
            "publisher_name",
            "published_year",
            "authors",
            "categories",
            "cover_url",
            "copies_total_cache",
            "copies_available_cache",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BookUpsertSerializer(serializers.Serializer):
    isbn13 = serializers.CharField()
    title = serializers.CharField()
    subtitle = serializers.CharField(required=False, allow_blank=True)
    publisher_id = serializers.IntegerField(required=False, allow_null=True)
    published_year = serializers.IntegerField(required=False, allow_null=True)
    author_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    category_ids = serializers.ListField(child=serializers.IntegerField(), required=False)
    cover_url = serializers.URLField(required=False, allow_blank=True)

    def validate_isbn13(self, value):
        v = validate_isbn13(value)
        if not v.ok:
            raise ValidationError(v.detail)
        return v.data

    def create(self, validated_data):
        # upsert principal
        book = _ensure_ok(
            cmd.upsert_book(
                isbn13=validated_data["isbn13"],
                title=validated_data["title"],
                subtitle=validated_data.get("subtitle", ""),
                publisher_id=validated_data.get("publisher_id"),
                published_year=validated_data.get("published_year"),
                cover_url=validated_data.get("cover_url", ""),
            )
        )
        if "author_ids" in validated_data:
            book.authors.set(list(validated_data["author_ids"] or []))
        if "category_ids" in validated_data:
            book.categories.set(list(validated_data["category_ids"] or []))
        book.refresh_from_db()
        return book

    def update(self, instance: Book, validated_data):
        payload = {**validated_data, "isbn13": instance.isbn13, "title": validated_data.get("title", instance.title)}
        return self.create(payload)

class BookWriteSerializer(BookUpsertSerializer):
    """Wrapper para mantener el nombre esperado en imports."""


# ======================================================
# BookCopy
# ======================================================
class BookCopyReadSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)

    class Meta:
        model = BookCopy
        fields = [
            "id",
            "book_id",
            "book_title",
            "barcode",
            "status",
            "location",
            "notes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BookCopyCreateSerializer(serializers.Serializer):
    book_id = serializers.IntegerField()
    barcode = serializers.CharField()
    status = serializers.CharField(default="AVAILABLE")
    location = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def create(self, validated_data):
        return _ensure_ok(cmd.add_copy(**validated_data))


class CopySetStatusSerializer(serializers.Serializer):
    status = serializers.CharField()

    def save(self, **kwargs):
        copy: BookCopy = self.context["copy"]
        return _ensure_ok(cmd.set_copy_status(copy_id=copy.id, status=self.validated_data["status"]))


class BookCopyWriteSerializer(serializers.ModelSerializer):
    """
    Serializer 'write' completo:
    - create: usa cmd.add_copy
    - update: si cambia 'status' usa cmd.set_copy_status; el resto se persiste por ORM
    """
    book_id = serializers.IntegerField(write_only=True, required=False)

    class Meta:
        model = BookCopy
        fields = ["id", "book_id", "barcode", "status", "location", "notes"]

    def create(self, validated_data):
        if "book_id" not in validated_data:
            raise ValidationError("Debe indicar 'book_id'.")
        payload = {
            "book_id": validated_data["book_id"],
            "barcode": validated_data["barcode"],
            "status": validated_data.get("status", "AVAILABLE"),
            "location": validated_data.get("location", ""),
            "notes": validated_data.get("notes", ""),
        }
        return _ensure_ok(cmd.add_copy(**payload))

    def update(self, instance: BookCopy, validated_data):
        if "status" in validated_data and validated_data["status"] != instance.status:
            _ensure_ok(cmd.set_copy_status(copy_id=instance.id, status=validated_data["status"]))
            instance.refresh_from_db()

        simple_fields = []
        if "barcode" in validated_data and validated_data["barcode"] != instance.barcode:
            instance.barcode = validated_data["barcode"]
            simple_fields.append("barcode")
        if "location" in validated_data and validated_data["location"] != instance.location:
            instance.location = validated_data["location"]
            simple_fields.append("location")
        if "notes" in validated_data and validated_data["notes"] != instance.notes:
            instance.notes = validated_data["notes"]
            simple_fields.append("notes")
        if "book_id" in validated_data and validated_data["book_id"] and validated_data["book_id"] != instance.book_id:
            instance.book_id = validated_data["book_id"]
            simple_fields.append("book_id")

        if simple_fields:
            instance.save(update_fields=[*simple_fields, "updated_at"])
        return instance


# ======================================================
# Reader
# ======================================================
class ReaderReadSerializer(serializers.ModelSerializer):
    policy_name = serializers.CharField(source="policy.name", read_only=True)

    class Meta:
        model = Reader
        fields = [
            "id",
            "user",
            "full_name",
            "email",
            "phone",
            "status",
            "blocked_until",
            "policy",
            "policy_name",
            "fines_balance",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ReaderCreateSerializer(serializers.Serializer):
    full_name = serializers.CharField()
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(required=False, allow_blank=True)
    policy_id = serializers.IntegerField(required=False, allow_null=True)

    def create(self, validated_data):
        return _ensure_ok(cmd.register_reader(**validated_data))


class ReaderWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reader
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "status",
            "blocked_until",
            "policy",
        ]

    def create(self, validated_data):
        return _ensure_ok(
            cmd.register_reader(
                full_name=validated_data["full_name"],
                email=validated_data.get("email", ""),
                phone=validated_data.get("phone", ""),
                policy_id=validated_data.get("policy").id if validated_data.get("policy") else None,
            )
        )

    def update(self, instance: Reader, validated_data):
        for k, v in validated_data.items():
            setattr(instance, k, v)
        instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance


# ======================================================
# CirculationPolicy
# ======================================================
class PolicyReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = CirculationPolicy
        fields = [
            "id",
            "name",
            "max_active_loans",
            "max_renewals",
            "loan_days",
            "daily_fine",
            "allow_reservations",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PolicyWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = CirculationPolicy
        fields = ["id", "name", "max_active_loans", "max_renewals", "loan_days", "daily_fine", "allow_reservations"]


# ======================================================
# Loan
# ======================================================
class LoanReadSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    reader_name = serializers.CharField(source="reader.full_name", read_only=True)
    barcode = serializers.CharField(source="copy.barcode", read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id",
            "book_id",
            "book_title",
            "copy_id",
            "barcode",
            "reader_id",
            "reader_name",
            "status",
            "due_date",
            "renewals_used",
            "fine_accrued",
            "returned_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class LoanCreateSerializer(serializers.Serializer):
    copy_id = serializers.IntegerField()
    reader_id = serializers.IntegerField()
    due_date = serializers.DateField(required=False, allow_null=True)

    def create(self, validated_data):
        return _ensure_ok(cmd.create_loan(**validated_data))


class LoanReturnSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        loan: Loan = self.context["loan"]
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.return_loan(loan_id=loan.id))
        return {"ok": True}


class LoanRenewSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        loan: Loan = self.context["loan"]
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.renew_loan(loan_id=loan.id))
        return {"ok": True}


# ======================================================
# Reservation
# ======================================================
class ReservationReadSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    reader_name = serializers.CharField(source="reader.full_name", read_only=True)

    class Meta:
        model = Reservation
        fields = [
            "id",
            "book_id",
            "book_title",
            "reader_id",
            "reader_name",
            "status",
            "queue_position",
            "placed_at",
            "expires_at",
            "fulfilled_by_loan_id",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ReservationCreateSerializer(serializers.Serializer):
    book_id = serializers.IntegerField()
    reader_id = serializers.IntegerField()
    expires_at = serializers.DateTimeField(required=False, allow_null=True)

    def create(self, validated_data):
        return _ensure_ok(cmd.place_reservation(**validated_data))


class ReservationCancelSerializer(serializers.Serializer):
    confirm = serializers.BooleanField(default=True)

    def save(self, **kwargs):
        resv: Reservation = self.context["reservation"]
        if not self.validated_data.get("confirm", True):
            return {"ok": False}
        _ensure_ok(cmd.cancel_reservation(reservation_id=resv.id))
        return {"ok": True}


class ReservationFulfillSerializer(serializers.Serializer):
    copy_id = serializers.IntegerField(required=False, allow_null=True)

    def save(self, **kwargs):
        resv: Reservation = self.context["reservation"]
        data = _ensure_ok(cmd.fulfill_reservation(reservation_id=resv.id, copy_id=self.validated_data.get("copy_id")))
        return {"ok": True, "loan_id": data["loan"].id}


# ======================================================
# Fine Transactions / Payments
# ======================================================
class FineTransactionReadSerializer(serializers.ModelSerializer):
    reader_name = serializers.CharField(source="reader.full_name", read_only=True)

    class Meta:
        model = FineTransaction
        fields = ["id", "reader_id", "reader_name", "loan_id", "amount", "direction", "reason", "recorded_at"]
        read_only_fields = fields


class FineReadSerializer(FineTransactionReadSerializer):
    """Alias para cumplir con el import esperado."""


class RecordPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=10, decimal_places=2)
    reason = serializers.CharField(required=False, allow_blank=True, default="Pago de multa")

    def save(self, **kwargs):
        reader: Reader = self.context["reader"]
        data = _ensure_ok(
            cmd.record_payment(
                reader_id=reader.id,
                amount=Decimal(self.validated_data["amount"]),
                reason=self.validated_data.get("reason", "Pago de multa"),
            )
        )
        return {"ok": True, "balance": data["balance"]}


class FinePaymentSerializer(RecordPaymentSerializer):
    """Alias para cumplir con el import esperado."""
