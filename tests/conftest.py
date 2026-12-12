import httpx
import pytest

from tests.utils import BASE


@pytest.fixture
def client():
    with httpx.Client(base_url=BASE, timeout=30) as c:
        yield c
