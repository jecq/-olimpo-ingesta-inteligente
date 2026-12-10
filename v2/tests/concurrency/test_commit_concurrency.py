from __future__ import annotations

import asyncio
import time

import httpx
import pytest
from sqlalchemy import func, select

from v2.models.entities import IngestionJob
from v2.tests.conftest import make_test_image_jpeg


@pytest.mark.asyncio
async def test_50_concurrent_commits_no_deadlocks_under_150ms_p95(v2_env, make_google_jwt):
    app = v2_env["app"]
    r2 = v2_env["r2"]
    db_factory = v2_env["db_factory"]
    dispatched = v2_env["dispatched_jobs"]
    seller_jwt = make_google_jwt(sub="sub-seller-01", email="seller1@eolimpo.pe")

    sample_bytes = make_test_image_jpeg(width=640, height=400)
    total_requests = 50
    keys: list[tuple[int, str]] = []
    for idx in range(total_requests):
        obj_key = f"raw/usr-seller-01/load-{idx:02d}.jpg"
        r2.put_private_bytes(obj_key, sample_bytes, "image/jpeg")
        keys.append((idx, obj_key))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        warmup_key = "raw/usr-seller-01/load-warmup.jpg"
        r2.put_private_bytes(warmup_key, sample_bytes, "image/jpeg")
        warmup_resp = await async_client.post(
            "/api/v2/intake/commit",
            headers={"Authorization": f"Bearer {seller_jwt}", "Idempotency-Key": "idem-warmup-000"},
            json={"object_key": warmup_key, "asset_type": "BUSINESS_CARD"},
        )
        assert warmup_resp.status_code == 202

        async def _send_one(idx: int, obj_key: str) -> tuple[int, float, str]:
            t0 = time.perf_counter()
            resp = await async_client.post(
                "/api/v2/intake/commit",
                headers={
                    "Authorization": f"Bearer {seller_jwt}",
                    "Idempotency-Key": f"idem-conc-{idx:04d}",
                },
                json={
                    "object_key": obj_key,
                    "asset_type": "BUSINESS_CARD",
                    "zone_id": "LIM-SURCO",
                },
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return resp.status_code, elapsed_ms, resp.json().get("job_id", "")

        results = await asyncio.gather(*(_send_one(idx, key) for idx, key in keys))

    statuses = [r[0] for r in results]
    latencies_ms = sorted(r[1] for r in results)
    job_ids = {r[2] for r in results}

    assert all(code == 202 for code in statuses), f"Estados inesperados: {statuses}"
    assert len(job_ids) == total_requests
    assert len(dispatched) == total_requests + 1  # +1 warmup

    p95_idx = max(0, round(0.95 * len(latencies_ms)) - 1)
    p95_ms = latencies_ms[p95_idx]
    assert p95_ms < 150.0, f"Latencia p95 excedió umbral 150 ms: {p95_ms:.2f} ms"

    with db_factory() as db:
        total_rows = db.scalar(select(func.count()).select_from(IngestionJob))
        assert total_rows == total_requests + 1
