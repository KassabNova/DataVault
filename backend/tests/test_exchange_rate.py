async def test_rate_history_and_impact(client):
    for v in ("19.80", "18.50"):
        assert (await client.patch("/api/v1/admin/settings/usd_to_mxn", json={"value": v})).status_code == 200
    h = (await client.get("/api/v1/admin/settings/usd_to_mxn/history")).json()
    assert [(x["old"], x["new"]) for x in h[:2]] == [("19.80", "18.50"), (h[1]["old"], "19.80")] and h[0]["by"]
    i = (await client.get("/api/v1/admin/settings/usd_to_mxn/impact", params={"rate": 20.35})).json()
    assert i["old_rate"] == "18.50" and i["change_pct"] == 10.0 and i["example_10_usd_mxn_cents"] == 20350
    assert (await client.get("/api/v1/admin/settings/usd_to_mxn/impact", params={"rate": 500})).status_code == 422
