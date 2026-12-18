"""Email works out of the box: by default every message goes to the console."""

import environ


def test_default_email_url_is_the_console_backend():
    config = environ.Env.email_url_config('consolemail://')

    assert config['EMAIL_BACKEND'] == 'django.core.mail.backends.console.EmailBackend'


def test_smtp_url_is_parsed_into_server_settings():
    config = environ.Env.email_url_config('smtp+tls://shop:secret@smtp.example.com:587')

    assert config['EMAIL_HOST'] == 'smtp.example.com'
    assert config['EMAIL_PORT'] == 587
    assert config['EMAIL_USE_TLS'] is True
