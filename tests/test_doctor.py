from atcs import sumo_paths
from atcs.cli import main


def test_sumo_binaries_resolve() -> None:
    for name in ("sumo", "netgenerate", "netconvert", "duarouter"):
        assert sumo_paths.binary(name).exists()


def test_doctor_runs() -> None:
    assert main(["doctor"]) == 0
