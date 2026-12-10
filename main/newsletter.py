import logging
from typing import Optional, Tuple

import resend
from django.conf import settings
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from resend.exceptions import ResendError

from .models import NewsletterSubscriber

logger = logging.getLogger(__name__)


def _extract_id(response) -> Optional[str]:
    if isinstance(response, dict):
        return response.get('id')
    return getattr(response, 'id', None)


def _get_resend_api_key() -> str:
    return (getattr(settings, 'RESEND_API_KEY', '') or '').strip()


def _get_site_url() -> str:
    domain = (getattr(settings, 'SITE_NAME', 'churcharisenetwork.com.ng') or 'churcharisenetwork.com.ng').strip()
    if not domain.startswith('http://') and not domain.startswith('https://'):
        domain = f'https://{domain}'
    return domain.rstrip('/')


def sync_contact_to_resend(email: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Create or update a global Resend contact and assign it to the configured newsletter segment.
    Returns (synced, contact_id, error_message).
    """
    api_key = _get_resend_api_key()
    if not api_key:
        logger.warning('RESEND_API_KEY is not configured; skipping Resend contact sync for %s', email)
        return False, None, 'RESEND_API_KEY is not configured'

    resend.api_key = api_key
    segment_id = (getattr(settings, 'RESEND_NEWSLETTER_SEGMENT_ID', '') or '').strip()

    create_params: resend.Contacts.CreateParams = {
        'email': email,
        'unsubscribed': False,
    }
    if segment_id:
        create_params['segments'] = [{'id': segment_id}]

    try:
        response = resend.Contacts.create(create_params)
        contact_id = _extract_id(response)
        return True, contact_id, None
    except ResendError as create_error:
        logger.info('Resend Contacts.create failed for %s (%s); attempting update fallback', email, create_error)
        try:
            updated = resend.Contacts.update({
                'email': email,
                'unsubscribed': False,
            })
            contact_id = _extract_id(updated)

            if segment_id:
                add_params: resend.Contacts.Segments.AddParams = {'segment_id': segment_id}
                if contact_id:
                    add_params['contact_id'] = contact_id
                else:
                    add_params['email'] = email
                try:
                    resend.Contacts.Segments.add(add_params)
                except ResendError as seg_error:
                    # If the contact is already in the segment, log at info level and keep going;
                    # otherwise treat segment assignment failure as an error.
                    seg_msg = str(seg_error).lower()
                    if 'already' in seg_msg or 'exists' in seg_msg:
                        logger.info('Resend contact %s already in segment %s: %s', email, segment_id, seg_error)
                    else:
                        logger.error('Failed to add existing contact %s to Resend segment %s: %s', email, segment_id, seg_error)
                        return False, contact_id, str(seg_error)

            return True, contact_id, None
        except Exception as fallback_error:
            logger.error('Failed to sync Resend contact %s during fallback: %s', email, fallback_error, exc_info=True)
            return False, None, str(fallback_error)
    except Exception as exc:
        logger.error('Unexpected error syncing Resend contact %s: %s', email, exc, exc_info=True)
        return False, None, str(exc)


def send_welcome_email(email: str, subscriber_id: Optional[int] = None) -> Tuple[bool, Optional[str]]:
    """
    Send the branded newsletter welcome email via Resend.
    Returns (sent, error_message).
    """
    api_key = _get_resend_api_key()
    if not api_key:
        logger.warning('RESEND_API_KEY is not configured; skipping welcome email for %s', email)
        return False, 'RESEND_API_KEY is not configured'

    resend.api_key = api_key
    from_email = getattr(settings, 'RESEND_FROM_EMAIL', getattr(settings, 'DEFAULT_FROM_EMAIL', ''))
    site_url = _get_site_url()

    html_content = render_to_string(
        'main/emails/newsletter_welcome.html',
        {'email': email, 'site_url': site_url},
    )
    text_content = strip_tags(html_content)

    params: resend.Emails.SendParams = {
        'from': from_email,
        'to': [email],
        'subject': 'Welcome to Church Arise Network Newsletter',
        'html': html_content,
        'text': text_content,
    }

    try:
        if subscriber_id is not None:
            options: resend.Emails.SendOptions = {
                'idempotency_key': f'newsletter-welcome/{subscriber_id}',
            }
            resend.Emails.send(params, options)
        else:
            resend.Emails.send(params)
        return True, None
    except (ResendError, Exception) as exc:
        logger.error('Failed to send newsletter welcome email to %s: %s', email, exc, exc_info=True)
        return False, str(exc)


def subscribe_email(email: str, source: str = NewsletterSubscriber.SOURCE_FOOTER) -> dict:
    """
    Persist a newsletter subscriber locally, sync to Resend Contacts/Segment,
    and send a one-time welcome email.
    """
    normalized_email = email.strip().lower()
    valid_sources = {NewsletterSubscriber.SOURCE_HERO, NewsletterSubscriber.SOURCE_FOOTER}
    clean_source = source if source in valid_sources else NewsletterSubscriber.SOURCE_FOOTER

    subscriber = NewsletterSubscriber.objects.filter(email=normalized_email).first()
    if subscriber and subscriber.is_active and subscriber.synced_to_resend:
        return {
            'ok': True,
            'status': 'already_subscribed',
            'message': "You're already subscribed to our newsletter!",
            'subscriber': subscriber,
        }

    if subscriber is None:
        subscriber = NewsletterSubscriber.objects.create(
            email=normalized_email,
            source=clean_source,
            is_active=True,
        )
    else:
        subscriber.is_active = True

    synced, contact_id, _ = sync_contact_to_resend(normalized_email)
    subscriber.synced_to_resend = synced
    if contact_id:
        subscriber.resend_contact_id = contact_id

    if not subscriber.welcome_email_sent:
        sent, _ = send_welcome_email(normalized_email, subscriber_id=subscriber.id)
        subscriber.welcome_email_sent = sent

    subscriber.save(
        update_fields=[
            'is_active',
            'resend_contact_id',
            'synced_to_resend',
            'welcome_email_sent',
            'updated_at',
        ]
    )

    if subscriber.welcome_email_sent:
        message = 'Thank you for subscribing! Check your inbox for a welcome note.'
    else:
        message = 'Thank you for subscribing to Church Arise Network updates!'

    return {
        'ok': True,
        'status': 'subscribed',
        'message': message,
        'subscriber': subscriber,
    }
