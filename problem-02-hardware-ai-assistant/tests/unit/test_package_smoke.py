import hardware_assistant


def test_package_import() -> None:
    assert hardware_assistant.__version__ == "0.1.0"
