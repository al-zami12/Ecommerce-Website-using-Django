"""Attempt limits: counted in the database, so every server process shares them."""

from datetime import timedelta

import pytest
from django.test import RequestFactory
from django.utils import timezone

from accounts.client_ip import client_ip
from accounts.limits import Limit
from accounts.models import AttemptCount

THREE = Limit('test', 3, timedelta(minutes=10))


@pytest.mark.django_db
class TestLimit:
    def test_allows_the_first_few_and_refuses_the_rest(self):
        assert [THREE.hit('a') for _ in range(5)] == [True, True, True, False, False]

    def test_counts_each_subject_and_each_limit_separately(self):
        for _ in range(3):
            THREE.hit('a')

        assert THREE.hit('b')
        assert Limit('another', 3, timedelta(minutes=10)).hit('a')

    def test_starts_again_after_the_window(self):
        for _ in range(4):
            THREE.hit('a')
        AttemptCount.objects.update(expires=timezone.now() - timedelta(seconds=1))

        assert not THREE.used_up('a')
        assert THREE.hit('a')

    def test_being_refused_does_not_extend_the_wait(self):
        THREE.hit('a')
        expires = AttemptCount.objects.get().expires

        for _ in range(5):
            THREE.hit('a')

        assert AttemptCount.objects.get().expires == expires

    def test_used_up_reports_without_counting(self):
        for _ in range(2):
            THREE.hit('a')
        assert not THREE.used_up('a')
        THREE.hit('a')

        assert THREE.used_up('a')
        assert AttemptCount.objects.get().count == 3

    def test_an_attempt_can_be_given_back(self):
        for _ in range(3):
            THREE.hit('a')

        THREE.give_back('a')

        assert not THREE.used_up('a')

    def test_forget_clears_the_count(self):
        for _ in range(3):
            THREE.hit('a')

        THREE.forget('a')

        assert not THREE.used_up('a')

    def test_the_table_holds_no_readable_addresses(self):
        THREE.hit('buyer@example.com', '203.0.113.9')

        assert 'buyer' not in AttemptCount.objects.get().key

    def test_old_rows_are_cleaned_up(self):
        for name in 'abc':
            THREE.hit(name)
        AttemptCount.objects.update(expires=timezone.now() - timedelta(days=1))

        THREE.hit('new')

        assert AttemptCount.objects.count() == 1


def request_from(remote, **headers):
    return RequestFactory().get('/', REMOTE_ADDR=remote, headers={k.replace('_', '-'): v for k, v in headers.items()})


class TestClientIp:
    def test_uses_the_connection_when_there_is_no_proxy(self, settings):
        settings.CLIENT_IP_HEADER = ''

        assert client_ip(request_from('203.0.113.9', X_Forwarded_For='1.1.1.1')) == '203.0.113.9'

    def test_reads_the_header_the_host_sets(self, settings):
        settings.CLIENT_IP_HEADER = 'X-Real-IP'

        assert client_ip(request_from('10.0.0.1', X_Real_IP='203.0.113.9')) == '203.0.113.9'

    def test_a_list_is_read_from_the_end_the_visitor_cannot_fake(self, settings):
        """A proxy adds the address it saw at the end; anything before that came from the visitor."""
        settings.CLIENT_IP_HEADER = 'X-Forwarded-For'

        assert client_ip(request_from('10.0.0.1', X_Forwarded_For='1.1.1.1, 203.0.113.9')) == '203.0.113.9'

    @pytest.mark.parametrize('headers', [{}, {'X_Real_IP': 'not-an-address'}])
    def test_falls_back_to_the_connection(self, settings, headers):
        settings.CLIENT_IP_HEADER = 'X-Real-IP'

        assert client_ip(request_from('10.0.0.1', **headers)) == '10.0.0.1'

    def test_one_ipv6_customer_counts_once(self, settings):
        """A home connection gets 2**64 IPv6 addresses, so counting single ones would limit nobody."""
        settings.CLIENT_IP_HEADER = ''

        first, second = (client_ip(request_from(f'2001:db8:1:2::{n}')) for n in ('1', 'beef'))

        assert first == second
        assert client_ip(request_from('2001:db8:1:3::1')) != first
