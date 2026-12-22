from django.core.management import call_command
from django.core.management.base import BaseCommand

from notifications.models import Company, CompaniesGroup, Person, PersonCompany


class Command(BaseCommand):
    help = "Generates some test companies and people."

    def add_arguments(self, parser):
        parser.add_argument(
            "-c",
            "--companies",
            default=100,
            type=int,
            help="Number of companies to generate",
        )
        parser.add_argument(
            "-p",
            "--people",
            default=5,
            type=int,
            help="Number of people to generate per company",
        )

    def handle(self, *args, **options):
        call_command("loaddata", "companiesgroups.json")
        # get_or_create: a second run adds only what is missing
        for group in CompaniesGroup.objects.all():
            for i in range(options["companies"]):
                company, _ = Company.objects.really_all().get_or_create(
                    external_id="%s-%s" % (group.code, i),
                    group=group,
                    defaults={
                        "name": "%s Comp-%s" % (group.code, i),
                        "country": "ABC",
                        "vat": "No VAT",
                        # listed like a company that passed the registry checks
                        "check_passed": True,
                    },
                )
                for j in range(options["people"]):
                    person, _ = Person.objects.get_or_create(
                        username="%s Comp-%s User %s" % (group.code, i, j),
                        defaults={
                            "name": "%s Comp-%s Name %s" % (group.code, i, j),
                            "email": "%s-%s-%s@example.com" % (group.code, i, j),
                        },
                    )
                    PersonCompany.objects.really_all().get_or_create(
                        person=person, company=company, defaults={"current": True}
                    )
