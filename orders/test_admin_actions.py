"""Admin actions move orders along: paid -> shipped -> delivered, nothing else."""

import pytest
from django.urls import reverse

from orders.models import Order


def run(client, action, *orders):
    return client.post(reverse('admin:orders_order_changelist'),
                       {'action': action, '_selected_action': [o.pk for o in orders]}, follow=True)


@pytest.fixture
def staff(client, admin_user_account):
    client.force_login(admin_user_account)
    return client


@pytest.mark.django_db
class TestOrderAdminActions:
    def test_paid_orders_can_be_shipped_then_delivered(self, staff, user):
        order = Order.objects.create(user=user, status=Order.Status.PAID)

        run(staff, 'mark_shipped', order)
        assert Order.objects.get(pk=order.pk).status == Order.Status.SHIPPED

        run(staff, 'mark_delivered', order)
        assert Order.objects.get(pk=order.pk).status == Order.Status.DELIVERED

    def test_an_unpaid_order_is_not_shipped(self, staff, user):
        unpaid = Order.objects.create(user=user)

        response = run(staff, 'mark_shipped', unpaid)

        assert Order.objects.get(pk=unpaid.pk).is_pending
        assert '1 order(s) skipped' in response.content.decode()

    def test_shipping_emails_the_customer(self, staff, user, django_capture_on_commit_callbacks):
        from django.core import mail
        order = Order.objects.create(user=user, status=Order.Status.PAID)

        with django_capture_on_commit_callbacks(execute=True):
            run(staff, 'mark_shipped', order)

        assert [m.subject for m in mail.outbox] == [f'Your Online Shop order #{order.id} has shipped']
        assert mail.outbox[0].to == [user.email]
