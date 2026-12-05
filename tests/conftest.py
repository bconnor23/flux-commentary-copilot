import pytest

from flux.sample import sample_data


@pytest.fixture
def data():
    return sample_data()
