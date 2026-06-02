from aiogram.fsm.state import State, StatesGroup


class RegistrationStates(StatesGroup):
    waiting_phone = State()


class AddVehicleStates(StatesGroup):
    brand = State()
    model = State()
    license_plate = State()
    vin = State()
    mileage = State()


class CreateOrderStates(StatesGroup):
    select_vehicle = State()
    select_service = State()
    comment = State()
    confirm = State()


class EstimateStates(StatesGroup):
    labor_cost = State()
    parts_cost = State()
    comment = State()


class PhotoStates(StatesGroup):
    select_stage = State()
    waiting_photo = State()
