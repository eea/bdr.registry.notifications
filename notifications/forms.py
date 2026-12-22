import re

from django import forms
from django.conf import settings
from django.core.mail import get_connection
from django.core.validators import validate_email
from django.db import transaction
from django.forms import ModelChoiceField
from django.utils.html import escape, strip_tags

from django_q.tasks import async_task

from bdr.settings import (
    EMAIL_SENDER,
    BCC,
    INVITATIONS_OTRS_EMAIL_HEADERS,
    CARSVANS_OTRS_EMAIL_HEADERS,
)
from notifications import ACCEPTED_PARAMS, BDR_GROUP_CODES
from notifications.models import Stage
from .models import (
    Company,
    Cycle,
    CycleEmailTemplate,
    CycleNotification,
    Person,
)
from .mail_send import send_mail


def set_values_for_parameters(emailtemplate, person, company):
    """The values of the {PARAMETERS} of a template, as plain text."""
    names = {"emailtemplate": emailtemplate, "person": person, "company": company}
    return {param: get_value(path, names) for param, path in ACCEPTED_PARAMS.items()}


def get_value(path, names):
    """Follow a path such as "company.name" (ACCEPTED_PARAMS), without eval."""
    if not path:
        return path
    if path.endswith(")"):  # a date with its format: x.y.strftime("...")
        path, date_format = path[: -len('")')].split('.strftime("')
        value = get_value(path, names)
        return value.strftime(date_format) if value else ""
    name, *attributes = path.split(".")
    value = names[name]
    for attribute in attributes:
        value = getattr(value, attribute, None)
    return value


def html_parameters(params):
    """The registry values come from company users: text, never HTML."""
    return {
        param: escape(value) if isinstance(value, str) else value
        for param, value in params.items()
    }


# line breaks and other control characters: a subject is a single e-mail
# header line, Django refuses the whole message otherwise
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f\u0085\u2028\u2029]+")


def subject_parameters(params):
    """The registry values come from company users: one line of text."""
    return {
        param: (
            _CONTROL_CHARS.sub(" ", value).strip() if isinstance(value, str) else value
        )
        for param, value in params.items()
    }


def template_format_error(text):
    """Why the {PARAMETERS} of a subject or body cannot be filled in, or None.
    The text itself is never changed: it is used exactly as written."""
    hint = (
        "Braces that are not a parameter, ex: in a <style> block, must be "
        "doubled: {{ and }}."
    )
    try:
        text.format(**{param: "" for param in ACCEPTED_PARAMS})
    except KeyError as error:
        return "Unknown parameter {{{}}}. {}".format(error.args[0], hint)
    except (ValueError, IndexError, AttributeError) as error:
        return "The text cannot be filled in ({}). {}".format(error, hint)
    return None


def format_body(emailtemplate, person, company):
    params = set_values_for_parameters(emailtemplate, person, company)
    email_body = emailtemplate.body_html.format(**html_parameters(params))
    return email_body


def format_subject(emailtemplate, person, company):
    params = set_values_for_parameters(emailtemplate, person, company)
    subject = emailtemplate.subject.format(**subject_parameters(params))
    return subject


def get_email_headers(group):
    if group.code in BDR_GROUP_CODES:
        return CARSVANS_OTRS_EMAIL_HEADERS
    else:
        return INVITATIONS_OTRS_EMAIL_HEADERS


def make_messages(companies, emailtemplate):
    emails = []
    notifications = []
    for company in companies:
        for person in company.active_users:
            subject = format_subject(emailtemplate, person, company)
            email_body = format_body(emailtemplate, person, company)
            recipient_email = [person.email]
            headers = get_email_headers(company.group)
            emails.append((subject, recipient_email, email_body, headers))

            # store sent email
            notifications.append(
                CycleNotification(
                    subject=subject,
                    email=person.email,
                    body_html=email_body,
                    emailtemplate=emailtemplate,
                    person=person,
                    company=company,
                )
            )

    CycleNotification.objects.bulk_create(notifications)
    return emails


def send_emails(sender, emailtemplate, companies=None, is_test=False, data=None):
    with transaction.atomic():
        bcc = BCC
        if companies:
            sender = EMAIL_SENDER
            emails = make_messages(companies, emailtemplate)
        elif is_test:
            company = Company.objects.filter(name=data.get("company")).first()
            person = Person.objects.filter(name=data.get("contact")).first()
            values = set_values_for_parameters(emailtemplate, person, company)
            email = [data["email"].strip()]
            body_html = emailtemplate.body_html.format(**html_parameters(values))
            subject = emailtemplate.subject.format(**subject_parameters(values))
            headers = get_email_headers(company.group)
            emails = [(subject, email, body_html, headers)]
            bcc = None
        else:
            recipients = Company.objects.filter(group=emailtemplate.group)
            sender = EMAIL_SENDER
            emails = make_messages(recipients, emailtemplate)

    connection = get_connection()
    for subject, recipient_email, email_body, headers in emails:
        plain_html = strip_tags(email_body)
        send_mail(
            subject,
            plain_html,
            sender,
            recipient_email,
            fail_silently=True,
            bcc=bcc,
            html_message=email_body,
            headers=headers,
            connection=connection,
        )

    connection.close()

    if not is_test:
        emailtemplate.status = emailtemplate.SENT
        emailtemplate.save()


def send_mail_sender(task):
    # TODO implement mail
    print("Done")


class CycleAddForm(forms.ModelForm):
    class Meta:
        model = Cycle
        fields = ["year", "closing_date"]
        exclude = ("id",)


class CustomModelChoiceField(ModelChoiceField):
    """Workaround for https://code.djangoproject.com/ticket/30014"""

    def to_python(self, value):
        if isinstance(value, self.queryset.model):
            value = getattr(value, self.to_field_name or "pk")
        return super().to_python(value)


class StageAddForm(forms.ModelForm):
    cycle = CustomModelChoiceField(Cycle.objects.all(), disabled=True)

    class Meta:
        model = Stage
        fields = ["cycle", "title"]

    def __init__(self, *args, **kwargs):
        super(StageAddForm, self).__init__(*args, **kwargs)
        self.fields["title"].label = "Name"

    def save(self, commit=True, *args, **kwargs):
        """When a new stage is added to a cycle create a template
        for each group.
        """
        kwargs["commit"] = False
        instance = super().save(*args, **kwargs)
        if commit:
            instance.save()
            instance.create_stage_templates()
        return instance


class CycleEmailTemplateEditForm(forms.ModelForm):
    class Meta:
        model = CycleEmailTemplate
        fields = ["subject", "body_html"]
        exclude = ("id", "cycle", "emailtemplate")

    def __init__(self, *args, **kwargs):
        super(CycleEmailTemplateEditForm, self).__init__(*args, **kwargs)
        self.fields["subject"].label = "Email subject"
        self.fields["body_html"].label = "Email body"

    # the parameters must be fillable, or the test and the sending would fail;
    # the text is saved exactly as written
    def clean_subject(self):
        subject = self.cleaned_data["subject"]
        error = template_format_error(subject)
        if error:
            raise forms.ValidationError(error)
        return subject

    def clean_body_html(self):
        body = self.cleaned_data["body_html"]
        error = template_format_error(body)
        if error:
            raise forms.ValidationError(error)
        return body


class CycleEmailTemplateTestForm(forms.Form):
    email = forms.CharField(validators=[validate_email])

    def send_email(self, emailtemplate):
        if not settings.ASYNC_EMAILS:  # TESTING
            send_emails(EMAIL_SENDER, emailtemplate, is_test=True, data=self.data)
        else:
            async_task(
                send_emails,
                *(EMAIL_SENDER, emailtemplate, None, True, self.data),
                hook="notifications.forms.send_mail_sender"
            )


class CycleEmailTemplateTriggerForm(forms.Form):
    def send_emails(self, emailtemplate, companies):
        emailtemplate.status = emailtemplate.PROCESSING
        emailtemplate.save()

        if not settings.ASYNC_EMAILS:  # TESTING
            send_emails(EMAIL_SENDER, emailtemplate, companies)
            emailtemplate.status = emailtemplate.SENT
            emailtemplate.save()
        else:
            async_task(
                send_emails,
                *(EMAIL_SENDER, emailtemplate, companies),
                hook="notifications.forms.send_mail_sender"
            )


class ResendEmailForm(forms.Form):
    def send_email(self, emailtemplate, person):
        send_emails(EMAIL_SENDER, emailtemplate, [person])
