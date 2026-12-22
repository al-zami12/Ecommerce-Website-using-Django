# Translations

`bn/LC_MESSAGES/django.po` holds the Bangla text for the shop's own pages.
Django ships its own Bangla for its built-in messages (form errors, dates).

After adding `{% translate %}` text to a template:

    python manage.py makemessages -l bn --ignore=.venv
    # fill in the new msgstr lines in locale/bn/LC_MESSAGES/django.po
    python manage.py compilemessages --ignore=.venv

Both commands need GNU gettext (on Windows: MSYS2 `pacman -S gettext`, or the
gettext-iconv installer). Commit the `.mo` file too: the server reads that, not the `.po`.
