from django.core.management.base import BaseCommand

from knowledge.s3 import configure_bucket_cors


class Command(BaseCommand):
    help = "Set S3 bucket CORS so the frontend can PUT presigned uploads."

    def handle(self, *args, **options):
        configure_bucket_cors()
        self.stdout.write(self.style.SUCCESS("S3 bucket CORS updated."))
