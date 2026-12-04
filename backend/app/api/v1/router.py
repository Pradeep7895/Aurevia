from fastapi import APIRouter

from app.api.v1 import (
    admin,
    admin_hotels,
    auth,
    bookings,
    chat,
    health,
    hotel_manage,
    hotel_ops,
    hotels,
    internal,
    me_extras,
    payments,
    questions,
    reference,
    reviews,
)

api_router = APIRouter()
for module in (
    health,
    auth,
    reference,
    hotels,
    reviews,
    questions,
    bookings,
    payments,
    me_extras,
    hotel_manage,
    hotel_ops,
    admin_hotels,
    admin,
    chat,
    internal,
):
    api_router.include_router(module.router)
