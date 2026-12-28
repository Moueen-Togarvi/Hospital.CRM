"""One-click demo sign-in.

Setting DEMO_PASSWORD shows the role buttons on the login page, opens these
accounts and adds sample data to an empty hospital. Without it the buttons
disappear and the accounts are refused. The password is public by design, so
never set it on a site that holds real patients.
"""
import os
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from psycopg.errors import UniqueViolation

DEMO_EMAIL_DOMAIN = "@demo.local"

DEMO_ACCOUNTS = [
    {"label": "Admin", "username": "admin", "role": "Admin", "name": "Demo Admin"},
    {"label": "Doctor", "username": "doctor", "role": "Doctor", "name": "Dr. Ahmed Raza"},
    {"label": "Psychologist", "username": "psychologist", "role": "Psychologist", "name": "Dr. Sana Malik"},
    {"label": "Staff", "username": "staff", "role": "Staff", "name": "Hamza Ali"},
    {"label": "Canteen", "username": "canteen", "role": "Canteen", "name": "Rashid Mehmood"},
    {"label": "General Staff", "username": "generalstaff", "role": "General Staff", "name": "Imtiaz Hussain"},
    {"label": "Family", "username": "family", "role": "Family", "name": "Nadia Ahmed"},
]


def demo_password():
    return os.environ.get("DEMO_PASSWORD", "").strip()


def is_demo_user(user):
    return (user.get("email") or "").endswith(DEMO_EMAIL_DOMAIN)


def ensure_demo_account(mongo, username, password):
    """Create or restore a demo account when it is used with the demo password."""
    demo = next((a for a in DEMO_ACCOUNTS if a["username"] == username), None)
    if not demo or not demo_password() or password != demo_password():
        return

    active = {"username": username, "deleted_at": {"$exists": False}}
    user = mongo.db.users.find_one(active)
    if user:
        # A real person may already have this username
        intact = user["role"] == demo["role"] and check_password_hash(user.get("password") or "", password)
        if is_demo_user(user) and not intact:
            mongo.db.users.update_one(
                active, {"$set": {"password": generate_password_hash(password), "role": demo["role"]}}
            )
        return

    account = {
        "username": username,
        "password": generate_password_hash(password),
        "role": demo["role"],
        "name": demo["name"],
        "email": username + DEMO_EMAIL_DOMAIN,
        "created_at": datetime.now(),
    }
    if demo["role"] == "Family":
        patient = mongo.db.patients.find_one({"isDischarged": False})
        account["patient_ids"] = [patient["_id"]] if patient else []
    try:
        mongo.db.users.insert_one(account)
    except UniqueViolation:
        pass  # another request created it first


def seed_demo_hospital(mongo):
    """Add sample data once, on a database with no patients."""
    if not demo_password() or mongo.db.patients.count_documents({}) > 0:
        return
    admin = DEMO_ACCOUNTS[0]
    if mongo.db.users.find_one({"username": admin["username"]}):
        return
    try:
        # The unique username lets only one of several parallel cold starts go on
        mongo.db.users.insert_one({
            "username": admin["username"],
            "password": generate_password_hash(demo_password()),
            "role": admin["role"],
            "name": admin["name"],
            "email": admin["username"] + DEMO_EMAIL_DOMAIN,
            "created_at": datetime.now(),
        })
    except UniqueViolation:
        return
    from seed_db import seed_sample_data

    seed_sample_data(mongo.db, admin="admin", doctor="doctor", psychologist="psychologist")
