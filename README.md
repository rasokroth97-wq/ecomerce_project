# Dewdrop Skincare — Django E-Commerce Web Application (Blueprint Edition)

Built to match the **Django E-Commerce Web Application — Project Design Blueprint**:
- **Inventory Integrity:** Integer `Product.stock` (`stock == 0` stays visible as **Out of Stock** with disabled Add to Cart), `requested_qty <= product.stock` enforcement, and `transaction.atomic()` + `select_for_update()` concurrency-safe stock deduction at checkout.
- **Guest & Registered Shopping:** Session-based cart (`request.session['cart']`) works immediately for guests without forced login and persists across login.
- **Price Snapshotting:** `OrderItem.price` copies the exact unit price at checkout.
- **Strict Order Lifecycle & Auto Stock Restoration:** `Pending` → `Paid` → `Shipped` → `Delivered` (plus `Cancelled`, which automatically restores `Product.stock` inside an atomic transaction).
- **Wireframe Screens & Admin CRUD:**
  - Storefront Catalog (`/`) with sidebar categories (`All`, `Serum`, `Cream`, `Suncream`) & navbar search
  - Product Detail (`/product/<slug>/`) with stock counter (`In Stock: X left`)
  - Shopping Cart (`/cart/`) table with unit price, `- / +` quantity stepper, subtotal, and remove button
  - Checkout (`/checkout/`) with shipping details, payment method radio (`Cash on Delivery` / `Card / Digital Payment`), and Order Summary
  - About (`/about/`), Contact (`/contact/`), Track Order (`/track/`), and Admin Login & CRUD Dashboard (`/login/` → `/dashboard/`) plus built-in Django Admin (`/admin/`).

## Quick Start
```bash
python -m pip install -r requirements.txt
python manage.py makemigrations store
python manage.py migrate
python manage.py seed_products
python manage.py runserver
```

## Admin Credentials
- **Username:** `admin`
- **Password:** `admin123`
