from __future__ import annotations

from django.contrib import admin
from django.utils.html import format_html
from .models.domain import (
    ItemCategory,
    Item,
    Location,
    StockMove,
    Reservation,
    InventoryCount,
    InventoryCountLine,
)
from .services import commands as cmd


# =========================
# Catálogo
# =========================
@admin.register(ItemCategory)
class ItemCategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "parent", "created_at")
    search_fields = ("name",)
    ordering = ("id",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("id", "sku", "name", "uom", "status", "created_at")
    list_filter = ("status", "uom")
    search_fields = ("sku", "name")
    ordering = ("-created_at",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name", "kind", "parent", "created_at")
    list_filter = ("kind",)
    search_fields = ("code", "name")
    ordering = ("id",)
    readonly_fields = ("created_at", "updated_at")


# =========================
# Movimientos
# =========================
@admin.action(description="Confirmar movimientos seleccionados")
def confirm_moves(modeladmin, request, queryset):
    ok = 0
    for mv in queryset:
        res = cmd.confirm_move(move_id=mv.id)
        if res.ok:
            ok += 1
    modeladmin.message_user(request, f"Se confirmaron {ok} movimientos.")


@admin.action(description="Completar movimientos seleccionados")
def complete_moves(modeladmin, request, queryset):
    ok = 0
    for mv in queryset:
        res = cmd.complete_move(move_id=mv.id)
        if res.ok:
            ok += 1
    modeladmin.message_user(request, f"Se completaron {ok} movimientos.")


@admin.action(description="Cancelar movimientos seleccionados")
def cancel_moves(modeladmin, request, queryset):
    ok = 0
    for mv in queryset:
        res = cmd.cancel_move(move_id=mv.id, reason="Admin bulk cancel")
        if res.ok:
            ok += 1
    modeladmin.message_user(request, f"Se cancelaron {ok} movimientos.")


@admin.register(StockMove)
class StockMoveAdmin(admin.ModelAdmin):
    list_display = (
        "id", "type", "status", "item", "quantity",
        "from_location", "to_location", "reference",
        "created_at", "done_at", "status_badge",
    )
    list_filter = ("type", "status", "from_location", "to_location", "created_at")
    search_fields = ("reference", "batch_code", "note", "item__sku")
    ordering = ("-created_at",)
    actions = [confirm_moves, complete_moves, cancel_moves]
    readonly_fields = ("created_at", "updated_at", "done_at")

    @admin.display(description="Estado")
    def status_badge(self, obj: StockMove):
        colors = {
            "DRAFT": "#777",
            "CONFIRMED": "#337ab7",
            "DONE": "#5cb85c",
            "CANCELLED": "#d9534f",
        }
        color = colors.get(obj.status, "#777")
        return format_html(
            '<span style="padding:2px 6px;border-radius:4px;background:{};color:#fff;">{}</span>',
            color,
            obj.status,
        )


# =========================
# Reservas
# =========================
@admin.action(description="Cancelar reservas seleccionadas")
def cancel_reservations(modeladmin, request, queryset):
    ok = 0
    for r in queryset:
        res = cmd.cancel_reservation(reservation_id=r.id, reason="Admin bulk cancel")
        if res.ok:
            ok += 1
    modeladmin.message_user(request, f"Se cancelaron {ok} reservas.")


@admin.action(description="Despachar (fulfill) reservas seleccionadas")
def fulfill_reservations(modeladmin, request, queryset):
    ok = 0
    for r in queryset:
        res = cmd.fulfill_reservation(reservation_id=r.id)
        if res.ok:
            ok += 1
    modeladmin.message_user(request, f"Se despacharon {ok} reservas.")


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "status", "item", "location", "quantity",
        "reference", "expires_at", "fulfilled_at", "created_at",
    )
    list_filter = ("status", "location", "expires_at", "created_at")
    search_fields = ("reference", "item__sku", "location__code")
    ordering = ("-created_at",)
    actions = [cancel_reservations, fulfill_reservations]
    readonly_fields = ("created_at", "updated_at", "fulfilled_at")


# =========================
# Conteos
# =========================
class InventoryCountLineInline(admin.TabularInline):
    model = InventoryCountLine
    extra = 0
    fields = ("item", "system_qty", "counted_qty", "diff_qty", "created_at")
    readonly_fields = ("created_at", "diff_qty")
    can_delete = False
    show_change_link = False


@admin.register(InventoryCount)
class InventoryCountAdmin(admin.ModelAdmin):
    list_display = ("id", "location", "status", "scheduled_at", "closed_at", "created_at")
    list_filter = ("status", "location", "scheduled_at", "closed_at")
    search_fields = ("note", "location__code", "location__name")
    ordering = ("-created_at",)
    inlines = [InventoryCountLineInline]
    readonly_fields = ("created_at", "updated_at", "closed_at")
