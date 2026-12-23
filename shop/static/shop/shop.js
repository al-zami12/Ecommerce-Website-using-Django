// The shop's own scripts. In a file rather than in the pages because the
// Content-Security-Policy (django_online_shop/middleware.py) blocks inline ones.

// <select data-autosubmit>: send the form as soon as a choice is made.
document.addEventListener('change', event => {
    if (event.target.matches('[data-autosubmit]')) event.target.form.submit();
});

// <form data-confirm="Delete this address?">: ask first.
document.addEventListener('submit', event => {
    const question = event.target.dataset.confirm;
    if (question && !window.confirm(question)) event.preventDefault();
});

// <div data-height="42.50">: the sales chart's bars and their labels, in percent.
document.querySelectorAll('[data-height]').forEach(element => {
    element.style.height = `${element.dataset.height}%`;
});
document.querySelectorAll('[data-above]').forEach(element => {
    element.style.bottom = `calc(${element.dataset.above}% + 6px)`;
});

// Saving a payment method: brand and expiry only apply to cards, so hide them
// for bKash, Nagad and Rocket.
document.querySelectorAll('[data-payment-method-form]').forEach(form => {
    const kind = form.querySelector('#id_kind');
    const cardOnly = ['#id_brand', '#id_exp_month', '#id_exp_year'].map(id => form.querySelector(id).closest('.mb-3'));
    const sync = () => cardOnly.forEach(element => { element.hidden = kind.value !== 'card'; });
    kind.addEventListener('change', sync);
    sync();
});
