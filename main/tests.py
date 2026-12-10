import base64
from unittest.mock import MagicMock, patch

from django.contrib.messages import get_messages
from django.core import mail
from django.core.mail import EmailMultiAlternatives
from django.test import TestCase, override_settings
from django.urls import reverse
from resend.exceptions import ResendError

from can_site.email_backends import ZeptoMailClient, ZeptoMailEmailBackend, ZeptoMailError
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
    DEFAULT_FROM_EMAIL='Church Arise Network <tickets@churcharisenetwork.com.ng>',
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

    @patch('main.newsletter.resend.Contacts.create')
    def test_valid_ajax_subscription_hero_and_footer(self, mock_contacts_create):
        mock_contacts_create.return_value = {'id': 'cnt_123', 'object': 'contact'}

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
            self.assertEqual(len(mail.outbox), idx)
            sent_msg = mail.outbox[-1]
            self.assertEqual(sent_msg.to, [email.lower()])
            self.assertEqual(
                sent_msg.from_email,
                'Church Arise Network <tickets@churcharisenetwork.com.ng>',
            )
            self.assertEqual(sent_msg.subject, 'Welcome to Church Arise Network Newsletter')
            self.assertTrue(any(mime == 'text/html' for _, mime in sent_msg.alternatives))

    @patch('main.newsletter.resend.Contacts.create')
    def test_duplicate_active_synced_subscription_does_not_resend_welcome_email(
        self, mock_contacts_create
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
        self.assertEqual(len(mail.outbox), 0)

    @patch('main.newsletter.resend.Contacts.Segments.add')
    @patch('main.newsletter.resend.Contacts.update')
    @patch('main.newsletter.resend.Contacts.create')
    def test_existing_resend_contact_conflict_falls_back_to_update_and_segment_add(
        self, mock_contacts_create, mock_contacts_update, mock_segments_add
    ):
        mock_contacts_create.side_effect = make_resend_error('Contact already exists')
        mock_contacts_update.return_value = {'id': 'cnt_updated_99', 'object': 'contact'}
        mock_segments_add.return_value = {'id': 'cnt_updated_99'}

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
        self.assertEqual(len(mail.outbox), 1)

    @patch('main.newsletter.resend.Contacts.create')
    def test_invalid_email_returns_400_without_saving_or_calling_resend(
        self, mock_contacts_create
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
        self.assertEqual(len(mail.outbox), 0)

    @patch('main.newsletter.resend.Contacts.create')
    def test_honeypot_filled_silently_ignores_submission(
        self, mock_contacts_create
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
        self.assertEqual(len(mail.outbox), 0)

    @patch('main.newsletter.EmailMultiAlternatives.send', side_effect=RuntimeError('SMTP unavailable'))
    @patch('main.newsletter.resend.Contacts.update')
    @patch('main.newsletter.resend.Contacts.create')
    def test_resend_and_smtp_outage_persists_subscriber_locally_without_500(
        self, mock_contacts_create, mock_contacts_update, mock_email_send
    ):
        mock_contacts_create.side_effect = make_resend_error('API unavailable', code=500, error_type='internal_server_error')
        mock_contacts_update.side_effect = make_resend_error('API unavailable', code=500, error_type='internal_server_error')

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
        mock_email_send.assert_called_once()

    @patch('main.newsletter.resend.Contacts.create')
    def test_non_ajax_post_redirects_safely_and_blocks_external_next(
        self, mock_contacts_create
    ):
        mock_contacts_create.return_value = {'id': 'cnt_non_ajax'}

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
        self.assertEqual(len(mail.outbox), 2)


@override_settings(
    ZEPTOMAIL_API_KEY='test-zepto-token-123',
    DEFAULT_FROM_EMAIL='Church Arise Network <tickets@churcharisenetwork.com.ng>',
    EMAIL_TIMEOUT=15,
)
class ZeptoMailBackendTests(TestCase):
    @staticmethod
    def _mock_response(status_code=200, json_data=None, text='OK'):
        resp = MagicMock()
        resp.status_code = status_code
        resp.text = text
        resp.json.return_value = json_data or {'message': 'OK'}
        return resp

    @patch('can_site.email_backends.requests.post')
    def test_backend_sends_multialternative_email_with_attachments_and_headers(self, mock_post):
        mock_post.return_value = self._mock_response(201, {'request_id': 'req_1'})

        msg = EmailMultiAlternatives(
            subject='Your Tickets',
            body='Plain text body',
            from_email='Church Arise Network <tickets@churcharisenetwork.com.ng>',
            to=['Attendee One <attendee@example.com>'],
            cc=['cc@example.com'],
            bcc=['bcc@example.com'],
            reply_to=['Support <support@churcharisenetwork.com.ng>'],
            headers={
                'X-Order-Id': 'ORD-100',
                'Subject': 'ReservedShouldBeFiltered',
            },
        )
        msg.attach_alternative('<p>HTML body</p>', 'text/html')
        msg.attach('tickets-ORD-100.pdf', b'%PDF-1.4 sample', 'application/pdf')

        backend = ZeptoMailEmailBackend()
        sent_count = backend.send_messages([msg])

        self.assertEqual(sent_count, 1)
        mock_post.assert_called_once()
        call_args = mock_post.call_args
        self.assertEqual(call_args.args[0], 'https://cpaas.zoho.com/v1.1/email')
        self.assertEqual(call_args.kwargs['timeout'], 15)
        self.assertEqual(
            call_args.kwargs['headers'],
            {
                'Accept': 'application/json',
                'Content-Type': 'application/json',
                'Authorization': 'Zoho-enczapikey test-zepto-token-123',
            },
        )
        payload = call_args.kwargs['json']
        self.assertEqual(
            payload['from'],
            {'address': 'tickets@churcharisenetwork.com.ng', 'name': 'Church Arise Network'},
        )
        self.assertEqual(
            payload['to'],
            [{'email_address': {'address': 'attendee@example.com', 'name': 'Attendee One'}}],
        )
        self.assertEqual(payload['cc'], [{'email_address': {'address': 'cc@example.com'}}])
        self.assertEqual(payload['bcc'], [{'email_address': {'address': 'bcc@example.com'}}])
        self.assertEqual(
            payload['reply_to'],
            [{'address': 'support@churcharisenetwork.com.ng', 'name': 'Support'}],
        )
        self.assertEqual(payload['subject'], 'Your Tickets')
        self.assertEqual(payload['textbody'], 'Plain text body')
        self.assertEqual(payload['htmlbody'], '<p>HTML body</p>')
        self.assertEqual(payload['mime_headers'], {'X-Order-Id': 'ORD-100'})
        self.assertEqual(
            payload['attachments'],
            [{
                'name': 'tickets-ORD-100.pdf',
                'content': base64.b64encode(b'%PDF-1.4 sample').decode('ascii'),
                'mime_type': 'application/pdf',
            }],
        )

    @patch('can_site.email_backends.requests.post')
    def test_client_does_not_double_prefix_zoho_enczapikey_and_works_standalone(self, mock_post):
        mock_post.return_value = self._mock_response(200, {'message': 'OK'})
        client = ZeptoMailClient(api_key='Zoho-enczapikey already-prefixed-token')

        result = client.send_email(
            to='user@example.com',
            subject='Direct Client Test',
            html_body='<p>Hello</p>',
        )

        self.assertEqual(result, {'message': 'OK'})
        self.assertEqual(
            mock_post.call_args.kwargs['headers']['Authorization'],
            'Zoho-enczapikey already-prefixed-token',
        )

    @patch('can_site.email_backends.requests.post')
    def test_http_error_respects_fail_silently_flag(self, mock_post):
        mock_post.return_value = self._mock_response(401, text='Unauthorized')

        msg = EmailMultiAlternatives(
            subject='Test',
            body='Hello',
            from_email='tickets@churcharisenetwork.com.ng',
            to=['user@example.com'],
        )

        with self.assertRaises(ZeptoMailError):
            ZeptoMailEmailBackend(fail_silently=False).send_messages([msg])

        sent_count = ZeptoMailEmailBackend(fail_silently=True).send_messages([msg])
        self.assertEqual(sent_count, 0)

    @override_settings(
        EMAIL_BACKEND='can_site.email_backends.ZeptoMailEmailBackend',
        RESEND_API_KEY='re_test_key_123',
        RESEND_NEWSLETTER_SEGMENT_ID='seg_test_123',
    )
    @patch('can_site.email_backends.requests.post')
    @patch('main.newsletter.resend.Contacts.create')
    def test_newsletter_welcome_email_routes_through_zeptomail_backend(
        self, mock_contacts_create, mock_post
    ):
        mock_contacts_create.return_value = {'id': 'cnt_zepto_1'}
        mock_post.return_value = self._mock_response(201, {'request_id': 'req_welcome'})

        response = self.client.post(
            reverse('newsletter_subscribe'),
            data={'email': 'zepto.reader@example.com', 'source': 'hero', 'website': ''},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'subscribed')

        subscriber = NewsletterSubscriber.objects.get(email='zepto.reader@example.com')
        self.assertTrue(subscriber.synced_to_resend)
        self.assertTrue(subscriber.welcome_email_sent)
        mock_post.assert_called_once()
        payload = mock_post.call_args.kwargs['json']
        self.assertEqual(payload['to'], [{'email_address': {'address': 'zepto.reader@example.com'}}])
        self.assertEqual(payload['subject'], 'Welcome to Church Arise Network Newsletter')
        self.assertIn('Welcome to Church Arise Network', payload['htmlbody'])
