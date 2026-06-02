from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from models import User, Vehicle, Service, WorkOrder, Estimate, Photo, OrderStatus


# ── Users ──────────────────────────────────────────────────────────────────

async def get_user(session: AsyncSession, telegram_id: int) -> User | None:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return result.scalar_one_or_none()


async def create_user(session: AsyncSession, telegram_id: int, full_name: str,
                      username: str | None, phone: str | None = None) -> User:
    user = User(telegram_id=telegram_id, full_name=full_name,
                username=username, phone=phone)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


async def update_user_phone(session: AsyncSession, user: User, phone: str):
    user.phone = phone
    await session.commit()


# ── Vehicles ───────────────────────────────────────────────────────────────

async def get_user_vehicles(session: AsyncSession, user_id: int) -> list[Vehicle]:
    result = await session.execute(select(Vehicle).where(Vehicle.user_id == user_id))
    return result.scalars().all()


async def get_vehicle(session: AsyncSession, vehicle_id: int) -> Vehicle | None:
    result = await session.execute(select(Vehicle).where(Vehicle.id == vehicle_id))
    return result.scalar_one_or_none()


async def create_vehicle(session: AsyncSession, user_id: int, brand: str, model: str,
                         license_plate: str, vin: str, mileage: int) -> Vehicle:
    v = Vehicle(user_id=user_id, brand=brand, model=model,
                license_plate=license_plate, vin=vin, mileage=mileage)
    session.add(v)
    await session.commit()
    await session.refresh(v)
    return v


async def delete_vehicle(session: AsyncSession, vehicle: Vehicle):
    await session.delete(vehicle)
    await session.commit()


# ── Services ───────────────────────────────────────────────────────────────

async def get_services(session: AsyncSession) -> list[Service]:
    result = await session.execute(select(Service))
    return result.scalars().all()


async def get_service(session: AsyncSession, service_id: int) -> Service | None:
    result = await session.execute(select(Service).where(Service.id == service_id))
    return result.scalar_one_or_none()


async def seed_services(session: AsyncSession):
    result = await session.execute(select(Service))
    if result.scalars().first():
        return
    defaults = [
        Service(name="Замена масла", description="Замена моторного масла и фильтра"),
        Service(name="Диагностика двигателя", description="Компьютерная диагностика"),
        Service(name="Замена тормозных колодок", description="Передние/задние"),
        Service(name="Шиномонтаж", description="Замена и балансировка колёс"),
        Service(name="ТО (техническое обслуживание)", description="Плановое обслуживание"),
        Service(name="Кузовной ремонт", description="Рихтовка, покраска"),
        Service(name="Электрика", description="Диагностика и ремонт электрики"),
        Service(name="Другое", description="Прочие работы"),
    ]
    session.add_all(defaults)
    await session.commit()


# ── Work Orders ────────────────────────────────────────────────────────────

async def create_work_order(session: AsyncSession, user_id: int, vehicle_id: int,
                            service_id: int, comment: str) -> WorkOrder:
    from sqlalchemy.orm import selectinload
    order = WorkOrder(user_id=user_id, vehicle_id=vehicle_id,
                      service_id=service_id, comment=comment,
                      status=OrderStatus.SCHEDULED.value)
    session.add(order)
    await session.commit()
    # reload with relations
    result = await session.execute(
        select(WorkOrder)
        .options(selectinload(WorkOrder.vehicle), selectinload(WorkOrder.service))
        .where(WorkOrder.id == order.id)
    )
    return result.scalar_one()


async def get_user_orders(session: AsyncSession, user_id: int,
                          active_only: bool = False) -> list[WorkOrder]:
    from sqlalchemy.orm import selectinload
    q = select(WorkOrder).options(
        selectinload(WorkOrder.vehicle),
        selectinload(WorkOrder.service),
        selectinload(WorkOrder.estimate)
    ).where(WorkOrder.user_id == user_id).order_by(WorkOrder.created_at.desc())
    if active_only:
        q = q.where(WorkOrder.status.notin_(
            [OrderStatus.COMPLETED.value, OrderStatus.CANCELLED.value]
        ))
    result = await session.execute(q)
    return result.scalars().all()


async def get_all_orders(session: AsyncSession, active_only: bool = False) -> list[WorkOrder]:
    from sqlalchemy.orm import selectinload
    q = select(WorkOrder).options(
        selectinload(WorkOrder.vehicle),
        selectinload(WorkOrder.service),
        selectinload(WorkOrder.user),
        selectinload(WorkOrder.estimate)
    ).order_by(WorkOrder.created_at.desc())
    if active_only:
        q = q.where(WorkOrder.status.notin_(
            [OrderStatus.COMPLETED.value, OrderStatus.CANCELLED.value]
        ))
    result = await session.execute(q)
    return result.scalars().all()


async def get_order(session: AsyncSession, order_id: int) -> WorkOrder | None:
    from sqlalchemy.orm import selectinload
    result = await session.execute(
        select(WorkOrder).options(
            selectinload(WorkOrder.vehicle),
            selectinload(WorkOrder.service),
            selectinload(WorkOrder.user),
            selectinload(WorkOrder.estimate),
            selectinload(WorkOrder.photos)
        ).where(WorkOrder.id == order_id)
    )
    return result.scalar_one_or_none()


async def update_order_status(session: AsyncSession, order: WorkOrder, status: str):
    order.status = status
    await session.commit()


# ── Estimates ──────────────────────────────────────────────────────────────

async def create_estimate(session: AsyncSession, work_order_id: int,
                          labor_cost: float, parts_cost: float, comment: str) -> Estimate:
    est = Estimate(
        work_order_id=work_order_id,
        labor_cost=labor_cost,
        parts_cost=parts_cost,
        total_cost=labor_cost + parts_cost,
        comment=comment,
        approved=None
    )
    session.add(est)
    await session.commit()
    await session.refresh(est)
    return est


async def approve_estimate(session: AsyncSession, order_id: int, approved: bool):
    result = await session.execute(
        select(Estimate).where(Estimate.work_order_id == order_id)
    )
    est = result.scalar_one_or_none()
    if est:
        est.approved = approved
        await session.commit()


# ── Photos ─────────────────────────────────────────────────────────────────

async def add_photo(session: AsyncSession, work_order_id: int,
                    telegram_file_id: str, stage: str) -> Photo:
    photo = Photo(work_order_id=work_order_id,
                  telegram_file_id=telegram_file_id, stage=stage)
    session.add(photo)
    await session.commit()
    await session.refresh(photo)
    return photo
