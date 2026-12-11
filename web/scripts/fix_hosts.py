#!/usr/bin/env python3
import os
import sys

# Ensure `web` is on sys.path so we can import the `app` package
HERE = os.path.dirname(__file__)
WEB_DIR = os.path.abspath(os.path.join(HERE, '..'))
if WEB_DIR not in sys.path:
    sys.path.insert(0, WEB_DIR)

from app import init_db, db
from app.models import Device, OperationLog

def main():
    init_db()
    q = db.session.query(Device).filter(Device.device_type == 'Server', Device.ip_address.like('gns3://%'))
    devices = q.all()
    if not devices:
        print('No matching devices found (no Server devices with gns3:// pseudo-IPs).')
        return

    names = [d.name for d in devices]
    for d in devices:
        d.device_type = 'Host'
        db.session.add(d)

    summary = f"Converted {len(devices)} devices to Host: {', '.join(names)}"
    db.session.add(OperationLog(op_type='system', title=summary, status='info'))
    db.session.commit()
    print(summary)

if __name__ == '__main__':
    main()
