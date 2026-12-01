from decimal import Decimal
from django.conf import settings
from .models import Category, DiscountCode, Product


def get_cart_summary(request):
    raw_cart = request.session.get('cart', {})
    prod_ids = [int(k) for k in raw_cart.keys() if str(k).isdigit()]
    products = Product.objects.select_related('category').filter(id__in=prod_ids, is_active=True)
    prod_map = {str(p.id): p for p in products}

    items = []
    subtotal = Decimal('0.00')
    count = 0
    cleaned_cart = {}

    for pid, qty in raw_cart.items():
        product = prod_map.get(str(pid))
        if product and product.stock > 0 and int(qty) > 0:
            clamped_qty = min(int(qty), product.stock)
            cleaned_cart[str(pid)] = clamped_qty
            line_total = product.price * clamped_qty
            subtotal += line_total
            count += clamped_qty
            items.append({
                'product': product,
                'quantity': clamped_qty,
                'line_total': line_total,
            })

    if cleaned_cart != raw_cart:
        request.session['cart'] = cleaned_cart
        request.session.modified = True

    promo = None
    discount_amount = Decimal('0.00')
    promo_warning = ''
    saved_code = request.session.get('promo_code', '').strip().upper()

    if saved_code and subtotal > Decimal('0.00'):
        coupon = DiscountCode.objects.filter(code=saved_code).first()
        if coupon:
            ok, msg = coupon.validate_for_subtotal(subtotal)
            if ok:
                promo = coupon
                discount_amount = coupon.calculate_discount(subtotal)
            else:
                promo_warning = msg
        else:
            request.session.pop('promo_code', None)

    discounted_subtotal = max(Decimal('0.00'), subtotal - discount_amount)
    cfg = settings.SHOP_CONFIG
    free_over = Decimal(str(cfg['free_over']))
    fee = Decimal(str(cfg['shipping_fee']))
    shipping = Decimal('0.00') if (subtotal == 0 or discounted_subtotal >= free_over) else fee

    return {
        'items': items,
        'count': count,
        'subtotal': subtotal,
        'promo': promo,
        'saved_code': saved_code,
        'promo_warning': promo_warning,
        'discount_amount': discount_amount,
        'discounted_subtotal': discounted_subtotal,
        'shipping': shipping,
        'total': discounted_subtotal + shipping,
        'free_over': free_over,
        'remaining_for_free': max(Decimal('0.00'), free_over - discounted_subtotal),
    }


def shop_context(request):
    return {
        'shop': settings.SHOP_CONFIG,
        'nav_categories': Category.objects.all(),
        'cart_summary': get_cart_summary(request),
    }
