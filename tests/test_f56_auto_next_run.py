"""F56: tự chạy vòng tiếp theo trong campaign (docs/features/F56-auto-next-run.md)."""
from qadept.ledger import Ledger
from qadept.roles import next_run as nr


def _st(**kw):
    return {**nr.DEFAULTS, "enabled": True, **kw}


def test_decide_cong():
    s = {"run": "r01", "runs": 1, "new_findings": 20, "run_usd": 6.0, "campaign_usd": 6.0}
    assert nr.decide(s, {**nr.DEFAULTS}, 12)[0] is False                      # tắt mặc định
    assert nr.decide(s, _st(), 12)[0] is True                                  # 3,3 finding mỗi USD, còn 18 USD
    assert nr.decide({**s, "runs": 2}, _st(), 12)[0] is False                  # đủ max_runs
    assert nr.decide({**s, "new_findings": 3}, _st(), 12)[0] is False          # 0,5 mỗi USD, dưới ngưỡng 1
    assert nr.decide({**s, "campaign_usd": 22.0}, _st(), 12)[0] is False       # còn 2 USD
    assert nr.decide(s, _st(total_usd=8), 12)[0] is False                      # trần riêng của campaign
    assert nr.decide(None, _st(), 12)[0] is False


def test_validate_request():
    assert nr.validate({"request": "Kiểm kỹ luồng chia sẻ giữa hai household và đọc lại sau khi xóa."})
    assert nr.validate({"request": "ngắn"}) is None
    assert nr.validate({"rationale": "x"}) is None
    assert nr.validate("text") is None


def test_last_run_stats(tmp_path):
    led = Ledger(tmp_path / "l.db")
    led.append("campaign.created", "system", {"id": "c1", "goal": "g"})
    assert nr.last_run_stats(led, "c1") == {"run": "r01", "runs": 1, "new_findings": 0, "run_usd": 0,
                                            "campaign_usd": 0}
    from qadept import runs as runmod
    runmod.start_run(led, "c1", "vòng hai")
    assert nr.last_run_stats(led, "c1")["run"] == "r02"


def test_prompt_co_role():
    from pathlib import Path
    import qadept.roles as roles
    p = (Path(roles.__file__).parent / "prompts" / "next_run.md").read_text()
    assert "request.json" in p and "history" in p
