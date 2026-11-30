import uuid
from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models


class City(models.Model):
    name = models.CharField("город", max_length=80, unique=True)
    name_kk = models.CharField("название на казахском", max_length=80, blank=True)
    region = models.CharField("область", max_length=100, blank=True)
    kato_code = models.CharField("код КАТО", max_length=9, unique=True, null=True, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "Города"

    def __str__(self):
        return self.name


class Shop(models.Model):
    name = models.CharField("название", max_length=100)
    logo = models.ImageField("логотип", upload_to="shops/", blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="владелец")
    city = models.ForeignKey(City, on_delete=models.PROTECT, verbose_name="город")
    active = models.BooleanField("принимает заказы", default=True)
    delivery_fee = models.PositiveIntegerField(
        "доставка, ₸", blank=True, null=True, validators=[MaxValueValidator(1_000_000)],
    )
    delivery_terms = models.CharField("условия доставки", max_length=300, blank=True)
    social_links = models.JSONField(default=dict, db_default=models.Value({}, output_field=models.JSONField()), blank=True)
    delivery_days = models.JSONField(default=list, db_default=models.Value([], output_field=models.JSONField()), blank=True)
    delivery_windows = models.JSONField(default=list, db_default=models.Value([], output_field=models.JSONField()), blank=True)

    class Meta:
        verbose_name_plural = "Магазины"

    def __str__(self):
        return f"{self.name} · {self.city}"


class ShopApplication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "На рассмотрении"
        APPROVED = "approved", "Одобрена"
        REJECTED = "rejected", "Отклонена"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="заявитель")
    city = models.ForeignKey(City, on_delete=models.PROTECT, verbose_name="город")
    name = models.CharField("название магазина", max_length=100)
    status = models.CharField("статус", max_length=10, choices=Status, default=Status.PENDING)
    shop = models.ForeignKey(Shop, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="магазин")
    created_at = models.DateTimeField("создана", auto_now_add=True)
    decided_at = models.DateTimeField("решение принято", null=True, blank=True)

    class Meta:
        verbose_name = "заявка магазина"
        verbose_name_plural = "Заявки магазинов"
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["owner"], condition=models.Q(status="pending"), name="unique_pending_shop_application"),
        ]

    def __str__(self):
        return f"{self.name} · {self.city}"


class Product(models.Model):
    class Occasion(models.TextChoices):
        BIRTHDAY = "birthday", "День рождения"
        THANK_YOU = "thanks", "В знак благодарности"
        JUST_BECAUSE = "just-because", "Без повода"

    class Category(models.TextChoices):
        BOUQUETS = "bouquets", "Букеты"
        FLOWERS = "flowers", "Цветы"
        GIFTS = "gifts", "Подарки"
        SWEETS = "sweets", "Сладости"

    class Color(models.TextChoices):
        WHITE = "white", "Белый"
        CREAM = "cream", "Кремовый"
        PINK = "pink", "Розовый"
        RED = "red", "Красный"
        YELLOW = "yellow", "Жёлтый"
        ORANGE = "orange", "Оранжевый"
        PURPLE = "purple", "Фиолетовый"
        BLUE = "blue", "Голубой"
        GREEN = "green", "Зелёный"

    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, verbose_name="магазин")
    title = models.CharField("название", max_length=100)
    description = models.TextField("описание", max_length=1000)
    category = models.CharField("категория", choices=Category, max_length=12)
    price = models.PositiveIntegerField("цена, ₸")
    source_language = models.CharField(max_length=2, default="ru", db_default="ru")
    occasions = models.JSONField(default=list, db_default=models.Value([], output_field=models.JSONField()), blank=True)
    colors = models.JSONField(default=list, db_default=models.Value([], output_field=models.JSONField()), blank=True)
    stock = models.PositiveIntegerField(
        "доступно к заказу", blank=True, null=True, validators=[MaxValueValidator(1_000_000)],
    )
    image = models.ImageField("фотография", upload_to="products/", blank=True)
    model_url = models.URLField("HTTPS-ссылка на GLB", blank=True)
    active = models.BooleanField("опубликован", default=True)

    class Meta:
        verbose_name_plural = "Товары"
        constraints = [models.CheckConstraint(condition=models.Q(price__gt=0), name="positive_product_price")]

    def __str__(self):
        return self.title


class ProductTranslation(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=2)
    title = models.CharField(max_length=100)
    description = models.TextField(max_length=1000)
    source_title = models.CharField(max_length=100)
    source_description = models.TextField(max_length=1000)
    source_language = models.CharField(max_length=2)
    manual = models.BooleanField(default=False)

    def is_current(self, product):
        return (self.source_language, self.source_title, self.source_description) == (
            product.source_language, product.title, product.description,
        )

    class Meta:
        constraints = [models.UniqueConstraint(fields=["product", "language"], name="unique_product_translation_language")]


class ProductPhoto(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField("фотография", upload_to="products/")

    class Meta:
        ordering = ["pk"]


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Ожидает счёта"
        INVOICED = "invoiced", "Счёт выставлен"
        CONFIRMED = "confirmed", "Заказ подтверждён"
        PREPARING = "preparing", "Заказ собирают"
        OUT_FOR_DELIVERY = "delivering", "Заказ в доставке"
        DELIVERED = "delivered", "Заказ вручён"
        CANCELLED = "cancelled", "Заказ отменён"
        EXPIRED = "expired", "Срок ожидания счёта истёк"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_id = models.UUIDField(editable=False)
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT)
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    title = models.CharField(max_length=100)
    city = models.CharField(max_length=80)
    price = models.PositiveIntegerField()
    delivery_fee = models.PositiveIntegerField(null=True, blank=True)
    delivery_terms = models.CharField(max_length=300, blank=True)
    delivery_slot = models.CharField(max_length=24, db_default="", blank=True)
    postcard = models.CharField(max_length=250, db_default="", blank=True)
    phone = models.CharField(max_length=12)
    address = models.CharField(max_length=250)
    recipient_name = models.CharField(max_length=80, blank=True)
    recipient_phone = models.CharField(max_length=12, blank=True)
    note = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.NEW)
    invoice = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    invoice_due_at = models.DateTimeField(null=True, blank=True)
    invoiced_at = models.DateTimeField(null=True)
    confirmed_at = models.DateTimeField(null=True)
    preparing_at = models.DateTimeField(null=True)
    bouquet_photo_at = models.DateTimeField(null=True, blank=True)
    dispatched_at = models.DateTimeField(null=True)
    delivered_at = models.DateTimeField(null=True)
    cancelled_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Заказы"
        constraints = [models.UniqueConstraint(fields=["buyer", "request_id"], name="unique_order_request")]
        indexes = [
            models.Index(fields=["invoice_due_at"], condition=models.Q(status="new"), name="new_order_invoice_due_idx"),
        ]


class OrderBouquetPhoto(models.Model):
    order = models.OneToOneField(Order, primary_key=True, on_delete=models.CASCADE)
    content = models.BinaryField()


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    title = models.CharField(max_length=100)
    localized_titles = models.JSONField(default=dict, blank=True, db_default=models.Value({}, output_field=models.JSONField()))
    unit_price = models.PositiveIntegerField()
    quantity = models.PositiveSmallIntegerField()
    stock_reserved = models.BooleanField(default=False)

    class Meta:
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="unique_order_item_product"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1, quantity__lte=10), name="valid_order_item_quantity"),
        ]


class SignupConsent(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    revision = models.CharField(max_length=10)
    accepted_at = models.DateTimeField(auto_now_add=True)


class AuthRateWindow(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class MediaAsset(models.Model):
    name = models.CharField(max_length=255, primary_key=True)
    content = models.BinaryField()


class NotificationState(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    seen_at = models.DateTimeField()


class OrderReview(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="review")
    rating = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=800, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    photo_updated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(rating__range=(1, 5)), name="review_rating_range")]


class OrderReviewPhoto(models.Model):
    review = models.OneToOneField(OrderReview, on_delete=models.CASCADE, primary_key=True)
    content = models.BinaryField()
