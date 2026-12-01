from django.contrib import admin
from .models import Category, ContactMessage, DiscountCode, Order, OrderItem, Product


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'brand', 'category', 'price', 'stock', 'is_active', 'featured')
    list_filter = ('category', 'brand', 'is_active', 'featured')
    list_editable = ('price', 'stock', 'is_active', 'featured')
    prepopulated_fields = {'slug': ('brand', 'name')}
    search_fields = ('name', 'brand', 'description')


@admin.register(DiscountCode)
class DiscountCodeAdmin(admin.ModelAdmin):
    list_display = ('code', 'discount_type', 'value', 'min_subtotal', 'active', 'times_used')
    list_editable = ('active', 'value', 'min_subtotal')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('product_name', 'price', 'quantity')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('display_number', 'full_name', 'email', 'phone', 'payment_method', 'total', 'status', 'created_at')
    list_filter = ('status', 'payment_method', 'created_at')
    list_editable = ('status',)
    inlines = [OrderItemInline]


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('subject', 'name', 'email', 'created_at')
