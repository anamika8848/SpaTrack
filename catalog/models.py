from decimal import Decimal
from django.db import models


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    icon = models.CharField(max_length=50, default='bi-flower1', help_text='Bootstrap Icon class')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Service Category'
        verbose_name_plural = 'Service Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Service(models.Model):
    service_code = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=150)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='services')
    description = models.TextField()
    duration_minutes = models.PositiveIntegerField(help_text='Duration in minutes (e.g. 30, 60, 90)')
    original_price = models.DecimalField(max_digits=10, decimal_places=2, help_text='MRP')
    offer_price = models.DecimalField(max_digits=10, decimal_places=2, help_text='Selling / Offer price before tax')
    tax_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('18.00'), help_text='Applicable GST / Tax %')
    image = models.ImageField(upload_to='services/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Service'
        verbose_name_plural = 'Services'
        ordering = ['category', 'name']

    def __str__(self):
        return f"{self.name} ({self.duration_minutes} mins - ₹{self.offer_price})"

    @property
    def discount_amount(self):
        if self.original_price and self.offer_price and self.original_price > self.offer_price:
            return self.original_price - self.offer_price
        return Decimal('0.00')

    @property
    def discount_percent(self):
        if self.original_price and self.original_price > Decimal('0.00'):
            disc = self.discount_amount
            return round((disc / self.original_price) * 100, 1)
        return Decimal('0.0')

    @property
    def tax_amount(self):
        return round((self.offer_price * self.tax_percentage) / Decimal('100.00'), 2)

    @property
    def total_price_with_tax(self):
        return self.offer_price + self.tax_amount

    def save(self, *args, **kwargs):
        if not self.service_code:
            last_srv = Service.objects.order_by('-id').first()
            next_id = (last_srv.id + 1) if last_srv else 1
            self.service_code = f"SRV-{next_id:04d}"
        super().save(*args, **kwargs)


class Package(models.Model):
    package_code = models.CharField(max_length=20, unique=True, editable=False)
    name = models.CharField(max_length=150)
    description = models.TextField()
    services = models.ManyToManyField(Service, related_name='packages')
    package_price = models.DecimalField(max_digits=10, decimal_places=2, help_text='Special Package Offer Price')
    validity_days = models.PositiveIntegerField(default=30, help_text='Validity period in days')
    image = models.ImageField(upload_to='packages/', blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Package'
        verbose_name_plural = 'Packages'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} (₹{self.package_price})"

    @property
    def total_duration_minutes(self):
        return sum(s.duration_minutes for s in self.services.all())

    @property
    def original_price_sum(self):
        return sum((s.offer_price for s in self.services.all()), Decimal('0.00'))

    @property
    def package_discount(self):
        orig = self.original_price_sum
        if orig > self.package_price:
            return orig - self.package_price
        return Decimal('0.00')

    def save(self, *args, **kwargs):
        if not self.package_code:
            last_pkg = Package.objects.order_by('-id').first()
            next_id = (last_pkg.id + 1) if last_pkg else 1
            self.package_code = f"PKG-{next_id:04d}"
        super().save(*args, **kwargs)
