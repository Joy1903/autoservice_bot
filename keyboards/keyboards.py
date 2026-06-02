from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder


# ── Main menus ─────────────────────────────────────────────────────────────

def client_main_menu() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.button(text="🚗 Мои автомобили")
    kb.button(text="🔧 Записаться на ремонт")
    kb.button(text="📋 Мои заявки")
    kb.button(text="📖 История ремонтов")
    kb.adjust(2)
    return kb.as_markup(resize_keyboard=True)


def staff_main_menu() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.button(text="📋 Активные заявки")
    kb.button(text="🔍 Все заявки")
    kb.adjust(2)
    return kb.as_markup(resize_keyboard=True)


def request_phone_keyboard() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.button(text="📱 Отправить номер телефона", request_contact=True)
    return kb.as_markup(resize_keyboard=True, one_time_keyboard=True)


def cancel_keyboard() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardBuilder()
    kb.button(text="❌ Отмена")
    return kb.as_markup(resize_keyboard=True)


# ── Vehicles ───────────────────────────────────────────────────────────────

def vehicles_keyboard(vehicles: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for v in vehicles:
        builder.button(
            text=f"🚗 {v.brand} {v.model} ({v.license_plate or 'б/н'})",
            callback_data=f"vehicle:{v.id}"
        )
    builder.button(text="➕ Добавить автомобиль", callback_data="vehicle:add")
    builder.adjust(1)
    return builder.as_markup()


def vehicles_select_keyboard(vehicles: list) -> InlineKeyboardMarkup:
    """For work order creation — select a vehicle."""
    builder = InlineKeyboardBuilder()
    for v in vehicles:
        builder.button(
            text=f"{v.brand} {v.model} ({v.license_plate or 'б/н'})",
            callback_data=f"order_vehicle:{v.id}"
        )
    builder.adjust(1)
    return builder.as_markup()


def vehicle_actions_keyboard(vehicle_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑 Удалить", callback_data=f"vehicle_delete:{vehicle_id}")
    builder.button(text="◀️ Назад", callback_data="vehicle:list")
    builder.adjust(2)
    return builder.as_markup()


# ── Services ───────────────────────────────────────────────────────────────

def services_keyboard(services: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for s in services:
        builder.button(text=s.name, callback_data=f"order_service:{s.id}")
    builder.adjust(1)
    return builder.as_markup()


# ── Work orders ────────────────────────────────────────────────────────────

def work_orders_keyboard(orders: list, prefix: str = "order") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for o in orders:
        builder.button(
            text=f"#{o.id} {o.vehicle.brand} {o.vehicle.model} — {o.status}",
            callback_data=f"{prefix}:{o.id}"
        )
    builder.adjust(1)
    return builder.as_markup()


def order_confirm_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Подтвердить", callback_data="order_confirm:yes")
    builder.button(text="❌ Отмена", callback_data="order_confirm:no")
    builder.adjust(2)
    return builder.as_markup()


def estimate_approve_keyboard(order_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Одобрить", callback_data=f"estimate_approve:{order_id}:yes")
    builder.button(text="❌ Отказаться", callback_data=f"estimate_approve:{order_id}:no")
    builder.adjust(2)
    return builder.as_markup()


# ── Staff ──────────────────────────────────────────────────────────────────

def status_keyboard(order_id: int) -> InlineKeyboardMarkup:
    from models import OrderStatus
    builder = InlineKeyboardBuilder()
    for s in OrderStatus:
        builder.button(text=s.value, callback_data=f"set_status:{order_id}:{s.value}")
    builder.adjust(2)
    return builder.as_markup()


def staff_order_keyboard(order_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Изменить статус", callback_data=f"staff_status:{order_id}")
    builder.button(text="📸 Добавить фото", callback_data=f"staff_photo:{order_id}")
    builder.button(text="💰 Создать смету", callback_data=f"staff_estimate:{order_id}")
    builder.button(text="◀️ Назад", callback_data="staff_orders:active")
    builder.adjust(1)
    return builder.as_markup()


def photo_stage_keyboard(order_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📷 До ремонта", callback_data=f"photo_stage:{order_id}:before")
    builder.button(text="🔧 В процессе", callback_data=f"photo_stage:{order_id}:during")
    builder.button(text="✅ После ремонта", callback_data=f"photo_stage:{order_id}:after")
    builder.adjust(1)
    return builder.as_markup()
