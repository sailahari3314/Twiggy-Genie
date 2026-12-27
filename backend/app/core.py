from __future__ import annotations
import os, math, uuid, secrets
from datetime import datetime, timedelta, timezone
from typing import Any
import jwt
import hashlib, hmac, base64
from sqlalchemy import create_engine, String, Float, Integer, Boolean, DateTime, ForeignKey, Text, JSON, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker, Session

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./twiggy.db')

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
JWT_SECRET = os.getenv('JWT_SECRET', 'dev-only-change-me-before-deploying')
JWT_ALGORITHM = 'HS256'
TOKEN_TTL_HOURS = int(os.getenv('TOKEN_TTL_HOURS', '720'))
def hash_password(password:str)->str:
    salt=secrets.token_bytes(16); digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,310000)
    return 'pbkdf2_sha256$310000$'+base64.urlsafe_b64encode(salt).decode()+'$'+base64.urlsafe_b64encode(digest).decode()
def verify_password(password:str,encoded:str)->bool:
    try:
        _,rounds,salt_b64,digest_b64=encoded.split('$'); salt=base64.urlsafe_b64decode(salt_b64); expected=base64.urlsafe_b64decode(digest_b64)
        actual=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,int(rounds)); return hmac.compare_digest(actual,expected)
    except Exception: return False

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__='users'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    email: Mapped[str|None]=mapped_column(String(320), unique=True, nullable=True)
    password_hash: Mapped[str|None]=mapped_column(String(255), nullable=True)
    diet: Mapped[str]=mapped_column(String(20), default='nonveg')
    allergens: Mapped[list]=mapped_column(JSON, default=list)
    city: Mapped[str]=mapped_column(String(80))
    address: Mapped[str|None]=mapped_column(Text, nullable=True)
    latitude: Mapped[float|None]=mapped_column(Float, nullable=True)
    longitude: Mapped[float|None]=mapped_column(Float, nullable=True)
    default_budget: Mapped[int]=mapped_column(Integer, default=500)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda:datetime.now(timezone.utc))

class HighValueApproval(Base):
    __tablename__ = 'high_value_approvals'

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    confirmation_id: Mapped[str] = mapped_column(
        ForeignKey('order_confirmations.id'), unique=True, index=True
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey('users.id'), index=True
    )
    approved_amount: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

class Restaurant(Base):
    __tablename__='restaurants'
    id: Mapped[str]=mapped_column(String(10), primary_key=True)
    name: Mapped[str]=mapped_column(String(160))
    city: Mapped[str]=mapped_column(String(80), index=True)
    cuisine: Mapped[str]=mapped_column(String(80), index=True)
    description: Mapped[str]=mapped_column(Text)
    lat: Mapped[float]=mapped_column(Float)
    lng: Mapped[float]=mapped_column(Float)
    rating: Mapped[float]=mapped_column(Float)
    open_hours: Mapped[str]=mapped_column(String(30))
    is_open: Mapped[bool]=mapped_column(Boolean)
    price_band: Mapped[int]=mapped_column(Integer)

class Dish(Base):
    __tablename__='dishes'
    id: Mapped[str]=mapped_column(String(10), primary_key=True)
    restaurant_id: Mapped[str]=mapped_column(ForeignKey('restaurants.id'), index=True)
    name: Mapped[str]=mapped_column(String(160), index=True)
    veg_type: Mapped[str]=mapped_column(String(20))
    jain_friendly: Mapped[bool]=mapped_column(Boolean)
    spice_level: Mapped[int]=mapped_column(Integer)
    allergens: Mapped[list]=mapped_column(JSON, default=list)
    price: Mapped[int]=mapped_column(Integer)
    prep_minutes: Mapped[int]=mapped_column(Integer)
    rating: Mapped[float]=mapped_column(Float)

class Cart(Base):
    __tablename__='carts'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    user_id: Mapped[str]=mapped_column(ForeignKey('users.id'), index=True)
    updated_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda:datetime.now(timezone.utc))

class CartItem(Base):
    __tablename__='cart_items'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    cart_id: Mapped[str]=mapped_column(ForeignKey('carts.id', ondelete='CASCADE'), index=True)
    dish_id: Mapped[str]=mapped_column(ForeignKey('dishes.id'))
    quantity: Mapped[int]=mapped_column(Integer)

class Order(Base):
    __tablename__='orders'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    user_id: Mapped[str]=mapped_column(ForeignKey('users.id'), index=True)
    restaurant_id: Mapped[str]=mapped_column(ForeignKey('restaurants.id'))
    status: Mapped[str]=mapped_column(String(30), default='PLACED')
    total: Mapped[int]=mapped_column(Integer)
    delivery_eta_minutes: Mapped[int]=mapped_column(Integer)
    created_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda:datetime.now(timezone.utc))

class OrderItem(Base):
    __tablename__='order_items'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    order_id: Mapped[str]=mapped_column(ForeignKey('orders.id', ondelete='CASCADE'), index=True)
    dish_id: Mapped[str]=mapped_column(ForeignKey('dishes.id'))
    quantity: Mapped[int]=mapped_column(Integer)
    unit_price: Mapped[int]=mapped_column(Integer)

class Confirmation(Base):
    __tablename__='order_confirmations'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    user_id: Mapped[str]=mapped_column(ForeignKey('users.id'), index=True)
    cart_id: Mapped[str]=mapped_column(ForeignKey('carts.id'))
    cart_fingerprint: Mapped[str]=mapped_column(String(64))
    expires_at: Mapped[datetime]=mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime|None]=mapped_column(DateTime(timezone=True), nullable=True)
class CancellationConfirmation(Base):
    __tablename__ = 'cancellation_confirmations'

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey('users.id'), index=True
    )
    order_id: Mapped[str] = mapped_column(
        ForeignKey('orders.id'), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

class StatusHistory(Base):
    __tablename__='order_status_history'
    id: Mapped[str]=mapped_column(String(36), primary_key=True, default=lambda:str(uuid.uuid4()))
    order_id: Mapped[str]=mapped_column(ForeignKey('orders.id', ondelete='CASCADE'), index=True)
    status: Mapped[str]=mapped_column(String(30))
    changed_at: Mapped[datetime]=mapped_column(DateTime(timezone=True), default=lambda:datetime.now(timezone.utc))

connect_args={'check_same_thread':False} if DATABASE_URL.startswith('sqlite') else {}
engine=create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal=sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

def now(): return datetime.now(timezone.utc)
def create_access_token(user_id:str)->str:
    return jwt.encode({'sub':user_id,'iat':now(),'exp':now()+timedelta(hours=TOKEN_TTL_HOURS)}, JWT_SECRET, algorithm=JWT_ALGORITHM)
def decode_token(token:str)->str:
    try: return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])['sub']
    except Exception as e: raise ValueError('Invalid or expired bearer token') from e

def haversine_km(lat1,lon1,lat2,lon2):
    r=6371; p1=math.radians(lat1); p2=math.radians(lat2); dp=math.radians(lat2-lat1); dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(a))

CITY_COORDS={
 'Bengaluru':(12.9716,77.5946),'Mumbai':(19.0760,72.8777),'Delhi':(28.6139,77.2090),
 'Hyderabad':(17.3850,78.4867),'Chennai':(13.0827,80.2707),'Pune':(18.5204,73.8567)
}
def restaurant_open_now(r:Restaurant, at:datetime|None=None)->bool:
    if not r.is_open: return False
    at=at or now(); local=at.astimezone(timezone(timedelta(hours=5,minutes=30)))
    try:
        start_s,end_s=r.open_hours.split('-'); sh,sm=map(int,start_s.split(':')); eh,em=map(int,end_s.split(':'))
        cur=local.hour*60+local.minute; start=sh*60+sm; end=eh*60+em
        return (start<=cur<end) if start<end else (cur>=start or cur<end)
    except Exception: return False

def get_or_create_cart(db:Session,user_id:str)->Cart:
    cart=db.scalar(select(Cart).where(Cart.user_id==user_id))
    if not cart: cart=Cart(user_id=user_id); db.add(cart); db.flush()
    return cart

def normalize_allergen(value:str)->str:
    key=str(value).strip().lower().replace('-', '_').replace(' ', '_')
    aliases={'peanuts':'peanut','tree_nuts':'tree_nut','eggs':'egg','shell_fish':'shellfish','soya':'soy'}
    return aliases.get(key,key)


def validate_dish(user: User, d: Dish) -> list[str]:
    errors = []

    if user.diet == 'veg' and d.veg_type != 'veg':
        errors.append('diet_mismatch')

    elif user.diet == 'eggetarian' and d.veg_type == 'nonveg':
        errors.append('diet_mismatch')

    elif user.diet == 'jain' and not d.jain_friendly:
        errors.append('not_jain_friendly')

    user_allergens = {
        normalize_allergen(x)
        for x in (user.allergens or [])
    }

    dish_allergens = {
        normalize_allergen(x)
        for x in (d.allergens or [])
    }

    if user_allergens:
        if not dish_allergens:
            errors.append('allergen_information_unknown')
        else:
            overlap = user_allergens & dish_allergens

            if overlap:
                errors.append(
                    'allergen_match:' + ','.join(sorted(overlap))
                )

    return errors


def cart_snapshot(db:Session,cart:Cart):
    rows=db.execute(select(CartItem,Dish,Restaurant).join(Dish,CartItem.dish_id==Dish.id).join(Restaurant,Dish.restaurant_id==Restaurant.id).where(CartItem.cart_id==cart.id)).all()
    items=[]; total=0; restaurant_ids=set(); eta=0
    for ci,d,r in rows:
        line=d.price*ci.quantity; total+=line; restaurant_ids.add(r.id)
        items.append({'dish_id':d.id,'name':d.name,'restaurant_id':r.id,'restaurant':r.name,'quantity':ci.quantity,'unit_price':d.price,'line_total':line,'allergens':d.allergens,'veg_type':d.veg_type})
        eta=max(eta,d.prep_minutes)
    return {'cart_id':cart.id,'items':items,'total':total,'restaurant_ids':sorted(restaurant_ids),'item_count':sum(x['quantity'] for x in items),'prep_eta_minutes':eta}

def cart_fingerprint(snapshot:dict)->str:
    import hashlib,json
    canonical=[(x['dish_id'],x['quantity']) for x in sorted(snapshot['items'],key=lambda x:x['dish_id'])]
    return hashlib.sha256(json.dumps(canonical,separators=(',',':')).encode()).hexdigest()
