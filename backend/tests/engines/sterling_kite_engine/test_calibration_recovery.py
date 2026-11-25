import pytest

from app.services.calibration import CalibrationService


def test_canonical_calibration_event_is_deduplicated_across_restarts(tmp_path):
    path = str(tmp_path / "calibration.db")
    first = CalibrationService(path)
    assert first.record_trade_once("position-1", -12.5, "options")
    second = CalibrationService(path)
    assert second.record_trade_once("position-1", -12.5, "options")
    assert second.trade_count() == 1
    assert second.record_trade_once("position-2", 5., "options")
    assert CalibrationService(path).trade_count() == 2


def test_canonical_calibration_conflicting_replay_refused(tmp_path):
    service = CalibrationService(str(tmp_path / "calibration.db"))
    service.record_trade_once("position-1", 5., "options")
    with pytest.raises(ValueError, match="calibration_event_conflict"):
        service.record_trade_once("position-1", -5., "options")
    assert service.trade_count() == 1
