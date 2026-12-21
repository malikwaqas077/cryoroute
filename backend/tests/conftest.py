import pytest

from cryoroute.services.planning import base_scenario, make_context


@pytest.fixture(scope="session")
def sc():
    return base_scenario()


@pytest.fixture()
def ctx(sc):
    return make_context(sc, 3)
