from pathlib import Path

import pytest

from etl.extract import read_raw_csvs
from etl.load import load
from etl.transform import transform
from models.db import init_db, make_engine, make_session_factory, sqlite_url

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def raw_dir():
    return FIXTURES / "raw"


@pytest.fixture
def transformed(raw_dir):
    return transform(read_raw_csvs(raw_dir))


@pytest.fixture
def db_url(tmp_path):
    return sqlite_url(tmp_path / "test.db")   # separate test database, never data/basketball.db


@pytest.fixture
def empty_session(db_url):
    engine = make_engine(db_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        yield s


@pytest.fixture
def session(db_url, transformed):
    engine = make_engine(db_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        load(transformed, s)
        yield s


@pytest.fixture
def client(db_url, transformed):
    engine = make_engine(db_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        load(transformed, s)
    from app import create_app
    return create_app(db_url).test_client()
