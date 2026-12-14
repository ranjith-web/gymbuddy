from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.db import get_session
from app.models.profile import MeasurementOut, ProfileIn, ProfileOut, profile_options
from app.models.tables import Measurement, User

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _to_out(user: User, measurement: Measurement | None) -> ProfileOut:
    return ProfileOut.model_validate(
        {
            **user.model_dump(),
            "latest_measurement": MeasurementOut.model_validate(measurement.model_dump()) if measurement else None,
        }
    )


@router.get("/options")
def options() -> dict:
    """Choices for the onboarding form, so the frontend doesn't duplicate the backend's lists."""
    return profile_options()


@router.post("", status_code=201, response_model=ProfileOut)
def create_profile(body: ProfileIn, session: Session = Depends(get_session)) -> ProfileOut:
    user = User(**body.model_dump(exclude={"measurement"}))
    session.add(user)
    session.flush()  # assigns user.id

    measurement = Measurement(user_id=user.id, taken_on=date.today(), **body.measurement.model_dump())
    session.add(measurement)
    session.commit()
    session.refresh(user)
    session.refresh(measurement)
    return _to_out(user, measurement)


@router.get("/{user_id}", response_model=ProfileOut)
def get_profile(user_id: int, session: Session = Depends(get_session)) -> ProfileOut:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, f"No profile with id {user_id}")
    latest = session.exec(
        select(Measurement)
        .where(Measurement.user_id == user_id)
        .order_by(Measurement.taken_on.desc(), Measurement.id.desc())
    ).first()
    return _to_out(user, latest)
