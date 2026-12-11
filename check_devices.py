import sys
import os
os.chdir('web')
sys.path.insert(0, '.')

from app import db, init_db
from app.models import Device

init_db()

devices = db.session.query(Device).all()
print(f"\nTotal devices: {len(devices)}")
for d in devices:
    print(f"  {d.name:20} | {d.ip_address:20} | {d.device_type:10} | {d.status}")
