import os

# Define the path
file_path = 'backend/management_admin/views.py'

# Read as binary to handle any encoding issues/garbage at the end
with open(file_path, 'rb') as f:
    content = f.read()

# Target string inside the last method of ActivityViewSet
target = b'"""Update activity"""'
idx = content.rfind(target)

if idx != -1:
    # Find 'serializer.save()' after the target
    end_idx = content.find(b'serializer.save()', idx)
    
    if end_idx != -1:
        # Find the newline after serializer.save()
        # We'll cut potentially a bit after to capture the newline
        # Let's just look for the next newline
        newline_idx = content.find(b'\n', end_idx)
        if newline_idx != -1:
            cut_point = newline_idx + 1 # Include the newline
            
            clean_content = content[:cut_point]
            
            stubs = b'''

class NotificationViewSet(viewsets.ViewSet):
    """Placeholder ViewSet for Notifications"""
    permission_classes = [IsAuthenticated]
    
    def list(self, request):
        from rest_framework.response import Response
        return Response([])

class CalendarViewSet(viewsets.ViewSet):
    """Placeholder ViewSet for Calendar"""
    permission_classes = [IsAuthenticated]
    
    def list(self, request):
        from rest_framework.response import Response
        return Response([])

class GalleryViewSet(viewsets.ViewSet):
    """Placeholder ViewSet for Gallery"""
    permission_classes = [IsAuthenticated]
    
    def list(self, request):
        from rest_framework.response import Response
        return Response([])
'''
            # Write back cleanly
            with open(file_path, 'wb') as f:
                f.write(clean_content + stubs)
            print("Successfully cleaned and updated views.py")
        else:
            print("Could not find newline after save")
    else:
        print("Could not find serializer.save()")
else:
    print("Could not find target string")
