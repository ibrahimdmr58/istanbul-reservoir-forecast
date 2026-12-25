import joblib
import pytest

from reservoir_forecast import config as c


@pytest.fixture(scope="session")
def daily():
    return c.read_daily()


@pytest.fixture(scope="session")
def daily_package():
    return joblib.load(c.MODELS / "daily.joblib")


@pytest.fixture(scope="session")
def live_package():
    """The retrained model used by the page."""
    return joblib.load(c.MODELS / "daily_live.joblib")


@pytest.fixture(scope="session")
def long_range_package():
    package = joblib.load(c.MODELS / "long_range.joblib")
    for model in (package["conditional"], package["balance"].correction):
        model.set_params(n_jobs=1)  # faster for the many small predictions made in the tests
    return package
