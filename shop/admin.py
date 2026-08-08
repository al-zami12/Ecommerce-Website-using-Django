from django.contrib import admin
from shop.models import Category, Product, Review


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}


class ReviewInline(admin.TabularInline):  # ✅ Inline for Product page
    model = Review
    extra = 0
    readonly_fields = ('user', 'rating', 'comment', 'created_at')
    can_delete = True


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'status')
    prepopulated_fields = {'slug': ('name',)}
    list_filter = ('status', 'created')
    list_editable = ('price', 'status')
    raw_id_fields = ('category',)
    inlines = [ReviewInline]  # ✅ Add reviews inline

    actions = ('change_status',)

    @admin.action(description='Change status of selected products to active')
    def change_status(self, request, queryset):
        rows_count = queryset.update(status=True)
        self.message_user(request, f'{rows_count} product status(es) changed.')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('product', 'user', 'rating', 'created_at')
    list_filter = ('rating', 'created_at')
    # This user model authenticates by email; it has no `username` field.
    search_fields = ('product__name', 'user__email', 'comment')
    readonly_fields = ('created_at',)
    list_select_related = ('product', 'user')
