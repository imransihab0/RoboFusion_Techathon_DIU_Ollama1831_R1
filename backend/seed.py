"""Seed the database with the 3 implemented zones + demo users.

Run once (idempotent):  python seed.py
Zones (Section 03 recommended starter set):
  * IoT Lab      — fire + gas + occupancy (richest single zone)
  * Server Room  — fire + flood, high asset value, low occupancy
  * Data Science Lab — GPU overheating fire + flood

Prints each zone's API key — the Wokwi node and simulator use these.
"""
from __future__ import annotations

from app.database import Base, SessionLocal, engine
from app.models import Sensor, User, Zone
from app.security import hash_password

ZONES = [
    ("iot_lab", "IoT Lab", "Soldering/wiring fire, flux fumes (gas), high occupancy",
     "zone-key-iotlab-001", ["fire", "gas", "water", "pir"]),
    ("server_room", "Server Room", "Electrical fire, AC condensate leak (flood), low occupancy, high value",
     "zone-key-serverroom-002", ["fire", "gas", "water", "pir"]),
    ("data_science_lab", "Data Science Lab", "GPU rack overheating fire, coolant leak (flood), moderate occupancy",
     "zone-key-datascience-003", ["fire", "gas", "water", "pir"]),
]

USERS = [
    ("admin", "admin123", "admin"),
    ("guard", "guard123", "staff"),
]


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for key, name, profile, api_key, sensors in ZONES:
            z = db.query(Zone).filter(Zone.zone_key == key).one_or_none()
            if not z:
                z = Zone(zone_key=key, name=name, hazard_profile=profile, api_key=api_key)
                db.add(z)
                db.flush()
                for kind in sensors:
                    db.add(Sensor(zone_id=z.id, kind=kind, model={
                        "fire": "IR flame sensor", "gas": "MQ-2",
                        "water": "resistive water-level", "pir": "HC-SR501",
                    }[kind]))
                print(f"  + zone {name:18s} api_key={api_key}")
            else:
                print(f"  = zone {name:18s} already exists")

        for username, pw, role in USERS:
            u = db.query(User).filter(User.username == username).one_or_none()
            if not u:
                db.add(User(username=username, password_hash=hash_password(pw), role=role))
                print(f"  + user {username:10s} role={role} password={pw}")
            else:
                print(f"  = user {username:10s} already exists")

        db.commit()
        print("\nSeed complete.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
