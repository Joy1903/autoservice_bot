from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext

from models import async_session
from utils.db_helpers import (
    get_user, get_user_vehicles, get_vehicle,
    create_vehicle, delete_vehicle
)
from utils.states import AddVehicleStates
from keyboards import vehicles_keyboard, vehicle_actions_keyboard, cancel_keyboard, client_main_menu

router = Router()


# ── Show list ──────────────────────────────────────────────────────────────

@router.message(F.text == "🚗 Мои автомобили")
async def my_vehicles(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user:
            await message.answer("Сначала пройдите регистрацию: /start")
            return
        vehicles = await get_user_vehicles(session, user.id)

    if vehicles:
        text = f"🚗 Ваши автомобили ({len(vehicles)}):"
    else:
        text = "У вас пока нет автомобилей."
    await message.answer(text, reply_markup=vehicles_keyboard(vehicles))


@router.callback_query(F.data == "vehicle:list")
async def cb_vehicle_list(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, callback.from_user.id)
        vehicles = await get_user_vehicles(session, user.id) if user else []
    text = f"🚗 Ваши автомобили ({len(vehicles)}):" if vehicles else "У вас пока нет автомобилей."
    await callback.message.edit_text(text, reply_markup=vehicles_keyboard(vehicles))


@router.callback_query(F.data.startswith("vehicle:") & ~F.data.in_({"vehicle:add", "vehicle:list"}))
async def cb_vehicle_detail(callback: CallbackQuery):
    vehicle_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        v = await get_vehicle(session, vehicle_id)
    if not v:
        await callback.answer("Автомобиль не найден.")
        return
    text = (
        f"🚗 <b>{v.brand} {v.model}</b>\n"
        f"Госномер: {v.license_plate or '—'}\n"
        f"VIN: {v.vin or '—'}\n"
        f"Пробег: {v.mileage or '—'} км"
    )
    await callback.message.edit_text(text, parse_mode="HTML",
                                     reply_markup=vehicle_actions_keyboard(v.id))


@router.callback_query(F.data.startswith("vehicle_delete:"))
async def cb_vehicle_delete(callback: CallbackQuery):
    vehicle_id = int(callback.data.split(":")[1])
    async with async_session() as session:
        v = await get_vehicle(session, vehicle_id)
        if v:
            await delete_vehicle(session, v)
    await callback.answer("Автомобиль удалён.")
    async with async_session() as session:
        user = await get_user(session, callback.from_user.id)
        vehicles = await get_user_vehicles(session, user.id) if user else []
    text = f"🚗 Ваши автомобили ({len(vehicles)}):" if vehicles else "У вас пока нет автомобилей."
    await callback.message.edit_text(text, reply_markup=vehicles_keyboard(vehicles))


# ── Add vehicle flow ───────────────────────────────────────────────────────

@router.callback_query(F.data == "vehicle:add")
async def cb_add_vehicle(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AddVehicleStates.brand)
    await callback.message.answer("Введите марку автомобиля (например: Toyota):",
                                  reply_markup=cancel_keyboard())
    await callback.answer()


@router.message(AddVehicleStates.brand)
async def add_brand(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=client_main_menu())
        return
    await state.update_data(brand=message.text.strip())
    await state.set_state(AddVehicleStates.model)
    await message.answer("Введите модель (например: Camry):")


@router.message(AddVehicleStates.model)
async def add_model(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=client_main_menu())
        return
    await state.update_data(model=message.text.strip())
    await state.set_state(AddVehicleStates.license_plate)
    await message.answer("Введите госномер (например: 01A123BC) или пропустите /skip:")


@router.message(AddVehicleStates.license_plate)
async def add_plate(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=client_main_menu())
        return
    plate = None if message.text.startswith("/skip") else message.text.strip()
    await state.update_data(license_plate=plate)
    await state.set_state(AddVehicleStates.vin)
    await message.answer("Введите VIN-номер или пропустите /skip:")


@router.message(AddVehicleStates.vin)
async def add_vin(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=client_main_menu())
        return
    vin = None if message.text.startswith("/skip") else message.text.strip()
    await state.update_data(vin=vin)
    await state.set_state(AddVehicleStates.mileage)
    await message.answer("Введите текущий пробег (км) или пропустите /skip:")


@router.message(AddVehicleStates.mileage)
async def add_mileage(message: Message, state: FSMContext):
    if message.text == "❌ Отмена":
        await state.clear()
        await message.answer("Отменено.", reply_markup=client_main_menu())
        return
    mileage = None
    if not message.text.startswith("/skip"):
        try:
            mileage = int(message.text.strip())
        except ValueError:
            await message.answer("Введите число или /skip:")
            return
    data = await state.get_data()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        v = await create_vehicle(
            session, user.id,
            brand=data["brand"],
            model=data["model"],
            license_plate=data.get("license_plate"),
            vin=data.get("vin"),
            mileage=mileage
        )
    await state.clear()
    await message.answer(
        f"✅ Автомобиль добавлен!\n🚗 {v.brand} {v.model}",
        reply_markup=client_main_menu()
    )
