from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode

from accounts.models import WishlistItem
from cart.forms import Add2CartForm
from shop.forms import ReviewForm
from shop.models import Category, Product, Review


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
    return render(request, 'shop/home.html', {
        'products': products,
        'categories': categories,
        'current_category': category,
        'query': query,
    })


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.with_average_rating().prefetch_related('category'), slug=slug)
    review_form = ReviewForm()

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
        'form': Add2CartForm(),
        'reviews': product.reviews.select_related('user'),
        'review_form': review_form,
        'in_wishlist': request.user.is_authenticated and WishlistItem.objects.filter(
            user=request.user, product=product).exists(),
    })
