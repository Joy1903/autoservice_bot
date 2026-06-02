from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext

from models import async_session, OrderStatus
from utils.db_helpers import (
    get_user, get_all_orders, get_order,
    update_order_status, create_estimate, add_photo
)
from utils.states import EstimateStates, PhotoStates
from keyboards import (
    staff_main_menu, staff_order_keyboard, status_keyboard,
    photo_stage_keyboard, estimate_approve_keyboard, cancel_keyboard
)

router = Router()

STATUS_EMOJIS = {
    OrderStatus.SCHEDULED.value: "📅",
    OrderStatus.INSPECTING.value: "🔍",
    OrderStatus.WAITING_APPROVAL.value: "⏳",
    OrderStatus.IN_PROGRESS.value: "🔧",
    OrderStatus.READY.value: "✅",
    OrderStatus.COMPLETED.value: "🏁",
    OrderStatus.CANCELLED.value: "❌",
}

NOTIFY_MESSAGES = {
    OrderStatus.INSPECTING.value: "🔍 Ваш автомобиль принят на диагностику.",
    OrderStatus.WAITING_APPROVAL.value: None,  # sent separately with estimate
    OrderStatus.IN_PROGRESS.value: "🔧 Ремонт вашего автомобиля начат.",
    OrderStatus.READY.value: "✅ Ваш автомобиль готов! Можно забирать.",
    OrderStatus.COMPLETED.value: "🏁 Ремонт завершён. Спасибо за обращение!",
    OrderStatus.CANCELLED.value: "❌ Ваша заявка отменена.",
}


async def notify_client(bot: Bot, user_telegram_id: int, text: str):
    try:
        await bot.send_message(user_telegram_id, text)
    except Exception:
        pass


# ── Order lists ────────────────────────────────────────────────────────────

@router.message(F.text.in_({"📋 Активные заявки", "/work_orders"}))
@router.message(Command("work_orders"))
async def staff_active_orders(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user or not user.is_staff:
            await message.answer("⛔ Доступ запрещён.")
            return
        orders = await get_all_orders(session, active_only=True)

    if not orders:
        await message.answer("Нет активных заявок.", reply_markup=staff_main_menu())
        return

    lines = []
    for o in orders:
        emoji = STATUS_EMOJIS.get(o.status, "")
        lines.append(f"{emoji} #{o.id} | {o.user.full_name} | {o.vehicle.brand} {o.vehicle.model} | {o.status}")

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    builder = InlineKeyboardBuilder()
    for o in orders:
        builder.button(
            text=f"#{o.id} {o.vehicle.brand} {o.vehicle.model}",
            callback_data=f"staff_order:{o.id}"
        )
    builder.adjust(1)

    await message.answer(
        f"📋 Активные заявки ({len(orders)}):",
        reply_markup=builder.as_markup()
    )


@router.message(F.text == "🔍 Все заявки")
async def staff_all_orders(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user or not user.is_staff:
            await message.answer("⛔ Доступ запрещён.")
            return
        orders = await get_all_orders(session, active_only=False)

    if not orders:
        await message.answer("Заявок нет.", reply_markup=staff_main_menu())
        return

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    builder = InlineKeyboardBuilder()
    for o in orders[:20]:  # limit display
        builder.button(
            text=f"#{o.id} {o.vehicle.brand} {o.vehicle.model} [{o.status}]",
            callback_data=f"staff_order:{o.id}"
        )
    builder.adjust(1)
    await message.answer(f"🔍 Все заявки (показано до 20):", reply_markup=builder.as_markup())


@router.callback_query(F.data == "staff_orders:active")
async def cb_staff_orders_active(callback: CallbackQuery):
    async with async_session() as session:
        orders = await get_all_orders(session, active_only=True)

    from aiogram.utils.keyboard import InlineKeyboardBuilder
    builder = InlineKeyboardBuilder()
    for o in orders:
        builder.button(
            text=f"#{o.id} {o.vehicle.brand} {o.vehicle.model}",
            callback_data=f"staff_order:{o.id}"
        )
    builder.adjust(1)

    text = f"📋 Активные заявки ({len(orders)}):" if orders else "Нет активных заявок."
    await callback.message.edit_text(text, reply_markup=builder.as_markup() if orders else None)


# ── Order detail ───────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("staff_order:"))
async def staff_order_detail(callback: CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        order = await get_order(session, order_id)

    if not order:
        await callback.answer("Заявка не найдена.")
        return

    est_text = ""
    if order.estimate:
        est = order.estimate
        est_text = (
            f"\n💰 Смета: {est.total_cost:,.0f} сум "
            f"({'✅ одобрена' if est.approved else ('❌ отклонена' if est.approved is False else '⏳ ожидает')})"
        )

    text = (
        f"📋 <b>Заявка #{order.id}</b>\n"
        f"Клиент: {order.user.full_name}\n"
        f"Телефон: {order.user.phone or '—'}\n"
        f"🚗 {order.vehicle.brand} {order.vehicle.model} ({order.vehicle.license_plate or '—'})\n"
        f"VIN: {order.vehicle.vin or '—'}\n"
        f"Пробег: {order.vehicle.mileage or '—'} км\n"
        f"🔧 Услуга: {order.service.name}\n"
        f"💬 Комментарий: {order.comment or '—'}\n"
        f"📊 Статус: <b>{order.status}</b>\n"
        f"📅 Создана: {order.created_at.strftime('%d.%m.%Y %H:%M')}"
        f"{est_text}\n"
        f"📸 Фото: {len(order.photos)} шт."
    )
    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=staff_order_keyboard(order.id))


# ── Change status ──────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("staff_status:"))
async def staff_change_status(callback: CallbackQuery):
    order_id = int(callback.data.split(":")[1])
    await callback.message.edit_text(
        "Выберите новый статус:",
        reply_markup=status_keyboard(order_id)
    )


@router.callback_query(F.data.startswith("set_status:"))
async def set_status(callback: CallbackQuery, bot: Bot):
    parts = callback.data.split(":", 2)
    order_id = int(parts[1])
    new_status = parts[2]

    async with async_session() as session:
        order = await get_order(session, order_id)
        if not order:
            await callback.answer("Заявка не найдена.")
            return
        await update_order_status(session, order, new_status)
        client_tg_id = order.user.telegram_id

    await callback.answer(f"Статус изменён: {new_status}")

    # Notify client
    notify_text = NOTIFY_MESSAGES.get(new_status)
    if notify_text:
        await notify_client(
            bot, client_tg_id,
            f"📬 <b>Обновление по заявке #{order_id}</b>\n{notify_text}",
        )

    # Reload order detail
    async with async_session() as session:
        order = await get_order(session, order_id)
    est_text = ""
    if order.estimate:
        est = order.estimate
        est_text = f"\n💰 Смета: {est.total_cost:,.0f} сум"
    text = (
        f"📋 <b>Заявка #{order.id}</b>\n"
        f"Клиент: {order.user.full_name}\n"
        f"🚗 {order.vehicle.brand} {order.vehicle.model}\n"
        f"🔧 {order.service.name}\n"
        f"📊 Статус: <b>{order.status}</b>"
        f"{est_text}"
    )
    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=staff_order_keyboard(order.id))


# ── Photos ─────────────────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("staff_photo:"))
async def staff_add_photo(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split(":")[1])
    await state.update_data(photo_order_id=order_id)
    await state.set_state(PhotoStates.select_stage)
    await callback.message.answer("Выберите этап:", reply_markup=photo_stage_keyboard(order_id))
    await callback.answer()


@router.callback_query(PhotoStates.select_stage, F.data.startswith("photo_stage:"))
async def photo_stage_selected(callback: CallbackQuery, state: FSMContext):
    _, order_id_str, stage = callback.data.split(":")
    await state.update_data(photo_stage=stage, photo_order_id=int(order_id_str))
    await state.set_state(PhotoStates.waiting_photo)
    await callback.message.answer("Отправьте фотографию:", reply_markup=cancel_keyboard())
    await callback.answer()


@router.message(PhotoStates.waiting_photo, F.photo)
async def receive_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    order_id = data["photo_order_id"]
    stage = data["photo_stage"]
    file_id = message.photo[-1].file_id  # largest size

    async with async_session() as session:
        await add_photo(session, order_id, file_id, stage)

    await state.clear()
    stage_labels = {"before": "до ремонта", "during": "в процессе", "after": "после ремонта"}
    await message.answer(
        f"✅ Фото ({stage_labels.get(stage, stage)}) добавлено к заявке #{order_id}.",
        reply_markup=staff_main_menu()
    )


@router.message(PhotoStates.waiting_photo)
async def photo_not_photo(message: Message):
    if message.text == "❌ Отмена":
        from aiogram.fsm.context import FSMContext
    await message.answer("Пожалуйста, отправьте фотографию или нажмите ❌ Отмена.")


# ── Estimate creation ──────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("staff_estimate:"))
async def staff_create_estimate(callback: CallbackQuery, state: FSMContext):
    order_id = int(callback.data.split(":")[1])
    await state.update_data(estimate_order_id=order_id)
    await state.set_state(EstimateStates.labor_cost)
    await callback.message.answer(
        "Введите стоимость работ (в сумах):", reply_markup=cancel_keyboard()
    )
    await callback.answer()


@router.message(EstimateStates.labor_cost)
async def estimate_labor(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=staff_main_menu())
        return
    try:
        labor = float(message.text.replace(" ", "").replace(",", "."))
    except ValueError:
        await message.answer("Введите числовое значение:")
        return
    await state.update_data(labor_cost=labor)
    await state.set_state(EstimateStates.parts_cost)
    await message.answer("Введите стоимость запчастей (или 0):")


@router.message(EstimateStates.parts_cost)
async def estimate_parts(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=staff_main_menu())
        return
    try:
        parts = float(message.text.replace(" ", "").replace(",", "."))
    except ValueError:
        await message.answer("Введите числовое значение:")
        return
    await state.update_data(parts_cost=parts)
    await state.set_state(EstimateStates.comment)
    await message.answer("Добавьте комментарий к смете (или /skip):")


@router.message(EstimateStates.comment)
async def estimate_comment(message: Message, state: FSMContext, bot: Bot):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=staff_main_menu())
        return
    comment = "" if message.text.startswith("/skip") else message.text.strip()
    data = await state.get_data()
    order_id = data["estimate_order_id"]
    labor = data["labor_cost"]
    parts = data["parts_cost"]
    total = labor + parts

    async with async_session() as session:
        est = await create_estimate(session, order_id, labor, parts, comment)
        order = await get_order(session, order_id)
        await update_order_status(session, order, OrderStatus.WAITING_APPROVAL.value)
        client_tg_id = order.user.telegram_id
        vehicle_info = f"{order.vehicle.brand} {order.vehicle.model}"
        service_name = order.service.name

    await state.clear()
    await message.answer(
        f"✅ Смета создана! Итого: {total:,.0f} сум\nКлиенту отправлен запрос на согласование.",
        reply_markup=staff_main_menu()
    )

    # Send approval request to client
    client_text = (
        f"📬 <b>Смета по заявке #{order_id}</b>\n\n"
        f"🚗 {vehicle_info}\n"
        f"🔧 {service_name}\n\n"
        f"💰 Стоимость работ: {labor:,.0f} сум\n"
        f"🔩 Стоимость запчастей: {parts:,.0f} сум\n"
        f"<b>Итого: {total:,.0f} сум</b>\n"
    )
    if comment:
        client_text += f"💬 Комментарий: {comment}\n"
    client_text += "\nПожалуйста, согласуйте смету:"

    await notify_client(bot, client_tg_id, client_text)
    # Send approve keyboard separately so it works
    try:
        await bot.send_message(
            client_tg_id,
            "Ваше решение:",
            reply_markup=estimate_approve_keyboard(order_id)
        )
    except Exception:
        pass
