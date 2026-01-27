import os
import sys
import django
from django.db import connection

# Setup Django environment
sys.path.append(os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'school_backend.settings')
django.setup()

def inspect_table(table_name):
    print(f"Inspecting table: {table_name}")
    try:
        with connection.cursor() as cursor:
            # Query the table to get column descriptions
            cursor.execute(f"SELECT * FROM {table_name} LIMIT 0")
            description = cursor.description
            columns = [col[0] for col in description]
            print(f"Columns: {columns}")
            
            if 'parent_name' in columns:
                print("SUCCESS: parent_name column exists.")
            else:
                print("FAILURE: parent_name column MISSING.")
    except Exception as e:
        print(f"Error accessing table {table_name}: {e}")

if __name__ == '__main__':
    inspect_table('new_admissions')
