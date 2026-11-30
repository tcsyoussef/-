from youtube_uploader.selftest import run


def test_builtin_selftest():
    code, report = run()
    assert code == 0, report
