"""The published password policy and the one-time update for older accounts."""

from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import Role, User
from accounts.password_policy import MIN_LENGTH, POLICY_VERSION


def make_user(username, role=Role.PERSONNEL, **extra):
    return User.objects.create_user(
        username=username,
        password="StrongPass!2026",
        role=role,
        full_name=extra.pop("full_name", username.title()),
        **extra,
    )


class PolicyEndpointTests(APITestCase):
    def test_policy_is_public_and_explains_every_rule(self):
        response = self.client.get("/api/auth/password-policy/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["min_length"], MIN_LENGTH)
        self.assertEqual(body["version"], POLICY_VERSION)
        self.assertEqual(
            [rule["id"] for rule in body["rules"]],
            ["length", "upper", "lower", "digit", "symbol"],
        )
        # The summary is what a client shows above the field.
        self.assertIn(str(MIN_LENGTH), body["summary"])


class PasswordChangeTests(APITestCase):
    def setUp(self):
        self.user = make_user("STF-2026-0001", department="GUIDANCE")
        self.client.force_authenticate(self.user)

    def change(self, new_password, confirm=None):
        return self.client.post(
            "/api/auth/change-password/",
            {
                "current_password": "StrongPass!2026",
                "new_password": new_password,
                "new_password_confirm": confirm or new_password,
            },
            format="json",
        )

    def test_short_password_is_refused(self):
        response = self.change("Short1!a")
        self.assertEqual(response.status_code, 400)
        self.assertIn("12 characters", str(response.json()))

    def test_password_without_a_symbol_is_refused(self):
        response = self.change("LongPassword2026")
        self.assertEqual(response.status_code, 400)

    def test_password_without_an_uppercase_letter_is_refused(self):
        response = self.change("longpassword2026!")
        self.assertEqual(response.status_code, 400)

    def test_strong_password_is_accepted_and_stamped(self):
        response = self.change("AnotherGoodPass#2026")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("AnotherGoodPass#2026"))
        self.assertEqual(self.user.password_policy_version, POLICY_VERSION)

    def test_old_policy_account_is_asked_to_change_before_anything_else(self):
        self.user.must_change_password = True
        self.user.password_policy_version = 0
        self.user.save(update_fields=["must_change_password", "password_policy_version"])

        # A fresh client: force_authenticate on self.client would mask the
        # token's own rights.
        from rest_framework.test import APIClient

        fresh = APIClient()
        login = fresh.post(
            "/api/auth/login/",
            {"username": "STF-2026-0001", "password": "StrongPass!2026"},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertTrue(login.json()["user"]["must_change_password"])

        # The token works for the account screen but not for the rest of the API.
        token = login.json()["access"]
        fresh.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(fresh.get("/api/auth/me/").status_code, 200)
        refused = fresh.get("/api/reports/stats/")
        self.assertEqual(refused.status_code, 401)
        self.assertEqual(refused.json()["detail"][:6], "Your p")

        # Changing the password clears the gate.
        changed = fresh.post(
            "/api/auth/change-password/",
            {
                "current_password": "StrongPass!2026",
                "new_password": "FreshPassword#2026",
                "new_password_confirm": "FreshPassword#2026",
            },
            format="json",
        )
        self.assertEqual(changed.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.must_change_password)


class DemoAccountTests(APITestCase):
    @override_settings(DEMO_ACCOUNTS=True)
    def test_demo_accounts_are_grouped_by_office(self):
        response = self.client.get("/api/auth/demo-accounts/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["admin"]["username"], "ADM-2026-001")
        offices = [group["code"] for group in body["departments"]]
        self.assertEqual(offices, ["GUIDANCE", "GAD", "REGISTRAR", "OSAS", "DEANS"])
        self.assertEqual(len(body["departments"][0]["accounts"]), 1)
        self.assertIn("demonstration", body["notice"].lower())

    @override_settings(DEMO_ACCOUNTS=True)
    def test_demo_credentials_satisfy_the_published_policy(self):
        body = self.client.get("/api/auth/demo-accounts/").json()
        passwords = [body["admin"]["password"]]
        passwords += [
            account["password"]
            for group in body["departments"]
            for account in group["accounts"]
        ]
        passwords.append(body["student"]["password"])
        for password in passwords:
            self.assertGreaterEqual(len(password), MIN_LENGTH, password)
            self.assertTrue(any(c.isupper() for c in password), password)
            self.assertTrue(any(c.islower() for c in password), password)
            self.assertTrue(any(c.isdigit() for c in password), password)
            self.assertTrue(any(not c.isalnum() for c in password), password)

    @override_settings(DEMO_ACCOUNTS=False)
    def test_demo_accounts_are_absent_when_demo_mode_is_off(self):
        response = self.client.get("/api/auth/demo-accounts/")
        self.assertEqual(response.status_code, 404)
