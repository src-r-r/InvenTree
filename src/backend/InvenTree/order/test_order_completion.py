from django.test import TestCase
from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from stock.models import StockItem
from order.models import SalesOrder, SalesOrderLineItem
from part.models import Part

class TestStockOverselling(TestCase):
    def setUp(self):
        # Create a user and obtain an authentication token
        self.user = User.objects.create_user(username='testuser', password='testpassword')
        self.token = Token.objects.get(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')

        # Create a part
        self.part = Part.objects.create(name='Milk', description='Fresh milk')

        # Create stock item for the part
        self.stock_item = StockItem.objects.create(part=self.part, quantity=1)

    def test_concurrent_purchases(self):
        """Test concurrent purchases to ensure proper stock allocation and handling."""
        # Bob adds the milk to his cart
        so_bob = SalesOrder.objects.create(reference='SO001', customer_name='Bob')
        soli_bob = SalesOrderLineItem.objects.create(order=so_bob, part=self.part, quantity=1)

        # Alice adds the same milk to her cart
        so_alice = SalesOrder.objects.create(reference='SO002', customer_name='Alice')
        soli_alice = SalesOrderLineItem.objects.create(order=so_alice, part=self.part, quantity=1)

        # Alice completes her order first
        so_alice.status = 30  # COMPLETED status
        so_alice.save()
        self.assertEqual(self.stock_item.quantity, 0)

        # Bob attempts to complete his order
        so_bob.status = 30  # COMPLETED status
        with self.assertRaises(ValidationError):
            so_bob.save()

        # Verify that Bob's order was not completed and stock remains depleted
        self.assertEqual(so_bob.status, SalesOrder.PENDING)
        self.assertEqual(self.stock_item.quantity, 0)

    def test_real_time_cart_validation(self):
        """Test real-time cart validation to ensure items are removed from the cart if no longer available."""
        # Bob adds milk to his cart
        so_bob = SalesOrder.objects.create(reference='SO003', customer_name='Bob')
        soli_bob = SalesOrderLineItem.objects.create(order=so_bob, part=self.part, quantity=1)

        # Alice completes her order first, depleting the stock
        so_alice = SalesOrder.objects.create(reference='SO004', customer_name='Alice')
        soli_alice = SalesOrderLineItem.objects.create(order=so_alice, part=self.part, quantity=1)
        so_alice.status = 30  # COMPLETED status
        so_alice.save()

        # Bob tries to proceed with checkout, real-time validation should remove the milk from his cart
        response = self.client.get(f'/api/order/salesorder/{so_bob.pk}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data['lines']), 0)

        # Verify that Bob's cart is now empty due to stock unavailability
        so_bob.refresh_from_db()
        self.assertEqual(so_bob.lines.count(), 0)