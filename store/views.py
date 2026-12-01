import re
from decimal import Decimal, InvalidOperation
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from .context_processors import get_cart_summary
from .models import Category, ContactMessage, DiscountCode, Order, OrderItem, Product


def staff_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_staff:
            messages.error(request, "Please log in with an Admin account to manage products & orders.")
            return redirect('login')
        return view_func(request, *args, **kwargs)
    return _wrapped


def storefront(request):
    """Screen A: Storefront Catalog (/) with Category sidebar + Search Bar."""
    cat_slug = request.GET.get('cat', 'all').strip().lower()
    q = request.GET.get('q', '').strip()

    categories = Category.objects.all()
    active_category = None
    products = Product.objects.select_related('category').filter(is_active=True)

    if cat_slug and cat_slug != 'all':
        active_category = Category.objects.filter(slug=cat_slug).first()
        if active_category:
            products = products.filter(category=active_category)
        else:
            cat_slug = 'all'

    if q:
        products = products.filter(
            Q(name__icontains=q) |
            Q(brand__icontains=q) |
            Q(description__icontains=q) |
            Q(category__name__icontains=q)
        )

    return render(request, 'store/home.html', {
        'products': products,
        'categories': categories,
        'current_cat': cat_slug,
        'active_category': active_category,
        'query': q,
    })


def product_detail(request, slug):
    """Screen B: Product Detail (/product/<slug>/) with live stock counter."""
    product = get_object_or_404(Product.objects.select_related('category'), slug=slug, is_active=True)
    qty_choices = list(range(1, min(product.stock, 20) + 1)) if product.stock > 0 else []
    related = Product.objects.select_related('category').filter(is_active=True).exclude(pk=product.pk)[:3]
    return render(request, 'store/product_detail.html', {
        'product': product,
        'qty_choices': qty_choices,
        'related': related,
    })


def add_to_cart(request, slug):
    """Cart Assembly Phase: validates requested_qty <= product.stock, stores in session (works for guests & users)."""
    if request.method != 'POST':
        return redirect('product_detail', slug=slug)

    product = get_object_or_404(Product, slug=slug, is_active=True)
    if product.stock <= 0:
        messages.error(request, f"Sorry, {product.name} is currently Out of Stock.")
        return redirect('product_detail', slug=slug)

    try:
        requested_qty = max(1, int(request.POST.get('quantity', 1)))
    except ValueError:
        requested_qty = 1

    cart = request.session.get('cart', {})
    pid = str(product.id)
    current_in_cart = int(cart.get(pid, 0))
    desired_total = current_in_cart + requested_qty

    if desired_total > product.stock:
        available_more = max(0, product.stock - current_in_cart)
        if available_more == 0:
            messages.warning(request, f"You already have all {product.stock} available units of {product.name} in your cart.")
        else:
            messages.warning(request, f"Only {product.stock} left in stock — added {available_more} more to your cart.")
        cart[pid] = product.stock
    else:
        cart[pid] = desired_total
        messages.success(request, f"Added {requested_qty}x {product.name} to your cart! 🛍️")

    request.session['cart'] = cart
    request.session.modified = True

    if request.POST.get('action') == 'buy':
        return redirect('cart')
    return redirect('product_detail', slug=slug)


def cart_view(request):
    """Screen C: Shopping Cart (/cart/) accessible to both Guests and Registered Customers."""
    return render(request, 'store/cart.html')


def update_cart(request, pk):
    if request.method == 'POST':
        product = get_object_or_404(Product, pk=pk)
        cart = request.session.get('cart', {})
        pid = str(pk)
        delta = request.POST.get('delta')

        if delta == 'remove':
            cart.pop(pid, None)
        else:
            new_qty = int(cart.get(pid, 0)) + int(delta or 0)
            if new_qty <= 0:
                cart.pop(pid, None)
            elif new_qty > product.stock:
                cart[pid] = product.stock
                messages.warning(request, f"Maximum available stock for {product.name} is {product.stock}.")
            else:
                cart[pid] = new_qty

        request.session['cart'] = cart
        request.session.modified = True
    return redirect('cart')


def apply_promo(request):
    next_url = request.POST.get('next') or 'cart'
    if request.method == 'POST':
        action = request.POST.get('action', 'apply')
        if action == 'remove':
            request.session.pop('promo_code', None)
            request.session.modified = True
            messages.info(request, "Promo code removed.")
            return redirect(next_url)

        code = request.POST.get('code', '').strip().upper()
        coupon = DiscountCode.objects.filter(code=code).first()
        if not coupon:
            messages.error(request, f"'{code}' is not a valid promo code.")
            return redirect(next_url)

        summary = get_cart_summary(request)
        ok, msg = coupon.validate_for_subtotal(summary['subtotal'])
        if not ok:
            messages.error(request, msg)
            return redirect(next_url)

        request.session['promo_code'] = coupon.code
        request.session.modified = True
        messages.success(request, f"Promo code {coupon.code} applied! 🎉")
    return redirect(next_url)


def checkout_view(request):
    """Screen D: Checkout (/checkout/) with Atomic DB Transaction, Stock Lock, and Price Snapshotting."""
    summary = get_cart_summary(request)
    if not summary['items']:
        messages.info(request, "Your shopping cart is empty.")
        return redirect('cart')

    error = ''
    form_data = {
        'full_name': (request.user.first_name or request.user.username) if request.user.is_authenticated else '',
        'email': request.user.email if request.user.is_authenticated else '',
        'phone': '',
        'address': '',
        'note': '',
        'payment_method': 'Cash on Delivery',
    }

    if request.method == 'POST':
        form_data = {
            'full_name': request.POST.get('full_name', '').strip(),
            'email': request.POST.get('email', '').strip(),
            'phone': request.POST.get('phone', '').strip(),
            'address': request.POST.get('address', '').strip(),
            'note': request.POST.get('note', '').strip(),
            'payment_method': request.POST.get('payment_method', 'Cash on Delivery').strip(),
        }
        if form_data['payment_method'] not in ('Cash on Delivery', 'Card / Digital Payment'):
            form_data['payment_method'] = 'Cash on Delivery'

        if not form_data['full_name'] or not form_data['email'] or not form_data['phone'] or not form_data['address']:
            error = 'Please fill in Full Name, Email, Phone, and Shipping Address.'
        elif not re.match(r'^\S+@\S+\.\S+$', form_data['email']):
            error = 'Please enter a valid email address.'
        elif not re.match(r'^[+\d][\d\s-]{6,}$', form_data['phone']):
            error = 'Please enter a valid phone number (e.g. 012 345 678).'
        else:
            raw_cart = request.session.get('cart', {})
            prod_ids = sorted([int(k) for k in raw_cart.keys() if str(k).isdigit()])

            try:
                with transaction.atomic():
                    # Lock product rows inside atomic transaction to prevent race conditions / overselling
                    locked_products = {
                        p.id: p for p in Product.objects.select_for_update().filter(id__in=prod_ids, is_active=True)
                    }

                    verified_items = []
                    subtotal = Decimal('0.00')

                    for pid in prod_ids:
                        qty = int(raw_cart.get(str(pid), 0))
                        if qty <= 0:
                            continue
                        prod = locked_products.get(pid)
                        if not prod or prod.stock < qty:
                            avail = prod.stock if prod else 0
                            name = prod.name if prod else 'An item'
                            raise ValueError(f"Sorry! Only {avail} unit(s) of '{name}' left in stock. Please review your cart.")
                        line_total = prod.price * qty
                        subtotal += line_total
                        verified_items.append((prod, qty))

                    if not verified_items:
                        raise ValueError("Your cart has no available items.")

                    # Recompute promo & shipping on locked subtotal
                    discount_amount = Decimal('0.00')
                    applied_code = ''
                    saved_code = request.session.get('promo_code', '').strip().upper()
                    coupon = None
                    if saved_code:
                        coupon = DiscountCode.objects.select_for_update().filter(code=saved_code).first()
                        if coupon and coupon.validate_for_subtotal(subtotal)[0]:
                            discount_amount = coupon.calculate_discount(subtotal)
                            applied_code = coupon.code

                    discounted_subtotal = max(Decimal('0.00'), subtotal - discount_amount)
                    free_over = summary['free_over']
                    shipping = Decimal('0.00') if discounted_subtotal >= free_over else summary['shipping']
                    total = discounted_subtotal + shipping

                    order = Order.objects.create(
                        user=request.user if request.user.is_authenticated else None,
                        full_name=form_data['full_name'],
                        email=form_data['email'],
                        phone=form_data['phone'],
                        address=form_data['address'],
                        note=form_data['note'],
                        payment_method=form_data['payment_method'],
                        discount_code=applied_code,
                        discount_amount=discount_amount,
                        subtotal=subtotal,
                        shipping=shipping,
                        total=total,
                        status=Order.STATUS_PENDING,
                    )

                    for prod, qty in verified_items:
                        # Price Snapshotting: copies current prod.price at order creation
                        OrderItem.objects.create(
                            order=order,
                            product=prod,
                            product_name=prod.name,
                            price=prod.price,
                            quantity=qty,
                        )
                        # Atomic stock decrement
                        prod.stock = F('stock') - qty
                        prod.save(update_fields=['stock'])

                    if coupon and applied_code:
                        coupon.times_used = F('times_used') + 1
                        coupon.save(update_fields=['times_used'])

                # Clear session cart & remember order id for guest confirmation/tracking
                request.session['cart'] = {}
                request.session.pop('promo_code', None)
                recent_orders = request.session.get('recent_order_ids', [])
                recent_orders.append(order.id)
                request.session['recent_order_ids'] = recent_orders[-10:]
                request.session.modified = True

                return redirect('order_done', pk=order.pk)

            except ValueError as exc:
                error = str(exc)

    return render(request, 'store/checkout.html', {'error': error, 'form_data': form_data})


def order_done(request, pk):
    order = get_object_or_404(Order.objects.prefetch_related('items'), pk=pk)
    allowed = (
        (request.user.is_authenticated and (request.user.is_staff or order.user_id == request.user.id))
        or pk in request.session.get('recent_order_ids', [])
    )
    if not allowed:
        return redirect('track_order')
    return render(request, 'store/order_done.html', {'order': order})


def about_view(request):
    return render(request, 'store/about.html')


def contact_view(request):
    error = ''
    form_data = {
        'name': request.user.first_name if request.user.is_authenticated else '',
        'email': request.user.email if request.user.is_authenticated else '',
        'subject': '',
        'message': '',
    }
    if request.method == 'POST':
        form_data = {
            'name': request.POST.get('name', '').strip(),
            'email': request.POST.get('email', '').strip(),
            'subject': request.POST.get('subject', '').strip() or 'Skincare question',
            'message': request.POST.get('message', '').strip(),
        }
        if not form_data['name'] or not form_data['email'] or not form_data['message']:
            error = 'Please fill in your name, email, and message.'
        elif not re.match(r'^\S+@\S+\.\S+$', form_data['email']):
            error = 'Please enter a valid email address.'
        else:
            ContactMessage.objects.create(**form_data)
            messages.success(request, "Thank you! Your message has been sent to our team 💌")
            return redirect('contact')

    return render(request, 'store/contact.html', {'error': error, 'form_data': form_data})


def track_order_view(request):
    order_num = request.GET.get('order_id', '').strip().lstrip('#')
    phone = request.GET.get('phone', '').strip()
    searched = bool(order_num or phone)
    tracked_order = None
    error = ''

    if searched:
        if not order_num.isdigit():
            error = 'Enter a numeric order number (for example 1001).'
        else:
            pk = int(order_num) - 1000
            candidate = Order.objects.prefetch_related('items').filter(pk=pk).first()
            if candidate:
                if request.user.is_authenticated and (request.user.is_staff or candidate.user_id == request.user.id):
                    tracked_order = candidate
                elif pk in request.session.get('recent_order_ids', []):
                    tracked_order = candidate
                elif phone and re.sub(r'\D', '', candidate.phone) == re.sub(r'\D', '', phone):
                    tracked_order = candidate
                elif not phone:
                    error = 'Enter your checkout phone number to verify this order.'
            if not error and not tracked_order:
                error = 'No matching order found. Please check your Order # and Phone number.'

    user_orders = []
    if request.user.is_authenticated:
        user_orders = request.user.orders.prefetch_related('items').all()[:5]
    elif request.session.get('recent_order_ids'):
        user_orders = Order.objects.prefetch_related('items').filter(id__in=request.session['recent_order_ids'])[:5]

    return render(request, 'store/track_order.html', {
        'order_num': order_num,
        'phone': phone,
        'tracked_order': tracked_order,
        'error': error,
        'user_orders': user_orders,
    })


def login_view(request):
    error = ''
    admin_error = ''
    active_tab = request.GET.get('role', 'customer')

    if request.method == 'POST':
        role = request.POST.get('role', 'customer')
        active_tab = role

        if role == 'admin':
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '')
            user = authenticate(request, username=username, password=password)
            if user is not None and user.is_staff:
                # Preserve session cart across login
                saved_cart = dict(request.session.get('cart', {}))
                login(request, user)
                request.session['cart'] = saved_cart
                request.session.modified = True
                messages.success(request, f"Welcome back, {user.first_name or user.username}! 👑")
                return redirect('admin_dashboard')
            admin_error = 'Invalid admin username or password (default: admin / admin123).'
        else:
            name = request.POST.get('name', '').strip()
            email = request.POST.get('email', '').strip().lower()
            if not name or not re.match(r'^\S+@\S+\.\S+$', email):
                error = 'Enter your name and a valid email address.'
            else:
                saved_cart = dict(request.session.get('cart', {}))
                user, _ = User.objects.get_or_create(
                    username=email,
                    defaults={'email': email, 'first_name': name},
                )
                if user.first_name != name:
                    user.first_name = name
                    user.save(update_fields=['first_name'])
                login(request, user)
                # Seamlessly persist guest session cart into logged-in session
                request.session['cart'] = saved_cart
                request.session.modified = True
                # Link any guest orders placed in this browser session with matching email
                recent_ids = request.session.get('recent_order_ids', [])
                if recent_ids:
                    Order.objects.filter(id__in=recent_ids, user__isnull=True, email__iexact=email).update(user=user)
                messages.success(request, f"Welcome, {user.first_name}! Your cart is saved 💖")
                return redirect(request.GET.get('next') or 'account')

    return render(request, 'store/login.html', {
        'error': error,
        'admin_error': admin_error,
        'active_tab': active_tab,
    })


def logout_view(request):
    if request.method == 'POST':
        logout(request)
        messages.info(request, "You have been logged out. 🌸")
    return redirect('home')


@login_required
def account_view(request):
    orders = request.user.orders.prefetch_related('items').all()
    return render(request, 'store/account.html', {'orders': orders})


# ===== ADMIN CRUD DASHBOARD =====

@staff_required
def admin_dashboard(request):
    products = list(Product.objects.select_related('category').all())
    orders = Order.objects.prefetch_related('items').all()
    coupons = DiscountCode.objects.all()
    categories = Category.objects.all()
    stats = {
        'total': len(products),
        'optimal': sum(1 for p in products if p.stock > 5),
        'low': sum(1 for p in products if 0 < p.stock <= 5),
        'out': sum(1 for p in products if p.stock == 0),
        'value': sum((p.price * p.stock for p in products), Decimal('0.00')),
    }
    return render(request, 'store/admin_dashboard.html', {
        'stats': stats,
        'products': products,
        'orders': orders,
        'coupons': coupons,
        'categories': categories,
    })


@staff_required
def admin_product_form(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    categories = Category.objects.all()
    error = ''
    preset_images = [
        ('images/medicube-pdrn-serum.jpg', 'Medicube Pink Peptide Serum'),
        ('images/medicube-sun-cream.jpg', 'Medicube Tone Up Suncream'),
        ('images/medicube-exosome-shot.jpg', 'Medicube Exosome Shot'),
        ('images/medicube-capsule-cream.jpg', 'Medicube Capsule Cream'),
        ('images/anua-peach-serum.jpg', 'Anua Peach 70 Serum'),
        ('images/anua-niacinamide-serum.jpg', 'Anua Niacinamide 10 Serum'),
        ('images/anua-azelaic-serum.jpg', 'Anua Azelaic Acid Serum'),
    ]

    if request.method == 'POST':
        brand = request.POST.get('brand', '').strip()
        name = request.POST.get('name', '').strip()
        cat_id = request.POST.get('category')
        price_raw = request.POST.get('price', '').strip()
        stock_raw = request.POST.get('stock', '0').strip()
        size = request.POST.get('size', '30 ml').strip() or '30 ml'
        image_path = request.POST.get('image_path', '').strip() or 'images/medicube-pdrn-serum.jpg'
        tag = request.POST.get('tag', 'new in ✨').strip() or 'new in ✨'
        tag_color = request.POST.get('tag_color', '#ffe27a').strip() or '#ffe27a'
        description = request.POST.get('description', '').strip()
        how_to_use = request.POST.get('how_to_use', '').strip()
        featured = request.POST.get('featured') == 'on'
        is_active = request.POST.get('is_active') == 'on'
        uploaded_file = request.FILES.get('image_file')

        category = Category.objects.filter(pk=cat_id).first() or categories.first()
        try:
            price = Decimal(price_raw)
            stock = max(0, int(stock_raw))
            if price < 0:
                raise InvalidOperation()
        except (InvalidOperation, ValueError, TypeError):
            price = None
            stock = 0

        if not brand or not name or price is None or not description or not category:
            error = 'Please fill in Brand, Product Name, Category, valid Price, Stock, and Description.'
        else:
            if product is None:
                product = Product(
                    brand=brand,
                    name=name,
                    category=category,
                    price=price,
                    stock=stock,
                    size=size,
                    image_path=image_path,
                    tag=tag,
                    tag_color=tag_color,
                    description=description,
                    how_to_use=how_to_use or 'Apply gently to clean skin',
                    featured=featured,
                    is_active=is_active,
                )
            else:
                product.brand = brand
                product.name = name
                product.category = category
                product.price = price
                product.stock = stock
                product.size = size
                product.image_path = image_path
                product.tag = tag
                product.tag_color = tag_color
                product.description = description
                product.how_to_use = how_to_use or 'Apply gently to clean skin'
                product.featured = featured
                product.is_active = is_active

            if uploaded_file:
                product.image_file = uploaded_file

            product.save()
            messages.success(request, f"Saved '{product.name}' (Stock: {product.stock})! ✨")
            return redirect('admin_dashboard')

    return render(request, 'store/admin_product_form.html', {
        'product': product,
        'categories': categories,
        'preset_images': preset_images,
        'error': error,
    })


@staff_required
def admin_product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        name = product.name
        product.delete()
        messages.info(request, f"Deleted '{name}'.")
    return redirect('admin_dashboard')


@staff_required
def admin_product_stock(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == 'POST':
        mode = request.POST.get('mode', 'set')
        if mode == 'out':
            product.stock = 0
        else:
            try:
                product.stock = max(0, int(request.POST.get('stock', product.stock)))
            except ValueError:
                pass
        product.save(update_fields=['stock'])
        label = "Out of Stock (0)" if product.stock == 0 else f"{product.stock} in stock"
        messages.success(request, f"Updated {product.name} → {label}")
    return redirect('admin_dashboard')


@staff_required
def admin_order_status(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        new_status = request.POST.get('status')
        tracking_note = request.POST.get('tracking_note', '').strip()
        ok, msg = order.transition_to(new_status, tracking_note=tracking_note)
        if ok:
            if new_status == Order.STATUS_CANCELLED:
                messages.warning(request, f"Order #{order.display_number} Cancelled — product stock automatically restored! 🔄")
            else:
                messages.success(request, f"Order #{order.display_number} updated to '{order.get_status_display()}' 📦")
        else:
            messages.error(request, msg)
    return redirect('admin_dashboard')


@staff_required
def admin_coupon_create(request):
    if request.method == 'POST':
        code = request.POST.get('code', '').strip().upper()
        discount_type = request.POST.get('discount_type', 'percent')
        val_raw = request.POST.get('value', '').strip()
        min_raw = request.POST.get('min_subtotal', '0').strip() or '0'
        try:
            val = Decimal(val_raw)
            min_sub = Decimal(min_raw)
            if not code or val <= 0:
                raise InvalidOperation()
            DiscountCode.objects.update_or_create(
                code=code,
                defaults={
                    'discount_type': discount_type if discount_type in ('percent', 'fixed') else 'percent',
                    'value': val,
                    'min_subtotal': max(Decimal('0.00'), min_sub),
                    'active': True,
                }
            )
            messages.success(request, f"Promo code '{code}' saved! 🎟️")
        except (InvalidOperation, TypeError):
            messages.error(request, "Enter a valid promo code and discount value.")
    return redirect('admin_dashboard')


@staff_required
def admin_coupon_delete(request, pk):
    coupon = get_object_or_404(DiscountCode, pk=pk)
    if request.method == 'POST':
        coupon.delete()
        messages.info(request, "Promo code deleted.")
    return redirect('admin_dashboard')