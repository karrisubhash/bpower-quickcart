from app.config import normalize_database_url


def test_host_style_postgres_urls_get_the_psycopg2_driver():
    # Render / Heroku hand out driver-less URLs; newer SQLAlchemy would pick psycopg 3, which isn't installed.
    assert normalize_database_url("postgresql://u:p@db:5432/q") == "postgresql+psycopg2://u:p@db:5432/q"
    assert normalize_database_url("postgres://u:p@db/q") == "postgresql+psycopg2://u:p@db/q"


def test_explicit_drivers_and_sqlite_are_left_alone():
    assert normalize_database_url("postgresql+psycopg2://u:p@db/q") == "postgresql+psycopg2://u:p@db/q"
    assert normalize_database_url("sqlite:///./quickcart.db") == "sqlite:///./quickcart.db"
