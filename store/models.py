from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import F
from django.templatetags.static import static
from django.utils import timezone
from django.utils.text import slugify


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['id']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Product(models.Model):
    brand = models.CharField(max_length=80)
    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='products')
    price = models.DecimalField(max_digits=8, decimal_places=2)
    stock = models.PositiveIntegerField(default=10, help_text="Set to 0 to mark product as Out of Stock")
    is_active = models.BooleanField(default=True, help_text="Uncheck to hide from storefront")
    featured = models.BooleanField(default=False)
    size = models.CharField(max_length=40, default='30 ml')
    image_file = models.FileField(upload_to='products/', blank=True, null=True)
    image_path = models.CharField(max_length=255, blank=True, default='images/medicube-pdrn-serum.jpg')
    tag = models.CharField(max_length=40, default='best seller ✨')
    tag_color = models.CharField(max_length=20, default='#ffe27a')
    description = models.TextField()
    how_to_use = models.TextField(blank=True, default='Apply gently to clean skin')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-featured', 'id']

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(f"{self.brand}-{self.name}") or "product"
            slug = base_slug
            idx = 2
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{idx}"
                idx += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.brand} — {self.name} (Stock: {self.stock})"

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def display_image_url(self):
        if self.image_file:
            return self.image_file.url
        if self.image_path:
            if self.image_path.startswith(('http://', 'https://', '/')):
                return self.image_path
            return static(self.image_path)
        return static('images/medicube-pdrn-serum.jpg')

    @property
    def usage_steps(self):
        return [line.strip() for line in self.how_to_use.splitlines() if line.strip()]

    @property
    def tilt_deg(self):
        return -6 if (self.id or 0) % 2 else 5


class DiscountCode(models.Model):
    DISCOUNT_TYPE_CHOICES = [
        ('percent', 'Percentage (%)'),
        ('fixed', 'Fixed Amount ($)'),
    ]

    code = models.CharField(max_length=32, unique=True)
    discount_type = models.CharField(max_length=10, choices=DISCOUNT_TYPE_CHOICES, default='percent')
    value = models.DecimalField(max_digits=8, decimal_places=2)
    min_subtotal = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0.00'))
    active = models.BooleanField(default=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    times_used = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.code

    @property
    def badge_label(self):
        return f"{self.value:g}% OFF" if self.discount_type == 'percent' else f"${self.value:.2f} OFF"

    def validate_for_subtotal(self, subtotal):
        if not self.active:
            return False, "This promo code is no longer active."
        if self.valid_until and timezone.now() > self.valid_until:
            return False, "This promo code has expired."
        if self.usage_limit is not None and self.times_used >= self.usage_limit:
            return False, "This promo code has reached its usage limit."
        if subtotal < self.min_subtotal:
            return False, f"Add ${self.min_subtotal - subtotal:.2f} more to use {self.code}."
        return True, ""

    def calculate_discount(self, subtotal):
        if subtotal <= Decimal('0.00'):
            return Decimal('0.00')
        if self.discount_type == 'percent':
            disc = ((subtotal * self.value) / Decimal('100')).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        else:
            disc = self.value
        return min(subtotal, disc)


class Order(models.Model):
    STATUS_PENDING = 'pending'
    STATUS_PAID = 'paid'
    STATUS_SHIPPED = 'shipped'
    STATUS_DELIVERED = 'delivered'
    STATUS_CANCELLED = 'cancelled'

    STATUS_CHOICES = [
        (STATUS_PENDING, 'Pending (awaiting payment)'),
        (STATUS_PAID, 'Paid (verified)'),
        (STATUS_SHIPPED, 'Shipped (dispatched)'),
        (STATUS_DELIVERED, 'Delivered (completed)'),
        (STATUS_CANCELLED, 'Cancelled (stock restored)'),
    ]

    ALLOWED_TRANSITIONS = {
        STATUS_PENDING: {STATUS_PAID, STATUS_CANCELLED},
        STATUS_PAID: {STATUS_SHIPPED, STATUS_CANCELLED},
        STATUS_SHIPPED: {STATUS_DELIVERED, STATUS_CANCELLED},
        STATUS_DELIVERED: set(),
        STATUS_CANCELLED: set(),
    }

    PAYMENT_CHOICES = [
        ('Cash on Delivery', 'Cash on Delivery'),
        ('Card / Digital Payment', 'Card / Digital Payment'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    full_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=40)
    address = models.TextField()
    note = models.CharField(max_length=255, blank=True)
    tracking_note = models.CharField(max_length=255, blank=True)
    payment_method = models.CharField(max_length=60, choices=PAYMENT_CHOICES, default='Cash on Delivery')
    discount_code = models.CharField(max_length=32, blank=True)
    discount_amount = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal('0.00'))
    subtotal = models.DecimalField(max_digits=9, decimal_places=2)
    shipping = models.DecimalField(max_digits=9, decimal_places=2)
    total = models.DecimalField(max_digits=9, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
    stock_restored = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    @property
    def display_number(self):
        return 1000 + self.id

    @property
    def lifecycle_step(self):
        mapping = {
            self.STATUS_PENDING: 1,
            self.STATUS_PAID: 2,
            self.STATUS_SHIPPED: 3,
            self.STATUS_DELIVERED: 4,
            self.STATUS_CANCELLED: 0,
        }
        return mapping.get(self.status, 1)

    def transition_to(self, new_status, tracking_note=None):
        """Enforces strict state machine and restores stock if moved to Cancelled."""
        if new_status == self.status:
            if tracking_note is not None:
                self.tracking_note = tracking_note
                self.save(update_fields=['tracking_note', 'updated_at'])
            return True, "Status unchanged."

        allowed = self.ALLOWED_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            return False, f"Invalid transition: cannot move from {self.get_status_display()} to {dict(self.STATUS_CHOICES).get(new_status)}."

        with transaction.atomic():
            locked_order = Order.objects.select_for_update().get(pk=self.pk)
            locked_order.status = new_status
            if tracking_note is not None:
                locked_order.tracking_note = tracking_note

            if new_status == self.STATUS_CANCELLED and not locked_order.stock_restored:
                for item in locked_order.items.select_related('product').all():
                    if item.product_id:
                        Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)
                        log_stock(item.product, item.quantity, StockMovement.REASON_CANCEL, order=locked_order)
                locked_order.stock_restored = True

            locked_order.save(update_fields=['status', 'tracking_note', 'stock_restored', 'updated_at'])
            self.status = locked_order.status
            self.tracking_note = locked_order.tracking_note
            self.stock_restored = locked_order.stock_restored
        return True, "Order status updated."

    def save(self, *args, **kwargs):
        # Ensure Django Admin list_editable / form edits to Cancelled also restore stock safely
        if self.pk:
            prev = Order.objects.filter(pk=self.pk).values('status', 'stock_restored').first()
            if (prev and prev['status'] != self.STATUS_CANCELLED and self.status == self.STATUS_CANCELLED
                    and not prev['stock_restored'] and not self.stock_restored):
                with transaction.atomic():
                    for item in self.items.select_related('product').all():
                        if item.product_id:
                            Product.objects.filter(pk=item.product_id).update(stock=F('stock') + item.quantity)
                            log_stock(item.product, item.quantity, StockMovement.REASON_CANCEL, order=self)
                    self.stock_restored = True
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order #{self.display_number} ({self.full_name})"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=160)
    price = models.DecimalField(max_digits=8, decimal_places=2, help_text="Snapshotted unit price at order time")
    quantity = models.PositiveIntegerField(default=1)

    @property
    def line_total(self):
        return self.price * Decimal(self.quantity)


class ContactMessage(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=160, default='Skincare question')
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.subject} — {self.name}"


class Review(models.Model):
    """Table 6: customer rating + comment for a product."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviews')
    name = models.CharField(max_length=120)
    rating = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    is_approved = models.BooleanField(default=True, help_text="Uncheck to hide this review from the storefront")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} rated {self.product.name} {self.rating}/5"


class StockMovement(models.Model):
    """Table 7: inventory ledger. One row for every change to Product.stock."""
    REASON_SALE = 'sale'
    REASON_CANCEL = 'cancel'
    REASON_RESTOCK = 'restock'
    REASON_ADJUST = 'adjust'
    REASON_CHOICES = [
        (REASON_SALE, 'Sold in an order'),
        (REASON_CANCEL, 'Returned from a cancelled order'),
        (REASON_RESTOCK, 'Restocked by admin'),
        (REASON_ADJUST, 'Manual adjustment'),
    ]

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='movements')
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True, related_name='stock_movements')
    change = models.IntegerField(help_text="Negative = units removed, positive = units added")
    stock_after = models.PositiveIntegerField(help_text="Stock level right after this change")
    reason = models.CharField(max_length=20, choices=REASON_CHOICES)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='stock_movements')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        sign = '+' if self.change > 0 else ''
        return f"{self.product.name}: {sign}{self.change} (now {self.stock_after})"


def log_stock(product, change, reason, order=None, user=None, note=''):
    """Write one StockMovement row, reading the product's real stock from the database."""
    product.refresh_from_db(fields=['stock'])
    return StockMovement.objects.create(
        product=product, order=order, change=change, stock_after=product.stock,
        reason=reason, created_by=user, note=note,
    )