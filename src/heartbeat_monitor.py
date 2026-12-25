import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)
ALERT_COLLECTION = "streaming_alerts"
RAW_COLLECTION = "raw_network_metrics"


def parse_timestamp(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def is_stale(
    last_seen: datetime,
    now: datetime,
    timeout_seconds: float,
) -> bool:
    return (now - last_seen).total_seconds() > timeout_seconds


def process_device(
    raw_collection: Any,
    alert_collection: Any,
    device: dict[str, Any],
    *,
    now: datetime,
    started_at: datetime,
    timeout_seconds: float,
) -> None:
    device_id = device["device_id"]
    latest = raw_collection.find_one(
        {
            "device_id": device_id,
            "message_type": {"$ne": "missing_heartbeat"},
        },
        {"received_at": 1, "timestamp": 1},
        sort=[("received_at", -1), ("timestamp", -1)],
    )
    last_seen = None
    if latest:
        last_seen = parse_timestamp(latest.get("received_at"))
        if last_seen is None:
            last_seen = parse_timestamp(latest.get("timestamp"))
    last_seen = last_seen or started_at
    alert_id = f"heartbeat:{device_id}"
    existing = alert_collection.find_one({"_id": alert_id}, {"status": 1})

    if is_stale(last_seen, now, timeout_seconds):
        if existing and existing.get("status") == "active":
            return
        alert_collection.update_one(
            {"_id": alert_id},
            {
                "$set": {
                    "timestamp": now,
                    "last_seen": last_seen,
                    "device_id": device_id,
                    "device_type": device["device_type"],
                    "building_id": device["building_id"],
                    "alert_code": "missing_heartbeat",
                    "severity": "high",
                    "status": "active",
                    "message": (
                        f"No telemetry received from {device_id} for more than "
                        f"{timeout_seconds:g} seconds"
                    ),
                }
            },
            upsert=True,
        )
        logger.warning("Heartbeat timed out for device %s", device_id)
    elif existing and existing.get("status") == "active":
        alert_collection.update_one(
            {"_id": alert_id},
            {
                "$set": {
                    "status": "resolved",
                    "resolved_at": now,
                    "last_seen": last_seen,
                }
            },
        )
        logger.info("Heartbeat recovered for device %s", device_id)


def run() -> None:
    from pymongo import MongoClient

    inventory_path = Path(
        os.getenv("INVENTORY_PATH", "config/campus.json")
    )
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    devices = inventory["devices"]
    timeout_seconds = float(os.getenv("HEARTBEAT_TIMEOUT_SECONDS", "120"))
    poll_seconds = float(os.getenv("HEARTBEAT_POLL_SECONDS", "15"))
    if timeout_seconds <= 0 or poll_seconds <= 0:
        raise ValueError("Heartbeat timeout and polling interval must be positive")

    client = MongoClient(
        os.getenv(
            "MONGODB_URI",
            "mongodb://pid:pidpassword@localhost:27018/"
            "network_telemetry?authSource=admin",
        ),
        serverSelectionTimeoutMS=5000,
    )
    client.admin.command("ping")
    db = client["network_telemetry"]
    db[RAW_COLLECTION].create_index([("device_id", 1), ("received_at", -1)])
    started_at = datetime.now(timezone.utc)
    logger.info(
        "Monitoring %d devices; timeout=%ss poll=%ss",
        len(devices),
        timeout_seconds,
        poll_seconds,
    )
    try:
        while True:
            now = datetime.now(timezone.utc)
            for device in devices:
                process_device(
                    db[RAW_COLLECTION],
                    db[ALERT_COLLECTION],
                    device,
                    now=now,
                    started_at=started_at,
                    timeout_seconds=timeout_seconds,
                )
            time.sleep(poll_seconds)
    except KeyboardInterrupt:
        logger.info("Heartbeat monitor stopped")
    finally:
        client.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
