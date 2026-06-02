from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from models import async_session, OrderStatus
from utils.db_helpers import (
    get_user, get_user_vehicles, get_services,
    create_work_order, get_user_orders, get_order,
    approve_estimate, update_order_status
)
from utils.states import CreateOrderStates
from keyboards import (
    client_main_menu, cancel_keyboard, vehicles_select_keyboard,
    services_keyboard, order_confirm_keyboard, work_orders_keyboard,
    estimate_approve_keyboard
)

router = Router()


# ── Create order ───────────────────────────────────────────────────────────

@router.message(F.text == "🔧 Записаться на ремонт")
async def start_order(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user:
            await message.answer("Сначала пройдите регистрацию: /start")
            return
        vehicles = await get_user_vehicles(session, user.id)

    if not vehicles:
        await message.answer(
            "У вас нет автомобилей. Сначала добавьте автомобиль в разделе 🚗 Мои автомобили."
        )
        return

    await state.set_state(CreateOrderStates.select_vehicle)
    await message.answer("Выберите автомобиль:", reply_markup=vehicles_select_keyboard(vehicles))


@router.callback_query(CreateOrderStates.select_vehicle, F.data.startswith("order_vehicle:"))
async def order_select_vehicle(callback: CallbackQuery, state: FSMContext):
    vehicle_id = int(callback.data.split(":")[1])
    await state.update_data(vehicle_id=vehicle_id)
    await state.set_state(CreateOrderStates.select_service)

    async with async_session() as session:
        services = await get_services(session)

    await callback.message.edit_text("Выберите услугу:", reply_markup=services_keyboard(services))


@router.callback_query(CreateOrderStates.select_service, F.data.startswith("order_service:"))
async def order_select_service(callback: CallbackQuery, state: FSMContext):
    service_id = int(callback.data.split(":")[1])
    await state.update_data(service_id=service_id)
    await state.set_state(CreateOrderStates.comment)
    await callback.message.answer(
        "Опишите проблему или оставьте комментарий (или /skip):",
        reply_markup=cancel_keyboard()
    )
    await callback.answer()


@router.message(CreateOrderStates.comment)
async def order_comment(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=client_main_menu())
        return
    comment = "" if message.text.startswith("/skip") else message.text.strip()
    await state.update_data(comment=comment)
    await state.set_state(CreateOrderStates.confirm)

    data = await state.get_data()
    async with async_session() as session:
        from utils.db_helpers import get_vehicle, get_service
        v = await get_vehicle(session, data["vehicle_id"])
        s = await get_service(session, data["service_id"])

    text = (
        "📋 <b>Подтвердите заявку:</b>\n\n"
        f"🚗 Автомобиль: {v.brand} {v.model}\n"
        f"🔧 Услуга: {s.name}\n"
        f"💬 Комментарий: {comment or '—'}\n"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=order_confirm_keyboard())


@router.callback_query(CreateOrderStates.confirm, F.data == "order_confirm:yes")
async def order_confirm(callback: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()

    async with async_session() as session:
        user = await get_user(session, callback.from_user.id)
        order = await create_work_order(
            session, user.id,
            data["vehicle_id"], data["service_id"], data.get("comment", "")
        )

    await callback.message.edit_text(
        f"✅ Заявка #{order.id} создана!\n"
        f"Статус: {order.status}\n"
        f"Мы свяжемся с вами для подтверждения времени."
    )
    await callback.message.answer("Главное меню:", reply_markup=client_main_menu())


@router.callback_query(CreateOrderStates.confirm, F.data == "order_confirm:no")
async def order_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Заявка отменена.")
    await callback.message.answer("Главное меню:", reply_markup=client_main_menu())


# ── My orders ──────────────────────────────────────────────────────────────

@router.message(F.text == "📋 Мои заявки")
async def my_orders(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user:
            await message.answer("Сначала пройдите регистрацию: /start")
            return
        orders = await get_user_orders(session, user.id, active_only=True)

    if not orders:
        await message.answer("У вас нет активных заявок.")
        return

    await message.answer(
        f"📋 Активные заявки ({len(orders)}):",
        reply_markup=work_orders_keyboard(orders, prefix="client_order")
    )


@router.callback_query(F.data.startswith("client_order:"))
async def client_order_detail(callback: CallbackQuery):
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
            f"\n\n💰 <b>Смета:</b>\n"
            f"Работы: {est.labor_cost:,.0f} сум\n"
            f"Запчасти: {est.parts_cost:,.0f} сум\n"
            f"Итого: {est.total_cost:,.0f} сум\n"
            f"Статус сметы: {'✅ Одобрена' if est.approved else ('❌ Отклонена' if est.approved is False else '⏳ Ожидает')}"
        )

    photos_text = f"\n📸 Фото: {len(order.photos)} шт." if order.photos else ""

    text = (
        f"📋 <b>Заявка #{order.id}</b>\n"
        f"Дата: {order.created_at.strftime('%d.%m.%Y %H:%M')}\n"
        f"🚗 {order.vehicle.brand} {order.vehicle.model}\n"
        f"🔧 Услуга: {order.service.name}\n"
        f"💬 Комментарий: {order.comment or '—'}\n"
        f"📊 Статус: <b>{order.status}</b>"
        f"{est_text}{photos_text}"
    )
    await callback.message.edit_text(text, parse_mode="HTML")


# ── History ────────────────────────────────────────────────────────────────

@router.message(F.text == "📖 История ремонтов")
async def repair_history(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user:
            await message.answer("Сначала пройдите регистрацию: /start")
            return
        orders = await get_user_orders(session, user.id, active_only=False)

    completed = [o for o in orders if o.status in (OrderStatus.COMPLETED.value, OrderStatus.CANCELLED.value)]
    if not completed:
        await message.answer("История ремонтов пуста.")
        return

    lines = []
    for o in completed:
        cost = f"{o.estimate.total_cost:,.0f} сум" if o.estimate else "—"
        lines.append(
            f"📅 {o.created_at.strftime('%d.%m.%Y')} — "
            f"{o.vehicle.brand} {o.vehicle.model} — "
            f"{o.service.name} — {cost} [{o.status}]"
        )

    await message.answer("📖 <b>История ремонтов:</b>\n\n" + "\n".join(lines), parse_mode="HTML")


# ── Estimate approval (inline button from notification) ────────────────────

@router.callback_query(F.data.startswith("estimate_approve:"))
async def estimate_approve(callback: CallbackQuery, bot: Bot):
    _, order_id_str, decision = callback.data.split(":")
    order_id = int(order_id_str)
    approved = decision == "yes"

    async with async_session() as session:
        await approve_estimate(session, order_id, approved)
        order = await get_order(session, order_id)
        # update status accordingly
        new_status = OrderStatus.IN_PROGRESS.value if approved else OrderStatus.CANCELLED.value
        await update_order_status(session, order, new_status)
        staff_telegram_id = None  # notifications to staff handled separately

    result_text = "✅ Смета одобрена! Ремонт начат." if approved else "❌ Вы отказались от ремонта."
    await callback.message.edit_text(result_text)
    await callback.answer()
