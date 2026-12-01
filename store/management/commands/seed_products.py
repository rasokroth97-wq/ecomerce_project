from decimal import Decimal
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from store.models import Category, DiscountCode, Product

CATEGORIES = [
    ('Serum', 'serum'),
    ('Cream', 'cream'),
    ('Suncream', 'suncream'),
]

INITIAL_PRODUCTS = [
    dict(
        brand='Medicube', name='PDRN Pink Peptide Serum', slug='medicube-pdrn-pink-peptide-serum',
        category_slug='serum', price='24.00', stock=15, size='30 ml',
        image_path='images/medicube-pdrn-serum.jpg', tag='best seller ✨', tag_color='#ffe27a', featured=True,
        description='A rosy dropper serum with 1% PDRN (sodium DNA) and a 5-type peptide complex for a glowing, firm-looking finish.',
        how_to_use='Morning or evening, after toner\nPress 2 to 3 drops into clean skin\nFollow with cream and suncream by day',
    ),
    dict(
        brand='Medicube', name='PDRN Pink Tone Up Suncream', slug='medicube-pdrn-pink-tone-up-suncream',
        category_slug='suncream', price='22.00', stock=12, size='50 ml',
        image_path='images/medicube-sun-cream.jpg', tag='SPF 50+ ☀️', tag_color='#ffc2d6', featured=True,
        description='A pink tone-up suncream, SPF 50+ PA++++, with PDRN and glutathione for radiant-looking skin.',
        how_to_use='Last step of your morning routine\nTwo finger-lengths for face and neck\nReapply every 2 hours outdoors',
    ),
    dict(
        brand='Medicube', name='PDRN Pink Collagen Capsule Cream', slug='medicube-pdrn-pink-collagen-capsule-cream',
        category_slug='cream', price='30.00', stock=8, size='55 g',
        image_path='images/medicube-capsule-cream.jpg', tag='so pretty 💖', tag_color='#ffe27a', featured=True,
        description='A jelly cream full of pink capsules, made with PDRN and 5% niacinamide.',
        how_to_use='Morning and evening\nScoop a pea-sized amount with the spatula\nPress into skin, do not rub',
    ),
    dict(
        brand='Anua', name='Peach 70 Niacin Serum', slug='anua-peach-70-niacin-serum',
        category_slug='serum', price='22.00', stock=18, size='30 ml',
        image_path='images/anua-peach-serum.jpg', tag='peachy 🍑', tag_color='#ffd0b0', featured=True,
        description='A soft pink peach serum with niacinamide for an easy, glowy daily routine.',
        how_to_use='Morning or evening\n2 to 3 drops on the face\nLayer under moisturizer',
    ),
    dict(
        brand='Medicube', name='PDRN Pink Collagen Exosome Shot 2000', slug='medicube-pdrn-pink-collagen-exosome-shot-2000',
        category_slug='serum', price='38.00', stock=4, size='30 ml',
        image_path='images/medicube-exosome-shot.jpg', tag='low stock 👑', tag_color='#d9c7ff', featured=False,
        description='A pump-bottle booster with PDRN, collagen and exosome for your most glam skincare days.',
        how_to_use='Pump once or twice onto clean skin\nPat in gently with your palms\nUse after toner, before cream',
    ),
    dict(
        brand='Anua', name='Niacinamide 10 + TXA 4 Serum', slug='anua-niacinamide-10-txa-4-serum',
        category_slug='serum', price='20.00', stock=0, size='30 ml',
        image_path='images/anua-niacinamide-serum.jpg', tag='popular 🌸', tag_color='#ffb3cc', featured=True,
        description='A bright pink serum with 10% niacinamide and 4% TXA for a clear, even-looking tone.',
        how_to_use='Morning or evening\n2 to 3 drops on the face\nPatch test first, and wear suncream by day',
    ),
    dict(
        brand='Anua', name='Azelaic Acid 10 + Hyaluron Redness Soothing Serum', slug='anua-azelaic-acid-10-hyaluron-serum',
        category_slug='serum', price='22.00', stock=9, size='30 ml',
        image_path='images/anua-azelaic-serum.jpg', tag='calm skin 🌿', tag_color='#c8f0d6', featured=False,
        description='A fresh green serum with 10% azelaic acid and hyaluronic acid to soothe the look of redness.',
        how_to_use='Morning or evening\n2 to 3 drops on the face\nPatch test first, and wear suncream by day',
    ),
]

INITIAL_COUPONS = [
    dict(code='GLOW10', discount_type='percent', value=Decimal('10.00'), min_subtotal=Decimal('0.00'), active=True),
    dict(code='PINK5', discount_type='fixed', value=Decimal('5.00'), min_subtotal=Decimal('25.00'), active=True),
]


class Command(BaseCommand):
    help = 'Seeds Dewdrop categories, products with live stock counts, promo codes, and admin account'

    def handle(self, *args, **options):
        cat_map = {}
        for name, slug in CATEGORIES:
            cat, _ = Category.objects.get_or_create(slug=slug, defaults={'name': name})
            cat_map[slug] = cat

        for item in INITIAL_PRODUCTS:
            data = dict(item)
            cat_slug = data.pop('category_slug')
            data['category'] = cat_map[cat_slug]
            obj, created = Product.objects.update_or_create(
                slug=data['slug'],
                defaults=data,
            )
            self.stdout.write(f"{'Created' if created else 'Updated'}: {obj}")

        for c in INITIAL_COUPONS:
            DiscountCode.objects.update_or_create(code=c['code'], defaults=c)

        admin_user, created = User.objects.get_or_create(
            username='admin',
            defaults={
                'email': 'admin@dewdropskincare.com',
                'first_name': 'Dewdrop Admin',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        if created:
            admin_user.set_password('admin123')
            admin_user.save()
            self.stdout.write("Created Admin user: admin / admin123")
