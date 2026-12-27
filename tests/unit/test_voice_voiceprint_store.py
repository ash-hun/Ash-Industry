"""[tests] 목소리 특징 파일의 권한, 모델 이름 확인, 깨진 파일."""

from ash_industry.voice.voiceprint_store import VoiceprintStore


def test_saved_print_is_private_and_reads_back(tmp_path):
    path = tmp_path / "deep" / "print.json"
    store = VoiceprintStore(str(path), "m")
    store.save([0.1, 0.2])
    store.save([0.3, 0.4])

    assert store.load() == [0.3, 0.4]
    assert path.stat().st_mode & 0o777 == 0o600


def test_other_model_broken_or_missing_file_means_no_print(tmp_path):
    path = tmp_path / "print.json"
    assert VoiceprintStore(str(path), "m").load() is None
    VoiceprintStore(str(path), "old").save([0.1])
    assert VoiceprintStore(str(path), "m").load() is None
    path.write_text("{", encoding="utf-8")
    assert VoiceprintStore(str(path), "m").load() is None
