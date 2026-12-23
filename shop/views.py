from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Exists, F, OuterRef, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.translation import gettext_lazy as _

from accounts.models import WishlistItem
from cart.forms import Add2CartForm
from orders.models import Order, OrderItem
from orders.services import expire_unpaid_orders
from shop.forms import ReviewForm
from shop.models import Category, Product, Review

PAGE_SIZE = 12

# ?sort= value -> (label, ordering). Anything else falls back to the first.
SORTS = {
    'name': (_('Name'), ('name',)),
    'price': (_('Price: low to high'), ('price', 'name')),
    '-price': (_('Price: high to low'), ('-price', 'name')),
    'newest': (_('Newest'), ('-created', 'name')),
    'rating': (_('Best rated'), (F('avg_rating').desc(nulls_last=True), 'name')),
}


def robots_txt(request):
    sitemap_url = request.build_absolute_uri(reverse('sitemap'))
    return render(request, 'robots.txt', {'sitemap_url': sitemap_url}, content_type='text/plain')


def home(request, slug=None):
    products = Product.objects.available().with_average_rating()
    categories = Category.objects.filter(is_sub=False).prefetch_related('sub_categories')
    category = None
    if slug:
        category = get_object_or_404(Category, slug=slug)
        # Products hang off sub-categories, so a top-level category shows its
        # children's products too. A subquery avoids duplicate rows for a
        # product filed under several of them.
        category_ids = [category.id, *category.sub_categories.values_list('id', flat=True)]
        products = products.filter(id__in=Product.objects.filter(category__in=category_ids).values('id'))
    query = request.GET.get('q', '').strip()[:100]
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    sort = request.GET.get('sort') if request.GET.get('sort') in SORTS else 'name'
    products = products.order_by(*SORTS[sort][1])
    page = Paginator(products, PAGE_SIZE).get_page(request.GET.get('page'))

    # Query string for links that keep the search and sort while changing page.
    keep = urlencode({k: v for k, v in (('q', query), ('sort', sort)) if v})
    return render(request, 'shop/home.html', {
        'products': page.object_list,
        'page': page,
        'categories': categories,
        'current_category': category,
        'query': query,
        'sort': sort,
        'sorts': [(key, label) for key, (label, _) in SORTS.items()],
        'keep': keep,
    })


def may_open_hidden(user, product):
    """Whether `user` may open the page of a product that is not on sale.

    It may be one that is not announced yet, so strangers get a 404. Staff can
    preview it, and customers can follow the links in their own account.
    """
    return user.is_authenticated and (
        user.is_staff
        or OrderItem.objects.filter(product=product, order__user=user).exists()
        or WishlistItem.objects.filter(product=product, user=user).exists()
        or Review.objects.filter(product=product, user=user).exists()
    )


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.with_average_rating().prefetch_related('category', 'images', 'options'), slug=slug,
    )
    if not product.status and not may_open_hidden(request.user, product):
        raise Http404
    review_form = ReviewForm()
    # Sold out? Units held by orders nobody paid for in time may be free again.
    if not product.in_stock and expire_unpaid_orders(product=product):
        product.refresh_from_db(fields=['stock'])

    if request.method == 'POST':
        if not request.user.is_authenticated:
            login_url = reverse('accounts:login')
            return redirect(f'{login_url}?{urlencode({"next": request.path})}')

        if Review.objects.filter(product=product, user=request.user).exists():
            messages.warning(request, 'You have already submitted a review for this product.', 'warning')
            return redirect('shop:product_detail', slug=slug)

        review_form = ReviewForm(request.POST)
        if review_form.is_valid():
            review = review_form.save(commit=False)
            review.product = product
            review.user = request.user
            review.save()
            messages.success(request, 'Thank you! Your review has been submitted.', 'success')
            return redirect('shop:product_detail', slug=slug)

    return render(request, 'shop/product_detail.html', {
        'product': product,
        'form': Add2CartForm(product=product),
        'reviews': product.reviews.select_related('user').annotate(verified_buyer=Exists(
            # A paid (or shipped, or delivered) order of this product by the reviewer.
            OrderItem.objects.filter(product=OuterRef('product'), order__user=OuterRef('user'),
                                     order__status__in=Order.PAID_STATUSES),
        )),
        'review_form': review_form,
        'in_wishlist': request.user.is_authenticated and WishlistItem.objects.filter(
            user=request.user, product=product).exists(),
    })
