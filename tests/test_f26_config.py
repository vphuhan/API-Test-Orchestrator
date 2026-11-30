"""L0 cho F26: qadept.yaml, qadept init, preflight thêm (docs/features/F26-config-init.md mục 3)."""
import json

import pytest
import yaml

from qadept.cli import ConfigError, cmd_init, load_config
from qadept.preflight import check


def test_init_tao_yaml_doc_duoc_va_khong_ghi_de(tmp_path):
    assert cmd_init(tmp_path, "demo") == 0
    assert (tmp_path / "input").is_dir() and (tmp_path / "ws").is_dir()
    cfg = load_config(tmp_path / "qadept.yaml")
    assert cfg["department"] == "demo" and cfg["mode"] == "analyze" and cfg["budget"]["soft_usd"] == 10
    assert cfg["workspace"] == str((tmp_path / "ws").resolve())
    assert cmd_init(tmp_path, "demo") == 1


def test_yaml_va_json_cung_ket_qua(tmp_path):
    cmd_init(tmp_path, "demo")
    data = yaml.safe_load((tmp_path / "qadept.yaml").read_text())
    (tmp_path / "qadept.json").write_text(json.dumps(data))
    assert load_config(tmp_path / "qadept.yaml") == load_config(tmp_path / "qadept.json")


def test_yaml_sai(tmp_path):
    (tmp_path / "x.yaml").write_text("- a\n- b\n")
    with pytest.raises(ConfigError):
        load_config(tmp_path / "x.yaml")


def test_preflight_bao_autonomy_sai_va_bien_thieu(tmp_path, monkeypatch):
    cmd_init(tmp_path, "demo")
    cfg = load_config(tmp_path / "qadept.yaml")
    cfg["autonomy"] = {"budget": "Z"}
    lines = []
    check(cfg, out=lines.append)
    text = "\n".join(lines)
    assert "[fail] autonomy" in text and "[ok  ] workspace" in text
