"""The Docker files hang together: what compose sets, settings reads."""

from pathlib import Path

import yaml
from django.conf import settings

ROOT = Path(settings.BASE_DIR)


def compose():
    return yaml.safe_load((ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))


def test_compose_runs_the_web_app_against_postgres():
    services = compose()['services']

    assert services['web']['environment']['DATABASE_URL'].startswith('postgres://')
    assert services['web']['depends_on']['db']['condition'] == 'service_healthy'


def test_every_variable_compose_sets_is_read_by_settings():
    source = (ROOT / 'django_online_shop' / 'settings.py').read_text(encoding='utf-8')

    for name in compose()['services']['web']['environment']:
        assert name in source, name


def test_compose_has_no_built_in_secret_key_and_never_debugs():
    """A default key would be public, and gunicorn must not run with DEBUG on."""
    environment = compose()['services']['web']['environment']

    assert environment['SECRET_KEY'].startswith('${SECRET_KEY:?')   # compose stops with a message when unset
    assert environment['DEBUG'] == 'False'


def test_the_image_serves_with_gunicorn_after_migrating():
    dockerfile = (ROOT / 'Dockerfile').read_text(encoding='utf-8')

    assert 'collectstatic --noinput' in dockerfile
    assert 'migrate --noinput && gunicorn django_online_shop.wsgi:application' in dockerfile


def test_secrets_and_local_data_stay_out_of_the_image():
    ignored = (ROOT / '.dockerignore').read_text(encoding='utf-8').split()

    for entry in ('.env', '.venv', '*.sqlite3', 'media/'):
        assert entry in ignored


def test_pre_commit_pins_the_same_ruff_as_requirements():
    hooks = yaml.safe_load((ROOT / '.pre-commit-config.yaml').read_text(encoding='utf-8'))
    ruff_repo = next(r for r in hooks['repos'] if r['repo'].endswith('ruff-pre-commit'))
    dev_requirements = (ROOT / 'requirements-dev.txt').read_text(encoding='utf-8')

    assert f"ruff=={ruff_repo['rev'].lstrip('v')}" in dev_requirements


def test_ci_runs_lint_migrations_deploy_checks_and_tests():
    workflow = yaml.safe_load((ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8'))
    commands = [step.get('run', '') for step in workflow['jobs']['test']['steps']]

    for expected in ('ruff check .', 'makemigrations --check', 'check --deploy', 'pytest'):
        assert any(expected in command for command in commands), expected
    assert workflow['jobs']['test']['strategy']['matrix']['database'] == ['sqlite', 'postgres']


def test_dependabot_watches_packages_and_actions():
    config = yaml.safe_load((ROOT / '.github' / 'dependabot.yml').read_text(encoding='utf-8'))

    assert {u['package-ecosystem'] for u in config['updates']} == {'pip', 'github-actions'}
