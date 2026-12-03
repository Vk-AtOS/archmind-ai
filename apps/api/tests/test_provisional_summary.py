"""ARCH-193: a provisional rule pack never produces a verified-looking summary, in any client or export."""

from fastapi.testclient import TestClient

from archmind.design.rules import Rule, RulePack, list_packs, load_pack
from archmind.design.summary import check_summary, pack_status
from tests.test_api import BRIEF, org_admin


def _pack(*statuses: str) -> RulePack:
    rules = [
        Rule(id=f"r{i}", value=1, unit="m", status=s, source="test fixture")  # type: ignore[arg-type]
        for i, s in enumerate(statuses)
    ]
    return RulePack(id="fixture", version="0", jurisdiction="test", units="m", rules=rules)


def test_every_shipped_pack_is_provisional() -> None:
    assert list_packs()
    assert all(pack_status(p) == "provisional" for p in list_packs())


def test_provisional_pack_never_gets_the_success_summary() -> None:
    for pack in (_pack("provisional"), _pack("verified", "provisional"), _pack("internal"), _pack()):
        s = check_summary(pack, fails=0, unknowns=0)
        assert s.tone == "neutral" and s.pack_status == "provisional"
        assert "Not checked by an architect" in s.text
        assert "pass" not in s.text.lower() and "compliant" not in s.text.lower()


def test_failures_stay_visible_on_a_provisional_pack() -> None:
    s = check_summary(_pack("provisional"), fails=2, unknowns=1)
    assert s.tone == "fail" and s.text.startswith("2 failed checks") and "1 unknown" in s.text


def test_verified_pack_is_the_only_way_to_get_the_success_summary() -> None:
    pack = _pack("verified", "internal")
    assert pack_status(pack) == "verified"
    ok = check_summary(pack, fails=0, unknowns=0)
    assert ok.tone == "verified" and ok.text == "All hard-rule checks pass"
    assert check_summary(pack, fails=0, unknowns=2).tone == "neutral"  # unknown is never pass


def test_api_and_export_carry_the_provisional_summary(client: TestClient) -> None:
    a, _ = org_admin(client)
    pr = a.post(
        "/api/v1/projects", json={"name": "P", "rule_pack": load_pack("bengaluru-residential-v0").id}
    ).json()
    assert pr["rule_pack_status"] == "provisional"
    brief = {**BRIEF, "plot_width_m": 12, "plot_depth_m": 20}
    r = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=brief)
    assert r.status_code == 201, r.text
    card = r.json()["options"][0]
    detail = a.get(f"/api/v1/options/{card['id']}").json()
    for o in (card, detail):
        assert o["rule_pack_status"] == "provisional" and o["summary_tone"] != "verified"
        assert "pass" not in o["summary_text"].lower()
    exp = a.get(f"/api/v1/projects/{pr['id']}/export.json").json()
    assert exp["content"]["rule_pack"]["status"] == "provisional"
    opt = exp["content"]["briefs"][0]["options"][0]
    assert opt["summary"]["tone"] != "verified" and "pass" not in opt["summary"]["text"].lower()


def test_summary_text_is_a_clause_with_no_final_full_stop() -> None:
    """ARCH-196: clients put the text before ' . Indicative cost' or ' · rule pack'; a full stop at the end of
    it printed 'architect.. Indicative' in the report and 'architect. · 2 unknown' on the cards."""
    for statuses in (("provisional",), ("verified", "internal"), ()):
        for fails, unknowns in ((0, 0), (0, 2), (3, 0), (3, 2)):
            text = check_summary(_pack(*statuses), fails, unknowns).text
            assert not text.endswith(".") and ". ·" not in text and ".." not in text, text
