from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from .models import City, Order, OrderItem, OrderReview, Product, ProductPhoto, Shop, ShopApplication

admin.site.site_header = "Флоривея · управление площадкой"
admin.site.register(City)
class ProductPhotoInline(admin.TabularInline):
    model = ProductPhoto
    extra = 0


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    exclude = ["model_url"]
    readonly_fields = ["stock"]

    def save_model(self, request, obj, form, change):
        if change:
            obj.stock = Product.objects.select_for_update().values_list("stock", flat=True).get(pk=obj.pk)
        super().save_model(request, obj, form, change)

    inlines = [ProductPhotoInline]


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "owner", "active"]
    search_fields = ["name", "owner__username"]
    autocomplete_fields = ["owner"]


@admin.register(ShopApplication)
class ShopApplicationAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "owner", "status", "created_at"]
    list_filter = ["status", "city"]
    search_fields = ["name", "owner__username"]
    readonly_fields = ["name", "owner", "city", "status", "shop", "created_at", "decided_at"]
    actions = ["approve", "reject"]

    def has_add_permission(self, request):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        if not request.user.has_perm("marketplace.add_shop"):
            actions.pop("approve", None)
        return actions

    @admin.action(description="Одобрить заявки и создать магазины", permissions=["change"])
    @transaction.atomic
    def approve(self, request, queryset):
        pending = queryset.filter(status=ShopApplication.Status.PENDING)
        owner_ids = list(pending.values_list("owner_id", flat=True))
        owners = get_user_model().objects.filter(pk__in=owner_ids).select_for_update().order_by("pk")
        list(owners.values_list("pk", flat=True))
        pending = pending.select_for_update().order_by("pk")
        count = 0
        for application in pending:
            matching = Shop.objects.filter(owner=application.owner, city=application.city, name=application.name)
            application.shop = matching.first() or Shop.objects.create(
                owner=application.owner, city=application.city, name=application.name,
            )
            application.status = ShopApplication.Status.APPROVED
            application.decided_at = timezone.now()
            application.save(update_fields=["status", "shop", "decided_at"])
            count += 1
        self.message_user(request, f"Одобрено заявок: {count}.")

    @admin.action(description="Отклонить заявки", permissions=["change"])
    def reject(self, request, queryset):
        count = queryset.filter(status=ShopApplication.Status.PENDING).update(
            status=ShopApplication.Status.REJECTED, decided_at=timezone.now(),
        )
        self.message_user(request, f"Отклонено заявок: {count}.")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    fields = readonly_fields = ["product", "title", "unit_price", "quantity"]
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    inlines = [OrderItemInline]
    list_display = ["id", "shop", "title", "status", "created_at"]
    list_filter = ["status", "shop"]
    readonly_fields = [field.name for field in Order._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(OrderReview)
class OrderReviewAdmin(admin.ModelAdmin):
    list_display = ["order", "rating", "created_at"]
    list_filter = ["rating"]
    search_fields = ["comment"]
    readonly_fields = ["order", "rating", "comment", "created_at", "photo_updated_at"]

    def has_add_permission(self, request):
        return False
