from django.apps import AppConfig
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext as _


class HuebhofConfig(AppConfig):
    name = 'huebhof'
    verbose_name = "Huebhof"

    def ready(self):
        from juntagrico.config import Config

        def agb_label():
            documents = {
                'die Vereinbarung für einen Ernteanteil': Config.extra_sub_info,
            }
            documents_html = []
            for text, link in documents.items():
                if link().strip():
                    documents_html.append((link(), _(text)))
            if documents_html:
                joined_documents = format_html_join(
                    format_html(' {} ', _('und')),
                    '<a target="_blank" href="{}">{}</a>',
                    documents_html
                )
                return format_html(
                    _('Ich habe {} gelesen und bin mit dieser einverstanden.'),
                    joined_documents
                )
            else:
                return _('Ich erkläre meinen Willen, "{}" beizutreten. '
                         'Hiermit beantrage ich meine Aufnahme.').format(Config.organisation_long_name())

        from juntagrico.forms import RegisterMemberForm
        RegisterMemberForm.agb_label = staticmethod(agb_label)
        # juntagrico >= 2.1 only shows the consent checkbox if this list is not empty
        # and does not consider EXTRA_SUB_INFO for it
        RegisterMemberForm.get_documents = staticmethod(
            lambda: [('die Vereinbarung für einen Ernteanteil', Config.extra_sub_info())]
        )

        from juntagrico.context_processors import Vocabulary
        from juntagrico.forms.account import CancellationForm

        # leaving or canceling a subscription must not delete the account unless explicitly chosen
        account_field = CancellationForm.base_fields['account']
        account_field.choices = [
            (False, _('Konto nach der Kündigung löschen')),
            (True, _('Konto behalten')),
        ]
        account_field.initial = True
        CancellationForm.vocabulary = property(lambda form: Vocabulary(member='Konto'))

        # bank details are only needed to pay back shares, so do not demand them if there are none
        original_init = CancellationForm.__init__

        def init_without_bank_details(form, *args, **kwargs):
            original_init(form, *args, **kwargs)
            if 'shares' not in form.fields:
                for name in ('iban', 'addr_street', 'addr_zipcode', 'addr_location'):
                    form.fields[name].required = False

        CancellationForm.__init__ = init_without_bank_details
