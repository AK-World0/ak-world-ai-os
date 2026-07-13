from __future__ import annotations

import json
from typing import Any

from redis import Redis


class RedisQueueBroker:
    def __init__(self, redis_url: str, prefix: str) -> None:
        self.client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=2,
            health_check_interval=30,
        )
        self.prefix = prefix

    def queue_key(self, queue_name: str) -> str:
        return f"{self.prefix}:queue:{queue_name}"

    def ping(self) -> bool:
        return bool(self.client.ping())

    def enqueue(self, job_id: str, queue_name: str) -> None:
        self.client.lpush(self.queue_key(queue_name), json.dumps({"job_id": job_id}))

    def dequeue(self, queue_name: str, timeout: int = 2) -> str | None:
        item = self.client.brpop(self.queue_key(queue_name), timeout=timeout)
        if not item:
            return None
        _, raw = item
        data: dict[str, Any] = json.loads(raw)
        return str(data["job_id"])
