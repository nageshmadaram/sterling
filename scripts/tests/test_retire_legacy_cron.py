import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "retire_cron", Path(__file__).parents[1] / "sterling_retire_legacy_cron.py"
)
cron = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cron)


def test_only_exact_removed_jobs_retired():
    home = Path("/home/test")
    root = home / "Sterling"
    optimizer = (f"0 0 * * 0 cd {root} && /usr/bin/python3 backend/optimizer_cron.py"
                 f" >> {root}/backend/optimizer_cron.log 2>&1")
    paper = f"*/30 * * * * {root}/backend/study/paper_cron.sh"
    unrelated = f"# unrelated\n*/15 * * * * {root}/backend/study/paper_cron.sh --custom\n"
    original = unrelated + "# PAUSED-STORAGE-MIGRATION " + optimizer + "\n" + paper + "\n"
    output, removed = cron.retire(original, home)
    assert removed == 2
    assert output == unrelated
    assert cron.retire(output, home) == (output, 0)


def test_other_home_and_similar_entries_are_untouched():
    original = "*/30 * * * * /home/other/Sterling/backend/study/paper_cron.sh\n"
    assert cron.retire(original, Path("/home/test")) == (original, 0)
