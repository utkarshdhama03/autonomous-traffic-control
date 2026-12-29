from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from atcs.config import NetworkSpec
from atcs.networks.build import build_network


def test_threads_can_build_the_same_network_at_once(tmp_path: Path) -> None:
    """The dashboard asks for the network and its background map at the same time."""
    spec = NetworkSpec(kind="grid", rows=1, cols=1)
    for i in range(3):
        with ThreadPoolExecutor(6) as pool:
            paths = list(pool.map(lambda _, d=tmp_path / str(i): build_network(spec, d), range(6)))
        assert len(set(paths)) == 1 and paths[0].exists()
        assert list(paths[0].parent.iterdir()) == [paths[0]]  # no temporary files left
