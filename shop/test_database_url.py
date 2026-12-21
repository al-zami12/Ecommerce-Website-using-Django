"""DATABASE_URL switches the shop between SQLite and PostgreSQL."""

import environ


def test_postgres_url_selects_the_postgresql_backend():
    config = environ.Env.db_url_config('postgres://shop:secret@db:5432/shop')

    assert config['ENGINE'] == 'django.db.backends.postgresql'
    assert (config['HOST'], config['NAME'], config['USER']) == ('db', 'shop', 'shop')


def test_the_postgresql_driver_is_installed():
    import psycopg

    assert psycopg.__version__.startswith('3.')
