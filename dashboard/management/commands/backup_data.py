from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

class Command(BaseCommand):
    help = "Create a timestamped JSON backup of PulzTube user and content data (WBS 7.1.5)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            default=str(Path(settings.BASE_DIR) / "backups"),
            help="Directory where the JSON backup file will be written.",
        )

    def handle(self, *args, **options):
        output_dir = Path(options["output_dir"])
        output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
        backup_path = output_dir / f"pulztube_backup_{timestamp}.json"

        with backup_path.open("w", encoding="utf-8") as fh:
            call_command(
                "dumpdata",
                "accounts",
                "dashboard",
                indent=2,
                stdout=fh,
            )

        self.stdout.write(
            self.style.SUCCESS(f"PulzTube backup created successfully: {backup_path}")
        )
