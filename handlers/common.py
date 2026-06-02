from aiogram import Router, F
from aiogram.types import Message, Contact
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext

from models import async_session
from utils.db_helpers import get_user, create_user, update_user_phone
from utils.states import RegistrationStates
from keyboards import client_main_menu, staff_main_menu, request_phone_keyboard

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if not user:
            await create_user(
                session,
                telegram_id=message.from_user.id,
                full_name=message.from_user.full_name,
                username=message.from_user.username
            )
            await message.answer(
                "👋 Добро пожаловать в автосервис!\n\n"
                "Для регистрации отправьте ваш номер телефона:",
                reply_markup=request_phone_keyboard()
            )
            await state.set_state(RegistrationStates.waiting_phone)
        else:
            if user.is_staff:
                await message.answer("👨‍🔧 Панель сотрудника:", reply_markup=staff_main_menu())
            else:
                await message.answer(
                    f"👋 С возвращением, {user.full_name}!",
                    reply_markup=client_main_menu()
                )


@router.message(RegistrationStates.waiting_phone, F.contact)
async def handle_contact(message: Message, state: FSMContext):
    contact: Contact = message.contact
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if user:
            await update_user_phone(session, user, contact.phone_number)
        menu = staff_main_menu() if (user and user.is_staff) else client_main_menu()
    await state.clear()
    await message.answer(
        f"✅ Регистрация завершена!\nТелефон: {contact.phone_number}",
        reply_markup=menu
    )


@router.message(RegistrationStates.waiting_phone, F.text)
async def handle_phone_text(message: Message, state: FSMContext):
    """Accept manual phone input as fallback."""
    phone = message.text.strip()
    async with async_session() as session:
        user = await get_user(session, message.from_user.id)
        if user:
            await update_user_phone(session, user, phone)
        menu = staff_main_menu() if (user and user.is_staff) else client_main_menu()
    await state.clear()
    await message.answer(
        f"✅ Регистрация завершена!\nТелефон: {phone}",
        reply_markup=menu
    )
