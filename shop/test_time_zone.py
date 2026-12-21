"""Dates are shown in Bangladesh time unless TIME_ZONE says otherwise."""

from datetime import UTC, datetime

from django.utils import timezone


def test_default_zone_is_dhaka(settings):
    assert settings.TIME_ZONE == 'Asia/Dhaka'


def test_late_evening_utc_is_the_next_day_in_dhaka():
    paid = datetime(2026, 12, 13, 19, 30, tzinfo=UTC)    # 01:30 on the 14th in Dhaka

    assert timezone.localtime(paid).date().day == 14
