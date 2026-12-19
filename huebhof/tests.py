from django.contrib.auth.models import Group, User
from django.contrib.auth.password_validation import validate_password
from django.core import mail
from django.core.exceptions import ValidationError
from django.urls import reverse

from juntagrico.entity.jobs import Assignment
from juntagrico.entity.member import Member
from juntagrico.entity.membership import Membership
from juntagrico.entity.subtypes import SubscriptionType
from juntagrico.mailer import membernotification
from juntagrico.tests import JuntagricoTestCase

WEAK = 'kurz123'
STRONG = 'ein-wirklich-langes-Passwort-2026'


class PasswordValidationTests(JuntagricoTestCase):

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.plain = cls.create_member('plain@email.org')
        cls.grouped = cls.create_member('grouped@email.org')
        cls.grouped.user.groups.add(Group.objects.create(name='impersonators'))
        cls.staff = cls.create_member('staff@email.org')
        cls.staff.user.is_staff = True
        cls.staff.user.save()

    def assertRejected(self, password, user):
        with self.assertRaises(ValidationError):
            validate_password(password, user)

    def test_plain_member_is_not_checked(self):
        validate_password(WEAK, self.plain.user)

    def test_new_unsaved_user_is_not_checked(self):
        validate_password(WEAK, User(username='neu'))

    def test_privileged_accounts_are_checked(self):
        for user in (self.staff.user, self.grouped.user, self.depot_coordinator.user):
            with self.subTest(user=user.username):
                self.assertRejected(WEAK, user)
                validate_password(STRONG, user)

    def _login(self, member, password):
        member.user.set_password(password)
        member.user.save()
        type(member).objects.filter(pk=member.pk).update(confirmed=True)
        return self.client.post(reverse('login'), {'username': member.email, 'password': password})

    def test_login_plain_member_with_weak_password(self):
        response = self._login(self.plain, WEAK)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.client.session.get('must_change_password'))

    def test_login_coordinator_with_weak_password_requires_change(self):
        response = self._login(self.depot_coordinator, WEAK)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(self.client.session.get('must_change_password'))
        self.assertRedirects(self.client.get(reverse('home')), reverse('password'), fetch_redirect_response=False)

    def test_password_reset_rejects_weak_password_for_privileged(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode
        for user, rejected in ((self.depot_coordinator.user, True), (self.plain.user, False)):
            with self.subTest(user=user.username):
                url = reverse('password_reset_confirm', args=[
                    urlsafe_base64_encode(force_bytes(user.pk)), default_token_generator.make_token(user)])
                response = self.client.get(url, follow=True)
                response = self.client.post(response.redirect_chain[-1][0],
                                            {'new_password1': 'test', 'new_password2': 'test'})
                user.refresh_from_db()
                self.assertEqual(user.check_password('test'), not rejected)


class OverrideTests(JuntagricoTestCase):
    """The adapted templates and settings work with the installed version of juntagrico."""

    def test_signup(self):
        data = {'first_name': 'Vreni', 'last_name': 'Muster', 'addr_street': 'Feldweg 1', 'addr_zipcode': '8000',
                'addr_location': 'Zürich', 'phone': '0441234567', 'email': 'vreni@example.org'}
        response = self.client.get(reverse('signup'))
        self.assertContains(response, 'Mitwirken auf dem Huebhof')
        self.assertContains(response, 'die Vereinbarung für einen Ernteanteil')
        # consent is required
        self.assertEqual(self.client.post(reverse('signup'), data).status_code, 200)
        self.assertEqual(self.client.post(reverse('signup'), data | {'agb': 'on'}).status_code, 302)
        self.assertContains(self.client.get(reverse('cs-subscription')), 'Kein Ernteanteil')
        response = self.client.post(reverse('cs-subscription'), {f'amount[{t.id}]': 0 for t in SubscriptionType.objects.all()} | {'no_selection': 'on'})
        self.assertRedirects(response, reverse('cs-summary'), fetch_redirect_response=False)
        mail.outbox.clear()
        self.assertEqual(self.client.get(reverse('cs-summary')).status_code, 200)
        response = self.client.post(reverse('cs-summary'), {'comment': ''}, follow=True)
        self.assertContains(response, 'Herzlich willkommen auf dem Huebhof')
        member = Member.objects.get(email='vreni@example.org')
        body = next(m.body for m in mail.outbox if m.to == [member.email])
        self.assertIn('https://my.huebhof.org' + reverse('confirm', args=[member.get_hash()]), body)
        self.assertIn('vreni@example.org', body)

    def test_confirmation_mail(self):
        member = self.create_member('neu@email.org', confirmed=False)
        self.client.force_login(member.user)
        mail.outbox.clear()
        self.client.get(reverse('send-confirm'))
        self.assertIn(reverse('confirm', args=[member.get_hash()]), mail.outbox[0].body)

    def test_job_signup_mail(self):
        mail.outbox.clear()
        Assignment.objects.create(job=self.job1, member=self.member, amount=1)
        membernotification.job_signup(self.member, self.job1, 1)
        self.assertIn(str(self.member), mail.outbox[-1].body)

    def test_cancellation_keeps_account_by_default(self):
        self.client.force_login(self.member.user)
        response = self.client.get(reverse('cancel'))
        self.assertContains(response, 'Konto löschen')
        self.assertContains(response, 'Konto behalten')
        self.assertContains(response, 'Ernteanteil kündigen')
        self.assertNotContains(response, 'Mitglied löschen')
        self.assertNotContains(response, 'Mitglied behalten')
        form = response.context['form']
        self.assertIs(form['account'].initial, True)
        # without shares, bank details are neither shown nor required
        self.assertContains(response, '.payback-details { display: none; }')
        self.assertNotIn('required', str(form['iban']))
        # submit the page unchanged
        data = {name: form[name].initial for name in form.fields if form[name].initial is not None}
        self.assertRedirects(self.client.post(reverse('cancel'), data), reverse('subscription-landing'),
                             fetch_redirect_response=False)
        self.member.refresh_from_db()
        self.assertIsNone(self.member.cancellation_date)
        # deleting the account is still possible
        self.client.post(reverse('cancel'), {'account': 'False'})
        self.member.refresh_from_db()
        self.assertIsNotNone(self.member.cancellation_date)

    def test_manage_account_page(self):
        # opened by the member search; must not link to the disabled membership admin
        admin = self.create_member('account-manager@email.org').user
        admin.is_staff = admin.is_superuser = True
        admin.save()
        Membership.objects.get_or_create(account=self.member)
        self.client.force_login(admin)
        response = self.client.get(reverse('manage-account-single', args=[self.member.pk]))
        self.assertContains(response, self.member.last_name)

    def test_member_pages(self):
        self.client.force_login(self.member.user)
        for name in ('home', 'subscription-landing', 'profile', 'cancel', 'jobs', 'areas', 'sponsorships-mine'):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name), follow=True).status_code, 200)
        response = self.client.get(reverse('subscription-single', args=[self.sub.id]))
        self.assertContains(response, 'bestellen')
        self.assertNotContains(response, 'Infos zu den Zusatz-Abos')

    def test_logout_from_menu(self):
        self.client.force_login(self.member.user)
        self.assertContains(self.client.get(reverse('profile')), '<form method="POST" action="%s">' % reverse('logout'))
        self.assertEqual(self.client.post(reverse('logout')).status_code, 302)
        self.assertNotIn('_auth_user_id', self.client.session)
