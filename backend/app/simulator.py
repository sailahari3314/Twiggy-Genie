"""Background lifecycle simulator. Run: python -m app.simulator"""
import os, time
from sqlalchemy import select
from .core import SessionLocal, Order, StatusHistory, now
TRANSITIONS={'PLACED':'ACCEPTED','ACCEPTED':'PREPARING','PREPARING':'OUT_FOR_DELIVERY','OUT_FOR_DELIVERY':'DELIVERED'}

def tick():
    changed=[]
    with SessionLocal() as db:
        rows=db.scalars(select(Order).where(Order.status.in_(list(TRANSITIONS)))).all()
        for order in rows:
            # One lifecycle stage per configured simulator tick. Production should use per-stage timestamps/queues.
            order.status=TRANSITIONS[order.status]
            db.add(StatusHistory(order_id=order.id,status=order.status,changed_at=now()))
            changed.append((order.id,order.status))
        db.commit()
    return changed
if __name__=='__main__':
    interval=int(os.getenv('SIMULATOR_INTERVAL_SECONDS','30'))
    while True:
        tick(); time.sleep(interval)
