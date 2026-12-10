from unittest.mock import patch

from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse
from resend.exceptions import ResendError

from .models import NewsletterSubscriber


def make_resend_error(message='Conflict', code=409, error_type='validation_error'):
    return ResendError(
        code=code,
        error_type=error_type,
        message=message,
        suggested_action='',
    )


@override_settings(
    RESEND_API_KEY='re_test_key_123',
    RESEND_NEWSLETTER_SEGMENT_ID='seg_test_123',
    RESEND_FROM_EMAIL='Church Arise Network <newsletter@churcharisenetwork.com.ng>',
    SITE_NAME='churcharisenetwork.com.ng',
)
class NewsletterIntegrationTests(TestCase):
    def setUp(self):
        self.subscribe_url = reverse('newsletter_subscribe')

    def test_home_renders_hero_and_footer_newsletter_forms(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="source" value="hero"')
        self.assertContains(response, 'name="source" value="footer"')
        self.assertContains(response, 'js/newsletter.js')

    def test_get_subscribe_endpoint_returns_405(self):
        response = self.client.get(self.subscribe_url)
        self.assertEqual(response.status_code, 405)

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.create')
    def test_valid_ajax_subscription_hero_and_footer(self, mock_contacts_create, mock_emails_send):
        mock_contacts_create.return_value = {'id': 'cnt_123', 'object': 'contact'}
        mock_emails_send.return_value = {'id': 'eml_123'}

        for idx, source in enumerate(['hero', 'footer'], start=1):
            email = f'User{idx}@Example.com'
            response = self.client.post(
                self.subscribe_url,
                data={'email': f'  {email}  ', 'source': source, 'website': ''},
                HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            )
            self.assertEqual(response.status_code, 200)
            payload = response.json()
            self.assertTrue(payload['ok'])
            self.assertEqual(payload['status'], 'subscribed')

            subscriber = NewsletterSubscriber.objects.get(email=email.lower())
            self.assertEqual(subscriber.source, source)
            self.assertTrue(subscriber.is_active)
            self.assertTrue(subscriber.synced_to_resend)
            self.assertTrue(subscriber.welcome_email_sent)
            self.assertEqual(subscriber.resend_contact_id, 'cnt_123')

            mock_contacts_create.assert_called_with({
                'email': email.lower(),
                'unsubscribed': False,
                'segments': [{'id': 'seg_test_123'}],
            })
            email_params, email_options = mock_emails_send.call_args.args
            self.assertEqual(email_params['to'], [email.lower()])
            self.assertEqual(
                email_params['from'],
                'Church Arise Network <newsletter@churcharisenetwork.com.ng>',
            )
            self.assertEqual(
                email_options,
                {'idempotency_key': f'newsletter-welcome/{subscriber.id}'},
            )

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.create')
    def test_duplicate_active_synced_subscription_does_not_resend_welcome_email(
        self, mock_contacts_create, mock_emails_send
    ):
        NewsletterSubscriber.objects.create(
            email='member@example.com',
            resend_contact_id='cnt_existing',
            is_active=True,
            synced_to_resend=True,
            welcome_email_sent=True,
            source=NewsletterSubscriber.SOURCE_HERO,
        )

        response = self.client.post(
            self.subscribe_url,
            data={'email': 'MEMBER@example.com', 'source': 'footer', 'website': ''},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['status'], 'already_subscribed')
        mock_contacts_create.assert_not_called()
        mock_emails_send.assert_not_called()

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.Segments.add')
    @patch('main.newsletter.resend.Contacts.update')
    @patch('main.newsletter.resend.Contacts.create')
    def test_existing_resend_contact_conflict_falls_back_to_update_and_segment_add(
        self, mock_contacts_create, mock_contacts_update, mock_segments_add, mock_emails_send
    ):
        mock_contacts_create.side_effect = make_resend_error('Contact already exists')
        mock_contacts_update.return_value = {'id': 'cnt_updated_99', 'object': 'contact'}
        mock_segments_add.return_value = {'id': 'cnt_updated_99'}
        mock_emails_send.return_value = {'id': 'eml_456'}

        response = self.client.post(
            self.subscribe_url,
            data={'email': 'existing@example.com', 'source': 'hero', 'website': ''},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'subscribed')

        mock_contacts_update.assert_called_once_with({
            'email': 'existing@example.com',
            'unsubscribed': False,
        })
        mock_segments_add.assert_called_once_with({
            'segment_id': 'seg_test_123',
            'contact_id': 'cnt_updated_99',
        })
        subscriber = NewsletterSubscriber.objects.get(email='existing@example.com')
        self.assertTrue(subscriber.synced_to_resend)
        self.assertTrue(subscriber.welcome_email_sent)
        self.assertEqual(subscriber.resend_contact_id, 'cnt_updated_99')

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.create')
    def test_invalid_email_returns_400_without_saving_or_calling_resend(
        self, mock_contacts_create, mock_emails_send
    ):
        response = self.client.post(
            self.subscribe_url,
            data={'email': 'not-an-email', 'source': 'footer', 'website': ''},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 400)
        payload = response.json()
        self.assertFalse(payload['ok'])
        self.assertEqual(payload['status'], 'error')
        self.assertEqual(NewsletterSubscriber.objects.count(), 0)
        mock_contacts_create.assert_not_called()
        mock_emails_send.assert_not_called()

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.create')
    def test_honeypot_filled_silently_ignores_submission(
        self, mock_contacts_create, mock_emails_send
    ):
        response = self.client.post(
            self.subscribe_url,
            data={'email': 'bot@example.com', 'source': 'hero', 'website': 'http://spam.example'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['ok'])
        self.assertEqual(NewsletterSubscriber.objects.count(), 0)
        mock_contacts_create.assert_not_called()
        mock_emails_send.assert_not_called()

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.update')
    @patch('main.newsletter.resend.Contacts.create')
    def test_resend_outage_persists_subscriber_locally_without_500(
        self, mock_contacts_create, mock_contacts_update, mock_emails_send
    ):
        mock_contacts_create.side_effect = make_resend_error('API unavailable', code=500, error_type='internal_server_error')
        mock_contacts_update.side_effect = make_resend_error('API unavailable', code=500, error_type='internal_server_error')
        mock_emails_send.side_effect = make_resend_error('API unavailable', code=500, error_type='internal_server_error')

        response = self.client.post(
            self.subscribe_url,
            data={'email': 'resilient@example.com', 'source': 'footer', 'website': ''},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['status'], 'subscribed')

        subscriber = NewsletterSubscriber.objects.get(email='resilient@example.com')
        self.assertFalse(subscriber.synced_to_resend)
        self.assertFalse(subscriber.welcome_email_sent)

    @patch('main.newsletter.resend.Emails.send')
    @patch('main.newsletter.resend.Contacts.create')
    def test_non_ajax_post_redirects_safely_and_blocks_external_next(
        self, mock_contacts_create, mock_emails_send
    ):
        mock_contacts_create.return_value = {'id': 'cnt_non_ajax'}
        mock_emails_send.return_value = {'id': 'eml_non_ajax'}

        response = self.client.post(
            self.subscribe_url,
            data={
                'email': 'nonajax@example.com',
                'source': 'footer',
                'next': 'https://evil.example/phish',
                'website': '',
            },
        )
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        msgs = list(get_messages(response.wsgi_request))
        self.assertTrue(any('Thank you for subscribing' in str(m) for m in msgs))

        response_internal = self.client.post(
            self.subscribe_url,
            data={
                'email': 'nonajax2@example.com',
                'source': 'hero',
                'next': '/about/',
                'website': '',
            },
        )
        self.assertRedirects(response_internal, '/about/', fetch_redirect_response=False)
