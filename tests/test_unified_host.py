def test_host_api_exposes_shutdown_method():
    from launcher.host import Api

    assert callable(getattr(Api, "shutdown", None))
