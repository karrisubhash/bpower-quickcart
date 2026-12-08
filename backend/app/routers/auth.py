from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import User, Vendor
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut, VendorRegisterIn
from ..security import create_access_token, get_current_user, hash_password, verify_password
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _token_for(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user), user=user_out(user))


def _ensure_email_free(db: Session, email: str) -> None:
    if db.scalars(select(User).where(User.email == email.lower())).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register_customer(body: RegisterIn, db: Session = Depends(get_db)):
    """Public sign-up. Always creates a *customer* -- the role can never be chosen by the caller."""
    _ensure_email_free(db, body.email)
    user = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role="customer")
    db.add(user)
    db.commit()
    return _token_for(user)


@router.post("/register-vendor", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register_vendor(body: VendorRegisterIn, db: Session = Depends(get_db)):
    """Vendor sign-up. The shop starts as 'pending' and cannot sell until an admin approves it."""
    _ensure_email_free(db, body.email)
    user = User(email=body.email.lower(), full_name=body.full_name, password_hash=hash_password(body.password), role="vendor")
    user.vendor = Vendor(
        shop_name=body.shop_name.strip(),
        description=body.description.strip(),
        status="pending",
        commission_rate=settings.default_commission_rate,
    )
    db.add(user)
    db.commit()
    return _token_for(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.email == body.email.lower())).first()
    # Same error for "no such user" and "wrong password" so emails can't be probed.
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return _token_for(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)
