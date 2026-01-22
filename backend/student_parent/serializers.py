"""
Serializers for student_parent app
"""
from rest_framework import serializers
from .models import Parent, Notification, Fee, Communication, ChatMessage, ChatGroup
from main_login.serializer_mixins import SchoolIdMixin
from management_admin.serializers import StudentSerializer
from main_login.serializers import UserSerializer


class ParentSerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Serializer for Parent model"""
    user = UserSerializer(read_only=True)
    students = StudentSerializer(many=True, read_only=True)
    school_id = serializers.SerializerMethodField()
    school_name = serializers.SerializerMethodField()
    
    class Meta:
        model = Parent
        fields = [
            'id', 'school_id', 'school_name', 'user', 'students', 'phone', 'address',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
    
    def get_school_id(self, obj):
        """Get school_id from model or compute from students"""
        # First try to get from model field
        if obj.school_id:
            return obj.school_id
        
        # If not available, try to get from first student's school
        # Use select_related to optimize database queries
        students = obj.students.all().select_related('school')
        for student in students:
            if student and student.school:
                # Log for debugging
                import logging
                logger = logging.getLogger(__name__)
                logger.debug(f"Parent {obj.id}: Found school_id {student.school.school_id} from student {student.email}")
                return student.school.school_id
        
        # Log warning if no school found
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"Parent {obj.id}: No school_id found. Students count: {obj.students.count()}")
        return None
    
    def get_school_name(self, obj):
        """Get school_name from model or compute from students"""
        # First try to get from model field
        if obj.school_name:
            return obj.school_name
        
        # If not available, try to get from first student's school
        # Use select_related to optimize database queries
        students = obj.students.all().select_related('school')
        for student in students:
            if student and student.school:
                import logging
                logger = logging.getLogger(__name__)
                logger.debug(f"Parent {obj.id}: Found school_name {student.school.school_name} from student {student.email}")
                return student.school.school_name
        
        import logging
        logger = logging.getLogger(__name__)
        logger.warning(f"Parent {obj.id}: No school_name found. Students count: {obj.students.count()}")
        return None


class NotificationSerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Serializer for Notification model"""
    recipient = UserSerializer(read_only=True)
    
    class Meta:
        model = Notification
        fields = [
            'id', 'school_id', 'recipient', 'title', 'message', 'notification_type',
            'is_read', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class FeeSerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Serializer for Fee model"""
    student = StudentSerializer(read_only=True)
    
    class Meta:
        model = Fee
        fields = [
            'id', 'school_id', 'student', 'amount', 'due_date', 'status',
            'payment_date', 'description', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class CommunicationSerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Serializer for Communication model"""
    sender = UserSerializer(read_only=True)
    recipient = UserSerializer(read_only=True)
    
    class Meta:
        model = Communication
        fields = [
            'id', 'school_id', 'sender', 'recipient', 'subject', 'message',
            'is_read', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class ChatGroupSummarySerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Simplified serializer for ChatGroup to avoid circular dependencies"""
    class Meta:
        model = ChatGroup
        fields = ['group_id', 'name', 'class_name', 'grade', 'school_id', 'school_name']


class ChatGroupSerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Serializer for ChatGroup model"""
    created_by = UserSerializer(read_only=True)
    members = UserSerializer(many=True, read_only=True)
    member_ids = serializers.ListField(
        child=serializers.UUIDField(),
        write_only=True,
        required=False
    )
    member_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    created_by_name = serializers.ReadOnlyField(source='created_by.username')

    
    class Meta:
        model = ChatGroup
        fields = [
            'group_id', 'name', 'description', 'created_by', 'created_by_name', 'members', 'member_ids',
            'member_count', 'last_message', 'unread_count', 'school_id', 'school_name', 'class_name', 'grade',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['group_id', 'school_id', 'school_name', 'created_at', 'updated_at']
    
    def get_member_count(self, obj):
        """Get count of members in the group"""
        return obj.members.count()
    
    def get_last_message(self, obj):
        """Get the latest message in this group"""
        # Use prefetched messages to avoid additional queries
        messages = [msg for msg in obj.messages.all() if not msg.is_deleted]
        if messages:
            # Messages are already ordered by -created_at from prefetch
            last_msg = messages[0]
            # Return simplified data to avoid nested serialization overhead
            sender_name = f"{last_msg.sender.first_name} {last_msg.sender.last_name}".strip() if last_msg.sender else "Unknown"
            if not sender_name or sender_name == "Unknown":
                sender_name = last_msg.sender.username if last_msg.sender else "Unknown"
            
            return {
                'message_id': str(last_msg.message_id),
                'sender_name': sender_name,
                'message_text': last_msg.message_text,
                'message_type': last_msg.message_type,
                'created_at': last_msg.created_at.isoformat() if last_msg.created_at else None,
            }
        return None

    def get_unread_count(self, obj):
        """Get unread message count for the current user in this group"""
        request = self.context.get('request')
        if not request or not request.user:
            return 0
        
        # Use prefetched messages to avoid additional queries
        # Filter in Python instead of database for better performance with prefetch
        unread_count = sum(
            1 for msg in obj.messages.all()
            if not msg.is_deleted and not msg.is_read and msg.sender_id != request.user.user_id
        )
        return unread_count
    
    def create(self, validated_data):
        """Create group and add members"""
        import logging
        logger = logging.getLogger(__name__)
        
        member_ids = validated_data.pop('member_ids', [])
        logger.info(f"ChatGroupSerializer.create - Creating group with {len(member_ids)} member_ids: {member_ids}")
        
        group = ChatGroup.objects.create(**validated_data)
        logger.info(f"ChatGroupSerializer.create - Group created: {group.name} (ID: {group.group_id})")
        
        # Add members
        if member_ids:
            from main_login.models import User
            members = User.objects.filter(user_id__in=member_ids)
            member_count = members.count()
            logger.info(f"ChatGroupSerializer.create - Found {member_count} users from {len(member_ids)} IDs")
            
            group.members.set(members)
            logger.info(f"ChatGroupSerializer.create - Members set. Current member count: {group.members.count()}")
            
            # Log each member
            for member in group.members.all():
                logger.info(f"  - Member: {member.username} (ID: {member.user_id})")
        else:
            logger.warning(f"ChatGroupSerializer.create - No member_ids provided!")
        
        return group


class ChatMessageSerializer(SchoolIdMixin, serializers.ModelSerializer):
    """Serializer for ChatMessage model"""
    sender = UserSerializer(read_only=True)
    recipient = UserSerializer(read_only=True)
    group = ChatGroupSummarySerializer(read_only=True)
    group_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)
    attachment_url = serializers.SerializerMethodField()
    attachment_size_mb = serializers.SerializerMethodField()
    
    class Meta:
        model = ChatMessage
        fields = [
            'message_id', 'school_id', 'school_name', 'sender', 'recipient', 'group', 'group_id',
            'replied_to', 'message_type', 'message_text', 'attachment', 'attachment_url',
            'attachment_name', 'attachment_size', 'attachment_size_mb',
            'attachment_type', 'is_read', 'read_at', 'is_deleted', 'deleted_at',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'message_id', 'school_id', 'school_name', 'created_at', 'updated_at',
            'attachment_url', 'attachment_size_mb', 'read_at', 'deleted_at'
        ]
    
    def get_attachment_url(self, obj):
        """Get the full URL for the attachment"""
        if obj.attachment:
            request = self.context.get('request')
            if request:
                return request.build_absolute_uri(obj.attachment.url)
            return obj.attachment.url
        return None
    
    def get_attachment_size_mb(self, obj):
        """Get file size in MB for display"""
        if obj.attachment_size:
            return round(obj.attachment_size / (1024 * 1024), 2)
        return None
    
    def validate(self, data):
        """Validate message content based on message type"""
        message_type = data.get('message_type', 'text')
        message_text = data.get('message_text')
        attachment = data.get('attachment')
        
        if message_type == 'text' and not message_text and not self.instance:
            raise serializers.ValidationError({
                'message_text': 'Text messages must have message_text content'
            })
        
        if message_type in ['image', 'file', 'video'] and not attachment and not self.instance:
            raise serializers.ValidationError({
                'attachment': f'{message_type.capitalize()} messages must have an attachment'
            })
        
        return data

