
import os
import django
from django.db import connection

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'school_backend.settings')
django.setup()

def fix_migrations():
    with connection.cursor() as cursor:
        # List of migrations to delete to clean up history
        # We need to remove all later migrations so we can re-run from the broken point
        migrations_to_delete = [
            '0056_award_document',
            '0057_gallery_galleryimage', 
            '0058_alter_award_document',
            '0059_student_achievements_student_activities_and_more',
            '0060_alter_award_category',
            '0061_delete_award',
            '0062_award',
            '0063_remove_galleryimage_gallery_remove_activity_status_and_more',
            '0064_gallery_activity_status_event_time_galleryimage'
        ]
        
        for mig_name in migrations_to_delete:
            print(f"Checking for {mig_name}...")
            cursor.execute("SELECT id FROM django_migrations WHERE app='management_admin' AND name=%s", [mig_name])
            row = cursor.fetchone()
            
            if row:
                print(f"Found record (id={row[0]}). Deleting...")
                cursor.execute("DELETE FROM django_migrations WHERE app='management_admin' AND name=%s", [mig_name])
                print("Deleted.")
            else:
                print("Not found.")

if __name__ == '__main__':
    fix_migrations()
