from django.test import TestCase


class SignupCSRFCrossOriginTest(TestCase):
    def test_signup_accepts_https_origin_on_www_domain(self):
        host = "www.churcharisenetwork.com.ng"
        response = self.client.get("/signup/", HTTP_HOST=host)
        csrf_token = response.cookies["csrftoken"].value

        response = self.client.post(
            "/signup/",
            {
                "first_name": "Test",
                "last_name": "User",
                "email": "test.user@example.com",
                "password1": "StrongPass!2468",
                "password2": "StrongPass!2468",
                "gender": "M",
                "interests": "SPIRITUAL",
                "occupation": "Student",
                "location": "Lagos",
            },
            HTTP_HOST=host,
            HTTP_ORIGIN=f"https://{host}",
            HTTP_X_FORWARDED_PROTO="https",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        self.assertEqual(response.status_code, 302)
