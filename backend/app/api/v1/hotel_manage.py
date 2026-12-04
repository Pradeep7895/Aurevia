"""Hotel partner: manage own property, inventory and listing (role = hotel)."""

import uuid
from typing import Any

from fastapi import APIRouter, File, Form, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentHotel, HotelUser, SessionDep
from app.core.errors import AppError, NotFoundError
from app.models import (
    Addon,
    Amenity,
    BookingRoom,
    CancellationPolicy,
    ChildPolicy,
    FloorBand,
    Hotel,
    HotelDeal,
    HotelDocument,
    HotelPhoto,
    RatePlan,
    Room,
    RoomType,
    SeasonRule,
)
from app.models.enums import HotelStatus, RoomStatus
from app.schemas.common import Message
from app.schemas.hotel import (
    AddonIn,
    AddonOut,
    AmenitiesIn,
    BulkRoomsIn,
    ChildPoliciesIn,
    ChildPolicyOut,
    DealIn,
    DocumentOut,
    FloorBandOut,
    FloorBandsIn,
    HotelManageOut,
    HotelProfileIn,
    LocationIn,
    OnboardingStatus,
    PaymentSettingsIn,
    PhotoOrderIn,
    PhotoOut,
    RatePlanIn,
    RatePlanOut,
    RoomIn,
    RoomOut,
    RoomTypeIn,
    RoomTypeOut,
    RoomUpdate,
    SeasonRuleIn,
    SeasonRuleOut,
)
from app.services import deals as deal_service
from app.services import storage
from app.services.audit import audit
from app.services.geo import hotel_coords, point
from app.services.notifications import notify_admins

router = APIRouter(prefix="/hotel", tags=["hotel: manage"])


async def _owned[M: (RoomType, Room, Addon, SeasonRule, HotelPhoto, HotelDeal)](
    session: AsyncSession, model: type[M], obj_id: uuid.UUID, hotel: Hotel
) -> M:
    obj = await session.get(model, obj_id)
    if obj is None or obj.hotel_id != hotel.id:
        raise NotFoundError(f"{model.__name__} not found")
    return obj


async def hotel_out(session: AsyncSession, hotel: Hotel) -> HotelManageOut:
    await session.refresh(hotel, ["amenities", "photos"])
    out = HotelManageOut.model_validate(hotel)
    coords = (await hotel_coords(session, [hotel.id])).get(hotel.id)
    if coords:
        out.lat, out.lng = coords
    out.photos = [p for p in out.photos if p.room_type_id is None]
    return out


# ------------------------------------------------------------------ profile


@router.get("/profile", response_model=HotelManageOut)
async def get_profile(hotel: CurrentHotel, session: SessionDep) -> HotelManageOut:
    return await hotel_out(session, hotel)


@router.put("/profile", response_model=HotelManageOut)
async def update_profile(
    data: HotelProfileIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> HotelManageOut:
    for field, value in data.model_dump().items():
        setattr(hotel, field, value)
    if data.gstin:
        hotel.gstin = data.gstin.upper()
    audit(session, user.id, "hotel.update_profile", "hotel", hotel.id)
    await session.commit()
    return await hotel_out(session, hotel)


@router.put("/location", response_model=HotelManageOut)
async def set_location(
    data: LocationIn, hotel: CurrentHotel, session: SessionDep
) -> HotelManageOut:
    hotel.location = point(data.lat, data.lng)
    await session.commit()
    return await hotel_out(session, hotel)


@router.put("/amenities", response_model=HotelManageOut)
async def set_amenities(
    data: AmenitiesIn, hotel: CurrentHotel, session: SessionDep
) -> HotelManageOut:
    amenities = (
        await session.scalars(select(Amenity).where(Amenity.id.in_(data.amenity_ids)))
    ).all()
    await session.refresh(hotel, ["amenities"])
    hotel.amenities = list(amenities)
    await session.commit()
    return await hotel_out(session, hotel)


@router.put("/payment-settings", response_model=HotelManageOut)
async def set_payment_settings(
    data: PaymentSettingsIn, hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> HotelManageOut:
    for field, value in data.model_dump().items():
        setattr(hotel, field, value)
    audit(session, user.id, "hotel.payment_settings", "hotel", hotel.id)
    await session.commit()
    return await hotel_out(session, hotel)


# ------------------------------------------------------------------ photos & documents


@router.post("/photos", response_model=PhotoOut, status_code=201)
async def upload_photo(
    hotel: CurrentHotel,
    session: SessionDep,
    file: UploadFile = File(...),
    caption: str | None = Form(default=None),
    room_type_id: uuid.UUID | None = Form(default=None),
) -> HotelPhoto:
    if room_type_id:
        await _owned(session, RoomType, room_type_id, hotel)
    count = await session.scalar(select(func.count()).where(HotelPhoto.hotel_id == hotel.id))
    if (count or 0) >= 60:
        raise AppError("TOO_MANY_PHOTOS", "A property can have at most 60 photos.")
    data = await storage.read_upload(file)
    key = await storage.upload(f"hotels/{hotel.id}", file.content_type or "", data)
    photo = HotelPhoto(
        hotel_id=hotel.id,
        room_type_id=room_type_id,
        url=storage.public_url(key),
        caption=(caption or "")[:200] or None,
        sort_order=int(count or 0),
    )
    session.add(photo)
    await session.commit()
    return photo


@router.put("/photos/order", response_model=Message)
async def reorder_photos(data: PhotoOrderIn, hotel: CurrentHotel, session: SessionDep) -> Message:
    for index, photo_id in enumerate(data.photo_ids):
        photo = await _owned(session, HotelPhoto, photo_id, hotel)
        photo.sort_order = index
    await session.commit()
    return Message(message="Order saved.")


@router.delete("/photos/{photo_id}", response_model=Message)
async def delete_photo(photo_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    photo = await _owned(session, HotelPhoto, photo_id, hotel)
    key = storage.key_from_url(photo.url)
    await session.delete(photo)
    await session.commit()
    if key:
        await storage.remove(key)
    return Message(message="Photo deleted.")


@router.get("/documents", response_model=list[DocumentOut])
async def list_documents(hotel: CurrentHotel, session: SessionDep) -> list[HotelDocument]:
    rows = await session.scalars(
        select(HotelDocument)
        .where(HotelDocument.hotel_id == hotel.id)
        .order_by(HotelDocument.created_at)
    )
    return list(rows)


@router.post("/documents", response_model=DocumentOut, status_code=201)
async def upload_document(
    hotel: CurrentHotel,
    session: SessionDep,
    file: UploadFile = File(...),
    doc_type: str = Form(..., pattern=r"^(gst|licence|id_proof|other)$"),
) -> HotelDocument:
    data = await storage.read_upload(file, private=True)
    key = await storage.upload(f"documents/{hotel.id}", file.content_type or "", data, private=True)
    doc = HotelDocument(
        hotel_id=hotel.id,
        doc_type=doc_type,
        file_url=key,
        file_name=(file.filename or "file")[:200],
    )
    session.add(doc)
    await session.commit()
    return doc


@router.delete("/documents/{doc_id}", response_model=Message)
async def delete_document(doc_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    doc = await session.get(HotelDocument, doc_id)
    if doc is None or doc.hotel_id != hotel.id:
        raise NotFoundError("Document not found")
    if doc.verified:
        raise AppError("DOCUMENT_VERIFIED", "Verified documents can't be removed.")
    await session.delete(doc)
    await session.commit()
    await storage.remove(doc.file_url, private=True)
    return Message(message="Document deleted.")


# ------------------------------------------------------------------ floor bands


@router.get("/floor-bands", response_model=list[FloorBandOut])
async def list_floor_bands(hotel: CurrentHotel, session: SessionDep) -> list[FloorBand]:
    rows = await session.scalars(
        select(FloorBand).where(FloorBand.hotel_id == hotel.id).order_by(FloorBand.min_floor)
    )
    return list(rows)


@router.put("/floor-bands", response_model=list[FloorBandOut])
async def replace_floor_bands(
    data: FloorBandsIn, hotel: CurrentHotel, session: SessionDep
) -> list[FloorBand]:
    await session.execute(delete(FloorBand).where(FloorBand.hotel_id == hotel.id))
    bands = [FloorBand(hotel_id=hotel.id, **b.model_dump()) for b in data.bands]
    session.add_all(bands)
    await session.commit()
    return sorted(bands, key=lambda b: b.min_floor)


# ------------------------------------------------------------------ room types & rate plans


async def _room_type_out(session: AsyncSession, rt: RoomType) -> RoomTypeOut:
    await session.refresh(rt, ["amenities", "rate_plans", "photos"])
    out = RoomTypeOut.model_validate(rt)
    out.room_count = int(
        await session.scalar(select(func.count()).where(Room.room_type_id == rt.id)) or 0
    )
    out.photos = [p for p in out.photos if p.room_type_id == rt.id]
    return out


@router.get("/room-types", response_model=list[RoomTypeOut])
async def list_room_types(hotel: CurrentHotel, session: SessionDep) -> list[RoomTypeOut]:
    rts = (
        await session.scalars(
            select(RoomType).where(RoomType.hotel_id == hotel.id).order_by(RoomType.base_price)
        )
    ).all()
    return [await _room_type_out(session, rt) for rt in rts]


@router.post("/room-types", response_model=RoomTypeOut, status_code=201)
async def create_room_type(
    data: RoomTypeIn, hotel: CurrentHotel, session: SessionDep
) -> RoomTypeOut:
    values = data.model_dump(exclude={"amenity_ids"})
    rt = RoomType(hotel_id=hotel.id, **values)
    rt.amenities = list(
        (await session.scalars(select(Amenity).where(Amenity.id.in_(data.amenity_ids)))).all()
    )
    session.add(rt)
    await session.commit()
    return await _room_type_out(session, rt)


@router.put("/room-types/{rt_id}", response_model=RoomTypeOut)
async def update_room_type(
    rt_id: uuid.UUID, data: RoomTypeIn, hotel: CurrentHotel, session: SessionDep
) -> RoomTypeOut:
    rt = await _owned(session, RoomType, rt_id, hotel)
    for field, value in data.model_dump(exclude={"amenity_ids"}).items():
        setattr(rt, field, value)
    await session.refresh(rt, ["amenities"])
    rt.amenities = list(
        (await session.scalars(select(Amenity).where(Amenity.id.in_(data.amenity_ids)))).all()
    )
    await session.commit()
    return await _room_type_out(session, rt)


@router.delete("/room-types/{rt_id}", response_model=Message)
async def delete_room_type(rt_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    rt = await _owned(session, RoomType, rt_id, hotel)
    used = await session.scalar(select(func.count()).where(BookingRoom.room_type_id == rt.id))
    if used:
        rt.is_active = False
        await session.commit()
        return Message(message="Room type has bookings, so it was deactivated instead.")
    await session.delete(rt)
    await session.commit()
    return Message(message="Room type deleted.")


async def _check_policy(session: AsyncSession, policy_id: uuid.UUID) -> None:
    if await session.get(CancellationPolicy, policy_id) is None:
        raise AppError("INVALID_POLICY", "Unknown cancellation policy.")


@router.post("/room-types/{rt_id}/rate-plans", response_model=RatePlanOut, status_code=201)
async def create_rate_plan(
    rt_id: uuid.UUID, data: RatePlanIn, hotel: CurrentHotel, session: SessionDep
) -> RatePlan:
    await _owned(session, RoomType, rt_id, hotel)
    await _check_policy(session, data.cancellation_policy_id)
    plan = RatePlan(room_type_id=rt_id, **data.model_dump())
    session.add(plan)
    await session.commit()
    await session.refresh(plan, ["cancellation_policy"])
    return plan


async def _owned_plan(session: AsyncSession, plan_id: uuid.UUID, hotel: Hotel) -> RatePlan:
    plan = await session.get(RatePlan, plan_id)
    if plan is None:
        raise NotFoundError("Rate plan not found")
    await _owned(session, RoomType, plan.room_type_id, hotel)
    return plan


@router.put("/rate-plans/{plan_id}", response_model=RatePlanOut)
async def update_rate_plan(
    plan_id: uuid.UUID, data: RatePlanIn, hotel: CurrentHotel, session: SessionDep
) -> RatePlan:
    plan = await _owned_plan(session, plan_id, hotel)
    await _check_policy(session, data.cancellation_policy_id)
    for field, value in data.model_dump().items():
        setattr(plan, field, value)
    await session.commit()
    await session.refresh(plan, ["cancellation_policy"])
    return plan


@router.delete("/rate-plans/{plan_id}", response_model=Message)
async def delete_rate_plan(plan_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    plan = await _owned_plan(session, plan_id, hotel)
    used = await session.scalar(select(func.count()).where(BookingRoom.rate_plan_id == plan.id))
    if used:
        plan.is_active = False
        await session.commit()
        return Message(message="Rate plan has bookings, so it was deactivated instead.")
    await session.delete(plan)
    await session.commit()
    return Message(message="Rate plan deleted.")


# ------------------------------------------------------------------ rooms


@router.get("/rooms", response_model=list[RoomOut])
async def list_rooms(hotel: CurrentHotel, session: SessionDep) -> list[Room]:
    rows = await session.scalars(
        select(Room).where(Room.hotel_id == hotel.id).order_by(Room.floor, Room.room_number)
    )
    return list(rows)


async def _number_taken(session: AsyncSession, hotel: Hotel, number: str) -> bool:
    return bool(
        await session.scalar(
            select(Room.id).where(Room.hotel_id == hotel.id, Room.room_number == number)
        )
    )


@router.post("/rooms", response_model=RoomOut, status_code=201)
async def create_room(data: RoomIn, hotel: CurrentHotel, session: SessionDep) -> Room:
    await _owned(session, RoomType, data.room_type_id, hotel)
    if await _number_taken(session, hotel, data.room_number):
        raise AppError("ROOM_EXISTS", f"Room {data.room_number} already exists.", 409)
    room = Room(hotel_id=hotel.id, **data.model_dump())
    session.add(room)
    await session.commit()
    return room


@router.post("/rooms/bulk", response_model=list[RoomOut], status_code=201)
async def bulk_create_rooms(
    data: BulkRoomsIn, hotel: CurrentHotel, session: SessionDep
) -> list[Room]:
    """e.g. floors 2-5, numbers 1-8 -> rooms 201..208, 301..308, ..."""
    await _owned(session, RoomType, data.room_type_id, hotel)
    existing = set(
        (await session.scalars(select(Room.room_number).where(Room.hotel_id == hotel.id))).all()
    )
    created: list[Room] = []
    for floor in range(data.floor_from, data.floor_to + 1):
        for n in range(data.number_from, data.number_to + 1):
            number = f"{floor}{n:02d}"
            if number in existing:
                continue
            room = Room(
                hotel_id=hotel.id,
                room_type_id=data.room_type_id,
                room_number=number,
                floor=floor,
                view=data.view,
            )
            session.add(room)
            created.append(room)
    await session.commit()
    return created


@router.patch("/rooms/{room_id}", response_model=RoomOut)
async def update_room(
    room_id: uuid.UUID, data: RoomUpdate, hotel: CurrentHotel, session: SessionDep
) -> Room:
    room = await _owned(session, Room, room_id, hotel)
    values = data.model_dump(exclude_unset=True)
    if values.get("room_type_id"):
        await _owned(session, RoomType, values["room_type_id"], hotel)
    for field, value in values.items():
        setattr(room, field, value)
    await session.commit()
    return room


@router.delete("/rooms/{room_id}", response_model=Message)
async def delete_room(room_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    room = await _owned(session, Room, room_id, hotel)
    used = await session.scalar(select(func.count()).where(BookingRoom.room_id == room.id))
    if used:
        room.status = RoomStatus.BLOCKED
        await session.commit()
        return Message(message="Room has bookings, so it was blocked instead.")
    await session.delete(room)
    await session.commit()
    return Message(message="Room deleted.")


# ------------------------------------------------------------------ add-ons, child policy, seasons


@router.get("/addons", response_model=list[AddonOut])
async def list_addons(hotel: CurrentHotel, session: SessionDep) -> list[Addon]:
    return list(await session.scalars(select(Addon).where(Addon.hotel_id == hotel.id)))


@router.post("/addons", response_model=AddonOut, status_code=201)
async def create_addon(data: AddonIn, hotel: CurrentHotel, session: SessionDep) -> Addon:
    addon = Addon(hotel_id=hotel.id, **data.model_dump())
    session.add(addon)
    await session.commit()
    return addon


@router.put("/addons/{addon_id}", response_model=AddonOut)
async def update_addon(
    addon_id: uuid.UUID, data: AddonIn, hotel: CurrentHotel, session: SessionDep
) -> Addon:
    addon = await _owned(session, Addon, addon_id, hotel)
    for field, value in data.model_dump().items():
        setattr(addon, field, value)
    await session.commit()
    return addon


@router.delete("/addons/{addon_id}", response_model=Message)
async def delete_addon(addon_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    addon = await _owned(session, Addon, addon_id, hotel)
    addon.is_active = False  # keep for past bookings
    await session.commit()
    return Message(message="Add-on removed.")


@router.get("/child-policies", response_model=list[ChildPolicyOut])
async def list_child_policies(hotel: CurrentHotel, session: SessionDep) -> list[ChildPolicy]:
    rows = await session.scalars(
        select(ChildPolicy).where(ChildPolicy.hotel_id == hotel.id).order_by(ChildPolicy.age_from)
    )
    return list(rows)


@router.put("/child-policies", response_model=list[ChildPolicyOut])
async def replace_child_policies(
    data: ChildPoliciesIn, hotel: CurrentHotel, session: SessionDep
) -> list[ChildPolicy]:
    await session.execute(delete(ChildPolicy).where(ChildPolicy.hotel_id == hotel.id))
    rules = [ChildPolicy(hotel_id=hotel.id, **r.model_dump()) for r in data.rules]
    session.add_all(rules)
    await session.commit()
    return sorted(rules, key=lambda r: r.age_from)


@router.get("/season-rules", response_model=list[SeasonRuleOut])
async def list_seasons(hotel: CurrentHotel, session: SessionDep) -> list[SeasonRule]:
    rows = await session.scalars(
        select(SeasonRule).where(SeasonRule.hotel_id == hotel.id).order_by(SeasonRule.start_date)
    )
    return list(rows)


@router.post("/season-rules", response_model=SeasonRuleOut, status_code=201)
async def create_season(data: SeasonRuleIn, hotel: CurrentHotel, session: SessionDep) -> SeasonRule:
    rule = SeasonRule(hotel_id=hotel.id, **data.model_dump())
    session.add(rule)
    await session.commit()
    return rule


@router.delete("/season-rules/{rule_id}", response_model=Message)
async def delete_season(rule_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    rule = await _owned(session, SeasonRule, rule_id, hotel)
    await session.delete(rule)
    await session.commit()
    return Message(message="Season removed.")


# ------------------------------------------------------------------ onboarding / approval


async def onboarding_checklist(session: AsyncSession, hotel: Hotel) -> dict[str, bool]:
    async def count(stmt: Any) -> int:
        return int(await session.scalar(stmt) or 0)

    hid = hotel.id
    photos = await count(
        select(func.count()).where(HotelPhoto.hotel_id == hid, HotelPhoto.room_type_id.is_(None))
    )
    room_types = await count(
        select(func.count()).where(RoomType.hotel_id == hid, RoomType.is_active.is_(True))
    )
    rooms = await count(select(func.count()).where(Room.hotel_id == hid))
    plans = await count(
        select(func.count())
        .select_from(RatePlan)
        .join(RoomType, RoomType.id == RatePlan.room_type_id)
        .where(RoomType.hotel_id == hid, RatePlan.is_active.is_(True))
    )
    bands = await count(select(func.count()).where(FloorBand.hotel_id == hid))
    docs = await count(select(func.count()).where(HotelDocument.hotel_id == hid))
    return {
        "profile": bool(hotel.description and len(hotel.description) >= 30 and hotel.address_line),
        "location": hotel.location is not None,
        "photos": photos >= 3,
        "floor_bands": bands >= 1,
        "room_types": room_types >= 1,
        "rooms": rooms >= 1,
        "rate_plans": plans >= 1,
        "documents": docs >= 1,
    }


@router.get("/onboarding", response_model=OnboardingStatus)
async def onboarding_status(hotel: CurrentHotel, session: SessionDep) -> OnboardingStatus:
    checklist = await onboarding_checklist(session, hotel)
    return OnboardingStatus(
        status=hotel.status,
        checklist=checklist,
        can_submit=all(checklist.values())
        and hotel.status in (HotelStatus.DRAFT, HotelStatus.REJECTED),
        rejection_reason=hotel.rejection_reason,
    )


@router.post("/submit-for-approval", response_model=OnboardingStatus)
async def submit_for_approval(
    hotel: CurrentHotel, session: SessionDep, user: HotelUser
) -> OnboardingStatus:
    if hotel.status not in (HotelStatus.DRAFT, HotelStatus.REJECTED):
        raise AppError("INVALID_STATUS", "This listing has already been submitted.", 409)
    checklist = await onboarding_checklist(session, hotel)
    missing = [k for k, ok in checklist.items() if not ok]
    if missing:
        raise AppError(
            "ONBOARDING_INCOMPLETE",
            "Please complete every onboarding step first.",
            details={"missing": missing},
        )
    hotel.status = HotelStatus.PENDING
    hotel.rejection_reason = None
    audit(session, user.id, "hotel.submit", "hotel", hotel.id)
    await notify_admins(
        session,
        "hotel_submitted",
        f"{hotel.name} submitted for approval",
        data={"hotel_id": str(hotel.id)},
    )
    await session.commit()
    return await onboarding_status(hotel, session)


# ------------------------------------------------------------------ deals


@router.get("/deals")
async def list_deals(hotel: CurrentHotel, session: SessionDep) -> list[dict[str, Any]]:
    rows = await session.scalars(
        select(HotelDeal)
        .where(HotelDeal.hotel_id == hotel.id)
        .order_by(HotelDeal.is_active.desc(), HotelDeal.created_at.desc())
    )
    return [deal_service.deal_out(d) for d in rows]


@router.post("/deals", status_code=201)
async def create_deal(data: DealIn, hotel: CurrentHotel, session: SessionDep) -> dict[str, Any]:
    deal = HotelDeal(hotel_id=hotel.id, **data.model_dump())
    session.add(deal)
    await session.commit()
    return deal_service.deal_out(deal)


@router.delete("/deals/{deal_id}", response_model=Message)
async def end_deal(deal_id: uuid.UUID, hotel: CurrentHotel, session: SessionDep) -> Message:
    deal = await _owned(session, HotelDeal, deal_id, hotel)
    deal.is_active = False  # kept for the bookings that used it
    await session.commit()
    return Message(message="Deal ended.")
