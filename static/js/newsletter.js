document.addEventListener('DOMContentLoaded', () => {
    const forms = document.querySelectorAll('form[data-newsletter-form]');
    if (!forms.length) return;

    const statusClasses = {
        subscribed: 'text-emerald-300',
        already_subscribed: 'text-amber-300',
        error: 'text-rose-300',
    };

    const setFeedback = (feedbackEl, status, message) => {
        if (!feedbackEl) return;
        feedbackEl.classList.remove(
            'hidden',
            'text-emerald-300',
            'text-amber-300',
            'text-rose-300'
        );
        feedbackEl.classList.add(statusClasses[status] || statusClasses.error);
        feedbackEl.textContent = message;
    };

    forms.forEach((form) => {
        form.addEventListener('submit', async (event) => {
            event.preventDefault();

            const emailInput = form.querySelector('input[name="email"]');
            const submitBtn = form.querySelector('button[type="submit"]');
            const btnLabel = form.querySelector('[data-btn-label]');
            const feedbackEl = form.querySelector('[data-newsletter-feedback]');

            if (emailInput && !emailInput.checkValidity()) {
                setFeedback(feedbackEl, 'error', 'Please enter a valid email address.');
                emailInput.focus();
                return;
            }

            const originalLabel = btnLabel ? btnLabel.textContent : '';
            if (submitBtn) submitBtn.disabled = true;
            if (btnLabel) btnLabel.textContent = 'Subscribing...';

            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    body: new FormData(form),
                    headers: {
                        'X-Requested-With': 'XMLHttpRequest',
                        'Accept': 'application/json',
                    },
                    credentials: 'same-origin',
                });

                let data = {};
                try {
                    data = await response.json();
                } catch (_) {
                    data = {};
                }

                if (response.ok && data.ok) {
                    const status = data.status === 'already_subscribed' ? 'already_subscribed' : 'subscribed';
                    setFeedback(feedbackEl, status, data.message || 'Thank you for subscribing!');
                    if (status === 'subscribed' && emailInput) {
                        emailInput.value = '';
                    }
                } else {
                    setFeedback(
                        feedbackEl,
                        'error',
                        data.message || 'Unable to subscribe right now. Please check your email and try again.'
                    );
                }
            } catch (_) {
                setFeedback(
                    feedbackEl,
                    'error',
                    'Network error while subscribing. Please try again shortly.'
                );
            } finally {
                if (submitBtn) submitBtn.disabled = false;
                if (btnLabel) btnLabel.textContent = originalLabel || 'Subscribe';
            }
        });
    });
});
