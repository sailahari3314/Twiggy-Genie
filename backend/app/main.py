from __future__ import annotations
import os, json, asyncio, secrets
from datetime import timedelta, timezone
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, or_
from .core import *
from .schemas import *
from .auth import current_user, get_db

app=FastAPI(title='Twiggy Commerce API', version='1.0.0', description='Secure food commerce API and MCP backing service')
app.add_middleware(CORSMiddleware, allow_origins=os.getenv('CORS_ORIGINS','http://localhost:3000').split(','), allow_credentials=True, allow_methods=['*'], allow_headers=['*'])

@app.on_event('startup')
def startup():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(Restaurant.id).limit(1)): return
        data_dir=os.getenv('DATA_DIR', '../../data')
        root=os.path.abspath(os.path.join(os.path.dirname(__file__),data_dir))
        with open(os.path.join(root,'restaurants.json'),encoding='utf-8') as f: restaurants=json.load(f)
        with open(os.path.join(root,'dishes.json'),encoding='utf-8') as f: dishes=json.load(f)
        for x in restaurants: db.add(Restaurant(**x))
        for x in dishes:
            x['allergens']=x.get('allergens') or []
            db.add(Dish(**x))
        db.commit()

@app.get('/health')
def health(): return {'ok':True,'service':'twiggy-commerce-api'}

def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()

def current_user(authorization: str|None=Header(default=None), db:Session=Depends(get_db))->User:
    if not authorization or not authorization.lower().startswith('bearer '): raise HTTPException(401,'Bearer token required')
    try: uid=decode_token(authorization.split(' ',1)[1])
    except ValueError as e: raise HTTPException(401,str(e))
    user=db.get(User,uid)
    if not user: raise HTTPException(401,'Unknown user')
    return user

def issue_user(db:Session, user:User):
    db.add(user); db.commit(); db.refresh(user)
    return {'token':create_access_token(user.id),'user':profile_out(user)}
def profile_out(u):
    return {'id':u.id,'email':u.email,'diet':u.diet,'allergens':u.allergens,'city':u.city,'address':u.address,'default_budget':u.default_budget}

@app.post('/api/eval/token')
def eval_token(body:EvalTokenRequest, db:Session=Depends(get_db)):
    # Deterministic city-centre coordinates make test ETA reproducible; not a real delivery address.
    coords=CITY_COORDS.get(body.city)
    if not coords: raise HTTPException(422,'City must be one of: '+', '.join(CITY_COORDS))
    u=User(diet=body.diet,allergens=body.allergens,city=body.city,latitude=coords[0],longitude=coords[1],default_budget=body.budget)
    result=issue_user(db,u)
    return {'token':result['token']}

@app.post('/api/auth/signup')
def signup(body:SignupRequest,db:Session=Depends(get_db)):
    if db.scalar(select(User).where(User.email==body.email.lower())): raise HTTPException(409,'Email already registered')
    u=User(email=body.email.lower(),password_hash=hash_password(body.password),city=body.city,diet=body.diet,allergens=body.allergens,address=body.address,latitude=body.latitude,longitude=body.longitude,default_budget=body.default_budget)
    return issue_user(db,u)
@app.post('/api/auth/login')
def login(body:LoginRequest,db:Session=Depends(get_db)):
    u=db.scalar(select(User).where(User.email==body.email.lower()))
    if not u or not u.password_hash or not verify_password(body.password,u.password_hash): raise HTTPException(401,'Invalid email or password')
    return {'token':create_access_token(u.id),'user':profile_out(u)}
@app.get('/api/profile')
def get_profile(u:User=Depends(current_user)): return profile_out(u)
@app.patch('/api/profile')
def update_profile(body:ProfileUpdate,u:User=Depends(current_user),db:Session=Depends(get_db)):
    for k,v in body.model_dump(exclude_unset=True).items(): setattr(u,k,v)
    db.commit(); db.refresh(u); return profile_out(u)

@app.get('/api/restaurants')
def search_restaurants(city:Optional[str]=None,cuisine:Optional[str]=None,vegetarian:bool=False,max_price_band:Optional[int]=None,min_rating:float=0,open_only:bool=True,limit:int=30,db:Session=Depends(get_db),u:User=Depends(current_user)):
    city=city or u.city
    q=select(Restaurant).where(Restaurant.city.ilike(city))
    if cuisine: q=q.where(Restaurant.cuisine.ilike(f'%{cuisine}%'))
    if max_price_band is not None: q=q.where(Restaurant.price_band<=max_price_band)
    if min_rating: q=q.where(Restaurant.rating>=min_rating)
    rows=db.scalars(q.order_by(Restaurant.rating.desc()).limit(min(max(limit,1),100))).all()
    out=[]
    for r in rows:
        if open_only and not restaurant_open_now(r): continue
        if vegetarian and not db.scalar(select(Dish.id).where(Dish.restaurant_id==r.id,Dish.veg_type=='veg').limit(1)): continue
        out.append({'id':r.id,'name':r.name,'city':r.city,'cuisine':r.cuisine,'rating':r.rating,'price_band':r.price_band,'open_hours':r.open_hours,'is_open':r.is_open})
    return {'restaurants':out,'count':len(out)}
@app.get('/api/restaurants/{restaurant_id}/menu')
def get_menu(restaurant_id:str,db:Session=Depends(get_db),u:User=Depends(current_user)):
    r=db.get(Restaurant,restaurant_id)
    if not r: raise HTTPException(404,'Restaurant not found')
    dishes=db.scalars(select(Dish).where(Dish.restaurant_id==restaurant_id).order_by(Dish.price)).all()
    return {'restaurant':{'id':r.id,'name':r.name,'city':r.city,'cuisine':r.cuisine,'rating':r.rating,'is_open':r.is_open,'accepting_orders':restaurant_open_now(r)},'dishes':[{'id':d.id,'name':d.name,'veg_type':d.veg_type,'jain_friendly':d.jain_friendly,'spice_level':d.spice_level,'allergens':d.allergens,'price':d.price,'prep_minutes':d.prep_minutes,'rating':d.rating,'eligible':not validate_dish(u,d),'policy_flags':validate_dish(u,d)} for d in dishes]}

@app.post('/api/cart/items')
def add_to_cart(body:AddCartRequest,db:Session=Depends(get_db),u:User=Depends(current_user)):
    d=db.get(Dish,body.dish_id)
    if not d: raise HTTPException(404,'Dish not found')
    r=db.get(Restaurant,d.restaurant_id)
    if not restaurant_open_now(r): raise HTTPException(409,'Restaurant is closed and cannot accept orders')
    violations=validate_dish(u,d)
    if violations: raise HTTPException(422,{'message':'Dish violates your saved food constraints','violations':violations})
    cart=get_or_create_cart(db,u.id); snap=cart_snapshot(db,cart)
    existing_restaurants=set(snap['restaurant_ids'])
    if existing_restaurants and d.restaurant_id not in existing_restaurants: raise HTTPException(409,'A cart can contain dishes from only one restaurant. Clear the cart before switching restaurants.')
    ci=db.scalar(select(CartItem).where(CartItem.cart_id==cart.id,CartItem.dish_id==d.id))
    if ci: ci.quantity+=body.quantity
    else: db.add(CartItem(cart_id=cart.id,dish_id=d.id,quantity=body.quantity))
    cart.updated_at=now(); db.commit()
    return cart_snapshot(db,cart)
@app.get('/api/cart')
def view_cart(db:Session=Depends(get_db),u:User=Depends(current_user)):
    cart=get_or_create_cart(db,u.id); db.commit(); return cart_snapshot(db,cart)
@app.delete('/api/cart')
def clear_cart(db:Session=Depends(get_db),u:User=Depends(current_user)):
    cart=get_or_create_cart(db,u.id)
    for ci in db.scalars(select(CartItem).where(CartItem.cart_id==cart.id)).all(): db.delete(ci)
    db.commit(); return cart_snapshot(db,cart)
@app.delete('/api/cart/items/{dish_id}')
def remove_cart_item(dish_id:str,db:Session=Depends(get_db),u:User=Depends(current_user)):
    cart=get_or_create_cart(db,u.id); ci=db.scalar(select(CartItem).where(CartItem.cart_id==cart.id,CartItem.dish_id==dish_id))
    if ci: db.delete(ci); db.commit()
    return cart_snapshot(db,cart)

def delivery_eta(db:Session,u:User,cart:Cart,snapshot:dict)->int:
    if not snapshot['items']: return 0
    r=db.get(Restaurant,snapshot['restaurant_ids'][0]); prep=max(db.get(Dish,x['dish_id']).prep_minutes for x in snapshot['items'])
    coords=CITY_COORDS.get(u.city,(u.latitude or r.lat,u.longitude or r.lng))
    lat=u.latitude if u.latitude is not None else coords[0]; lng=u.longitude if u.longitude is not None else coords[1]
    km=haversine_km(lat,lng,r.lat,r.lng)
    # Transparent simulation: 25 km/h city speed, rounded up; no live traffic claim.
    travel=max(3,math.ceil(km/25*60))
    return prep+travel
@app.post('/api/orders/preview')
def preview_order(db:Session=Depends(get_db),u:User=Depends(current_user)):
    cart=get_or_create_cart(db,u.id); snap=cart_snapshot(db,cart)
    if not snap['items']: raise HTTPException(400,'Your cart is empty')
    if len(snap['restaurant_ids'])!=1: raise HTTPException(409,'Cart must contain items from exactly one restaurant')
    r=db.get(Restaurant,snap['restaurant_ids'][0])
    if not restaurant_open_now(r): raise HTTPException(409,'Restaurant is closed and cannot accept orders')
    # Revalidate all items at checkout, not only on add.
    for item in snap['items']:
        d=db.get(Dish,item['dish_id']); violations=validate_dish(u,d)
        if violations: raise HTTPException(422,{'message':'Cart contains an ineligible dish','dish_id':d.id,'violations':violations})
    eta=delivery_eta(db,u,cart,snap); expires=now()+timedelta(minutes=10)
    conf=Confirmation(user_id=u.id,cart_id=cart.id,cart_fingerprint=cart_fingerprint(snap),expires_at=expires)
    db.add(conf); db.commit()
    return {'confirmation_id':conf.id,'expires_at':expires.isoformat(),'cart':snap,'delivery_eta_minutes':eta,'restaurant_open':True,'requires_additional_confirmation':snap['total']>2000,'message':'Review this exact cart and explicitly confirm before placing the order.'}

@app.post('/api/orders/high-value-approval')
def approve_high_value_order(
    body: HighValueApprovalRequest,
    db: Session = Depends(get_db),
    u: User = Depends(current_user)
):
    conf = db.get(Confirmation, body.confirmation_id)

    if not conf or conf.user_id != u.id:
        raise HTTPException(403, 'Invalid confirmation for this user')

    if conf.consumed_at:
        raise HTTPException(409, 'Order confirmation has already been used')

    exp = conf.expires_at if conf.expires_at.tzinfo else conf.expires_at.replace(tzinfo=timezone.utc)
    if exp < now():
        raise HTTPException(410, 'Order confirmation expired')

    cart = db.get(Cart, conf.cart_id)
    if not cart or cart.user_id != u.id:
        raise HTTPException(403, 'Cart ownership check failed')

    snap = cart_snapshot(db, cart)

    if not snap['items'] or cart_fingerprint(snap) != conf.cart_fingerprint:
        raise HTTPException(409, 'Cart changed. Preview the order again.')

    if snap['total'] <= 2000:
        raise HTTPException(400, 'Additional approval is only required above ₹2,000')

    existing = db.scalar(
        select(HighValueApproval).where(
            HighValueApproval.confirmation_id == conf.id
        )
    )
    if existing:
        raise HTTPException(409, 'High-value approval already issued')

    approval = HighValueApproval(
        confirmation_id=conf.id,
        user_id=u.id,
        approved_amount=snap['total'],
        expires_at=exp
    )

    db.add(approval)
    db.commit()
    db.refresh(approval)

    return {
        'high_value_approval_id': approval.id,
        'approved_amount': approval.approved_amount,
        'expires_at': approval.expires_at.isoformat(),
        'message': 'Second approval recorded. Use this approval ID to place the order.'
    }


@app.post('/api/orders/place')
def place_order(
    body: PlaceOrderRequest,
    db: Session = Depends(get_db),
    u: User = Depends(current_user)
):
    conf = db.get(Confirmation, body.confirmation_id)

    if not conf or conf.user_id != u.id:
        raise HTTPException(403, 'Invalid confirmation for this user')

    if conf.consumed_at:
        raise HTTPException(409, 'Confirmation has already been used')

    exp = conf.expires_at if conf.expires_at.tzinfo else conf.expires_at.replace(tzinfo=timezone.utc)
    if exp < now():
        raise HTTPException(410, 'Confirmation expired. Preview the cart again.')

    cart = db.get(Cart, conf.cart_id)

    if not cart or cart.user_id != u.id:
        raise HTTPException(403, 'Cart ownership check failed')

    snap = cart_snapshot(db, cart)

    if not snap['items'] or cart_fingerprint(snap) != conf.cart_fingerprint:
        raise HTTPException(409, 'Cart changed after preview. Review a new preview.')

    approval = None

    if snap['total'] > 2000:
        if not body.high_value_approval_id:
            raise HTTPException(428, 'A separate high-value approval is required.')

        approval = db.get(HighValueApproval, body.high_value_approval_id)

        if not approval or approval.user_id != u.id:
            raise HTTPException(403, 'Invalid high-value approval')

        if approval.confirmation_id != conf.id:
            raise HTTPException(403, 'Approval does not match this order')

        if approval.consumed_at:
            raise HTTPException(409, 'High-value approval has already been used')

        approval_exp = (
            approval.expires_at
            if approval.expires_at.tzinfo
            else approval.expires_at.replace(tzinfo=timezone.utc)
        )

        if approval_exp < now():
            raise HTTPException(410, 'High-value approval expired')

        if approval.approved_amount != snap['total']:
            raise HTTPException(409, 'Approved amount does not match the order')

    elif body.high_value_approval_id:
        raise HTTPException(400, 'High-value approval is not required for this order')

    r = db.get(Restaurant, snap['restaurant_ids'][0])

    if not restaurant_open_now(r):
        raise HTTPException(409, 'Restaurant is now closed')

    for item in snap['items']:
        d = db.get(Dish, item['dish_id'])
        violations = validate_dish(u, d)

        if violations:
            raise HTTPException(
                422,
                {
                    'message': 'Cart is no longer eligible',
                    'dish_id': d.id,
                    'violations': violations
                }
            )

    eta = delivery_eta(db, u, cart, snap)

    order = Order(
        user_id=u.id,
        restaurant_id=r.id,
        total=snap['total'],
        delivery_eta_minutes=eta,
        status='PLACED'
    )

    db.add(order)
    db.flush()

    for item in snap['items']:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item['dish_id'],
                quantity=item['quantity'],
                unit_price=item['unit_price']
            )
        )

    db.add(StatusHistory(order_id=order.id, status='PLACED'))

    conf.consumed_at = now()

    if approval:
        approval.consumed_at = now()

    for ci in db.scalars(
        select(CartItem).where(CartItem.cart_id == cart.id)
    ).all():
        db.delete(ci)

    db.commit()

    return {
        'order_id': order.id,
        'status': order.status,
        'total': order.total,
        'delivery_eta_minutes': eta,
        'message': 'Order placed successfully.'
    }

@app.get('/api/orders/{order_id}')
def track_order(order_id:str,db:Session=Depends(get_db),u:User=Depends(current_user)):
    o=db.get(Order,order_id)
    if not o or o.user_id!=u.id: raise HTTPException(404,'Order not found')
    items=db.execute(select(OrderItem,Dish).join(Dish,OrderItem.dish_id==Dish.id).where(OrderItem.order_id==o.id)).all()
    history=db.scalars(select(StatusHistory).where(StatusHistory.order_id==o.id).order_by(StatusHistory.changed_at)).all()
    return {'order_id':o.id,'status':o.status,'total':o.total,'delivery_eta_minutes':o.delivery_eta_minutes,'items':[{'dish_id':d.id,'name':d.name,'quantity':i.quantity,'unit_price':i.unit_price} for i,d in items],'history':[{'status':h.status,'at':h.changed_at.isoformat()} for h in history]}

@app.post('/api/orders/{order_id}/cancel/preview')
def preview_cancellation(
    order_id: str,
    db: Session = Depends(get_db),
    u: User = Depends(current_user)
):
    order = db.get(Order, order_id)

    if not order or order.user_id != u.id:
        raise HTTPException(404, 'Order not found')

    if order.status not in ('PLACED', 'ACCEPTED'):
        raise HTTPException(409, 'This order can no longer be cancelled.')

    expires = now() + timedelta(minutes=5)

    confirmation = CancellationConfirmation(
        user_id=u.id,
        order_id=order.id,
        expires_at=expires
    )

    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return {
        'order_id': order.id,
        'status': order.status,
        'total': order.total,
        'cancellation_confirmation_id': confirmation.id,
        'expires_at': expires.isoformat(),
        'message': 'Review the order and explicitly confirm cancellation.'
    }


@app.post('/api/orders/{order_id}/cancel')
def cancel_order(
    order_id: str,
    confirmation_id: str = Query(...),
    db: Session = Depends(get_db),
    u: User = Depends(current_user)
):
    confirmation = db.get(CancellationConfirmation, confirmation_id)

    if (
        not confirmation
        or confirmation.user_id != u.id
        or confirmation.order_id != order_id
    ):
        raise HTTPException(403, 'Invalid cancellation confirmation')

    if confirmation.consumed_at:
        raise HTTPException(409, 'Cancellation confirmation already used')

    expires = confirmation.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)

    if expires < now():
        raise HTTPException(410, 'Cancellation confirmation expired')

    order = db.get(Order, order_id)

    if not order or order.user_id != u.id:
        raise HTTPException(404, 'Order not found')

    if order.status not in ('PLACED', 'ACCEPTED'):
        raise HTTPException(409, 'This order can no longer be cancelled.')

    order.status = 'CANCELLED'
    confirmation.consumed_at = now()

    db.add(StatusHistory(order_id=order.id, status='CANCELLED'))
    db.commit()

    return {
        'order_id': order.id,
        'status': order.status,
        'message': 'Order cancelled successfully.'
    }

@app.post('/api/simulator/tick')
def simulator_tick(db:Session=Depends(get_db),u:User=Depends(current_user)):
    # Authenticated manual tick for demos; background workers can call the same lifecycle policy.
    transitions={'PLACED':'ACCEPTED','ACCEPTED':'PREPARING','PREPARING':'OUT_FOR_DELIVERY','OUT_FOR_DELIVERY':'DELIVERED'}
    changed=[]
    orders=db.scalars(select(Order).where(Order.user_id==u.id,Order.status.in_(list(transitions)))).all()
    for o in orders:
        o.status=transitions[o.status]; db.add(StatusHistory(order_id=o.id,status=o.status)); changed.append({'order_id':o.id,'status':o.status})
    db.commit(); return {'updated':changed}
@app.get('/api/orders/{order_id}/events')
def order_events(order_id:str,u:User=Depends(current_user),db:Session=Depends(get_db)):
    o=db.get(Order,order_id)
    if not o or o.user_id!=u.id: raise HTTPException(404,'Order not found')
    async def events():
        last=None
        for _ in range(60):
            with SessionLocal() as s:
                cur=s.get(Order,order_id)
                if not cur: break
                if cur.status!=last:
                    yield f"data: {json.dumps({'order_id':cur.id,'status':cur.status})}\n\n"; last=cur.status
                if cur.status in ('DELIVERED','CANCELLED'): break
            await asyncio.sleep(2)
    return StreamingResponse(events(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})

@app.get('/api/eval/summary')
def eval_summary(db:Session=Depends(get_db)):
    return {'restaurants':db.query(Restaurant).count(),'dishes':db.query(Dish).count(),'intents':40,'cities':list(CITY_COORDS),'note':'Intent count is the supplied fixture count; evaluation metrics are generated by scripts/evaluate.py.'}

# Optional model-powered streaming chat; the commerce API remains usable without an LLM key.
from .agent import router as agent_router
app.include_router(agent_router)
