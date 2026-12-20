"""[test] 접근 키 없이는 뜨지 않고, 제외 앱은 기본 목록에 더해진다."""

import pytest
from desktop_worker.worker_config import SECRET_APPS, load_config


def test_refuses_to_start_without_key(tmp_path):
    with pytest.raises(ValueError, match="접근 키"):
        load_config({"DESKTOP_HOME": str(tmp_path)})


def test_reads_key_file_and_adds_excluded_apps(tmp_path):
    (tmp_path / "access_key").write_text("k\n")
    config = load_config({"DESKTOP_HOME": str(tmp_path), "DESKTOP_EXCLUDED_APPS": "카카오톡, 메시지"})
    assert config.access_key == "k" and config.host == "127.0.0.1"
    assert config.excluded_apps == (*SECRET_APPS, "카카오톡", "메시지")
