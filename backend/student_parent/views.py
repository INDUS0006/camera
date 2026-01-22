import uuid
from rest_framework import viewsets, status, filters
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db import models
from .models import Parent, Notification, Fee, Communication, ChatMessage, ChatGroup
from .serializers import (
    ParentSerializer, NotificationSerializer,
    FeeSerializer, CommunicationSerializer, ChatMessageSerializer, ChatGroupSerializer
)
from main_login.permissions import IsStudentParent, IsTeacher
from rest_framework import permissions
from main_login.mixins import SchoolFilterMixin
from management_admin.models import Student
from management_admin.serializers import StudentSerializer


class ParentViewSet(SchoolFilterMixin, viewsets.ReadOnlyModelViewSet):
    """ViewSet for Parent profile"""
    queryset = Parent.objects.all()
    serializer_class = ParentSerializer
    permission_classes = [IsAuthenticated, IsStudentParent]
    
    def get_queryset(self):
        """Filter by current user and prefetch related students with their schools and users"""
        return Parent.objects.filter(user=self.request.user).prefetch_related(
            'students__school', 'students__user'
        ).select_related('user')
    
    def list(self, request, *args, **kwargs):
        """Override list to return current user's parent profile as single object"""
        import logging
        logger = logging.getLogger(__name__)
        
        try:
            logger.info(f'Fetching parent profile for user: {request.user.username} (ID: {request.user.user_id}, Email: {request.user.email})')
            parent = self.get_queryset().first()
            
            if parent:
                logger.info(f'Found parent profile: ID={parent.id}, Students count={parent.students.count()}')
                serializer = self.get_serializer(parent)
                return Response(serializer.data, status=status.HTTP_200_OK)
            else:
                logger.warning(f'Parent profile not found for user: {request.user.username} (ID: {request.user.user_id}, Email: {request.user.email})')
                
                # Try to auto-create parent profile from Student record (student and parent are same user)
                student = Student.objects.filter(user=request.user).first()
                if not student and request.user.email:
                    # Try to find student by email
                    try:
                        student = Student.objects.get(email=request.user.email)
                        # Auto-link user if not already linked
                        if not student.user:
                            student.user = request.user
                            student.save()
                    except Student.DoesNotExist:
                        pass
                
                if student:
                    # Create parent profile from student data
                    logger.info(f'Auto-creating parent profile for user: {request.user.username} from student record')
                    try:
                        # Create parent first without accessing students
                        parent = Parent(
                            user=request.user,
                            phone=student.parent_phone or student.email or '',
                            address=student.address or 'Address not provided'
                        )
                        parent.save()  # Save first to get pk
                        # Now add the student to parent's students (ManyToMany)
                        parent.students.add(student)
                        # Save again to update school_id/school_name from student
                        parent.save()
                        
                        logger.info(f'Successfully created parent profile: ID={parent.id}')
                        serializer = self.get_serializer(parent)
                        return Response(serializer.data, status=status.HTTP_200_OK)
                    except Exception as e:
                        logger.error(f'Error auto-creating parent profile: {str(e)}', exc_info=True)
                
                # If we still don't have a parent, return error
                logger.warning(f'No parent record exists in database for user: {request.user.username}')
                return Response(
                    {
                        'error': 'Parent profile not found for this user',
                        'message': 'Please ensure your account is linked to a parent profile',
                        'user_id': str(request.user.user_id),
                        'username': request.user.username,
                        'email': request.user.email
                    },
                    status=status.HTTP_404_NOT_FOUND
                )
        except Exception as e:
            logger.error(f'Error fetching parent profile: {str(e)}', exc_info=True)
            return Response(
                {
                    'error': f'Error fetching parent profile: {str(e)}',
                    'message': 'An error occurred while fetching your profile'
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class NotificationViewSet(SchoolFilterMixin, viewsets.ModelViewSet):
    """ViewSet for Notification management"""
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated, IsStudentParent]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['notification_type', 'is_read']
    search_fields = ['title', 'message']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        """Filter notifications by current user"""
        return Notification.objects.filter(recipient=self.request.user)
    
    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark notification as read"""
        notification = self.get_object()
        notification.is_read = True
        notification.save()
        return Response({'message': 'Notification marked as read'})
    
    @action(detail=False, methods=['get'])
    def unread_count(self, request):
        """Get count of unread notifications"""
        count = Notification.objects.filter(
            recipient=request.user,
            is_read=False
        ).count()
        return Response({'unread_count': count})


class FeeViewSet(SchoolFilterMixin, viewsets.ReadOnlyModelViewSet):
    """ViewSet for Fee viewing"""
    queryset = Fee.objects.all()
    serializer_class = FeeSerializer
    permission_classes = [IsAuthenticated, IsStudentParent]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'student']
    ordering_fields = ['due_date', 'created_at']
    ordering = ['-due_date']
    
    def get_queryset(self):
        """Filter fees by student's parent or student themselves"""
        user = self.request.user
        try:
            # Check if user is a parent
            parent = Parent.objects.get(user=user)
            student_ids = parent.students.values_list('id', flat=True)
            return Fee.objects.filter(student_id__in=student_ids)
        except Parent.DoesNotExist:
            try:
                # Check if user is a student
                student = Student.objects.get(user=user)
                return Fee.objects.filter(student=student)
            except Student.DoesNotExist:
                return Fee.objects.none()
    
    @action(detail=False, methods=['get'])
    def summary(self, request):
        """Get fee summary"""
        fees = self.get_queryset()
        total_pending = sum(
            float(fee.amount) for fee in fees.filter(status='pending')
        )
        total_paid = sum(
            float(fee.amount) for fee in fees.filter(status='paid')
        )
        total_overdue = sum(
            float(fee.amount) for fee in fees.filter(status='overdue')
        )
        
        return Response({
            'total_pending': total_pending,
            'total_paid': total_paid,
            'total_overdue': total_overdue,
            'total_fees': fees.count(),
        })


class CommunicationViewSet(SchoolFilterMixin, viewsets.ModelViewSet):
    """ViewSet for Communication management"""
    queryset = Communication.objects.all()
    serializer_class = CommunicationSerializer
    permission_classes = [IsAuthenticated, IsStudentParent]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['is_read']  # Removed 'sender' and 'recipient' - handled manually in get_queryset
    search_fields = ['subject', 'message']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        """Filter communications by current user, with support for username/email-based filtering"""
        from main_login.models import User
        from django.db.models import Q
        
        # Base queryset: only messages where current user is sender or recipient
        queryset = Communication.objects.filter(
            Q(recipient=self.request.user) | Q(sender=self.request.user)
        )
        
        # Handle sender and recipient filters (expects username or email)
        # IMPORTANT: Both sender AND recipient must be specified and matched together
        # to ensure we only get messages between the specific pair
        sender_param = self.request.query_params.get('sender')
        recipient_param = self.request.query_params.get('recipient')
        
        # If both sender and recipient are provided, filter for messages between them
        if sender_param and recipient_param:
            # Find both users
            sender_user = User.objects.filter(
                Q(username=sender_param) | Q(email=sender_param)
            ).first()
            recipient_user = User.objects.filter(
                Q(username=recipient_param) | Q(email=recipient_param)
            ).first()
            
            if sender_user and recipient_user:
                # Filter for messages between these two specific users (in either direction)
                queryset = queryset.filter(
                    (Q(sender=sender_user) & Q(recipient=recipient_user)) |
                    (Q(sender=recipient_user) & Q(recipient=sender_user))
                )
            else:
                # If either user not found, return empty queryset
                queryset = queryset.none()
        elif sender_param:
            # Only sender specified - filter by sender (but still restricted to current user's conversations)
            sender_user = User.objects.filter(
                Q(username=sender_param) | Q(email=sender_param)
            ).first()
            if sender_user:
                queryset = queryset.filter(sender=sender_user)
            else:
                queryset = queryset.none()
        elif recipient_param:
            # Only recipient specified - filter by recipient (but still restricted to current user's conversations)
            recipient_user = User.objects.filter(
                Q(username=recipient_param) | Q(email=recipient_param)
            ).first()
            if recipient_user:
                queryset = queryset.filter(recipient=recipient_user)
            else:
                queryset = queryset.none()
        # If neither sender nor recipient specified, return all messages for current user
        
        return queryset
    
    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark communication as read"""
        communication = self.get_object()
        if communication.recipient == request.user:
            communication.is_read = True
            communication.save()
            return Response({'message': 'Communication marked as read'})
        return Response(
            {'error': 'You can only mark your received messages as read'},
            status=status.HTTP_403_FORBIDDEN
        )


class IsTeacherOrStudentParent(permissions.BasePermission):
    """Allow both teachers and student/parent to access"""
    def has_permission(self, request, view):
        return (
            request.user and
            request.user.is_authenticated and
            request.user.role and
            (request.user.role.name == 'teacher' or request.user.role.name == 'student_parent')
        )


class ChatGroupViewSet(SchoolFilterMixin, viewsets.ModelViewSet):
    """ViewSet for ChatGroup model - Group chat management"""
    queryset = ChatGroup.objects.all()
    serializer_class = ChatGroupSerializer
    permission_classes = [IsAuthenticated, IsTeacherOrStudentParent]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['class_name', 'grade']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'name']
    ordering = ['-created_at']
    
    def get_queryset(self):
        """Filter groups where user is a member or creator"""
        from django.db.models import Prefetch
        import logging
        logger = logging.getLogger(__name__)
        
        user = self.request.user
        logger.info(f"ChatGroupViewSet.get_queryset - User: {user.username} (ID: {user.user_id})")
        
        # Optimize queries by prefetching related data
        # This prevents N+1 queries when serializing groups
        queryset = ChatGroup.objects.filter(
            models.Q(members=user) | models.Q(created_by=user)
        ).select_related('created_by', 'created_by__role').prefetch_related(
            'members',
            'members__role',
            Prefetch(
                'messages',
                queryset=ChatMessage.objects.filter(is_deleted=False).select_related('sender', 'sender__role').order_by('-created_at')
            )
        ).distinct()
        
        logger.info(f"Found {queryset.count()} groups for user {user.username}")
        for group in queryset:
            member_count = group.members.count()
            member_ids = list(group.members.values_list('user_id', flat=True))
            logger.info(f"  Group: {group.name} (ID: {group.group_id}) - Members: {member_count}, IDs: {member_ids}")
        
        return queryset
    
    def perform_create(self, serializer):
        """Create group with current user as creator"""
        from main_login.utils import get_user_school_id, get_user_school
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"ChatGroupViewSet.perform_create - Creating group by user: {self.request.user.username} (ID: {self.request.user.user_id})")
        
        # Get school info from creator
        school_id = get_user_school_id(self.request.user)
        school = get_user_school(self.request.user)
        
        # This calls the serializer's create() method which adds members
        group = serializer.save(
            created_by=self.request.user,
            school_id=school_id,
            school_name=school.school_name if school else None
        )
        
        logger.info(f"ChatGroupViewSet.perform_create - Group saved: {group.name}, Members before adding creator: {group.members.count()}")
        
        # Add creator as member (if not already added)
        if not group.members.filter(user_id=self.request.user.user_id).exists():
            group.members.add(self.request.user)
            logger.info(f"ChatGroupViewSet.perform_create - Added creator as member")
        else:
            logger.info(f"ChatGroupViewSet.perform_create - Creator already in members")
        
        logger.info(f"ChatGroupViewSet.perform_create - Final member count: {group.members.count()}")
        for member in group.members.all():
            logger.info(f"  - Final member: {member.username} (ID: {member.user_id})")
    
    @action(detail=True, methods=['post'])
    def add_members(self, request, pk=None):
        """Add members to group"""
        group = self.get_object()
        
        # Only creator can add members
        if group.created_by != request.user:
            return Response(
                {'error': 'Only group creator can add members'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        member_ids = request.data.get('member_ids', [])
        if not member_ids:
            return Response(
                {'error': 'member_ids is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        from main_login.models import User
        members = User.objects.filter(user_id__in=member_ids)
        group.members.add(*members)
        
        return Response({
            'status': 'success',
            'members_added': members.count()
        })
    
    @action(detail=True, methods=['post'])
    def remove_members(self, request, pk=None):
        """Remove members from group"""
        group = self.get_object()
        
        # Only creator can remove members
        if group.created_by != request.user:
            return Response(
                {'error': 'Only group creator can remove members'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        member_ids = request.data.get('member_ids', [])
        if not member_ids:
            return Response(
                {'error': 'member_ids is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        from main_login.models import User
        members = User.objects.filter(user_id__in=member_ids)
        group.members.remove(*members)

        # Broadcast removal to each removed member's personal channel
        try:
            from channels.layers import get_channel_layer
            from asgiref.sync import async_to_sync
            channel_layer = get_channel_layer()
            for member in members:
                # Assuming student personal channel naming convention
                student_room = f"student_{member.username.lower().replace(' ', '_')}"
                async_to_sync(channel_layer.group_send)(
                    student_room,
                    {
                        'type': 'message',
                        'message': 'You have been removed from the group',
                        'message_type': 'group_removal',
                        'group_id': str(group.group_id),
                        'group_name': group.name
                    }
                )
                # Also broadcast to the group channel so other members see the update
                group_room = f"group_{group.group_id}"
                async_to_sync(channel_layer.group_send)(
                    group_room,
                    {
                        'type': 'chat.message',
                        'type_msg': 'info',
                        'message': f'{member.username} was removed from the group',
                        'sender': 'System',
                        'group_id': str(group.group_id),
                        'timestamp': str(uuid.uuid4()) # dummy for uniqueness if needed, but usually timestamp is better
                    }
                )
        except Exception as e:
            print(f"Error broadcasting removal: {e}")
        
        return Response({
            'status': 'success',
            'members_removed': members.count()
        })
    
    @action(detail=True, methods=['get'])
    def get_members(self, request, pk=None):
        """Get detailed member list with class/grade/role info"""
        group = self.get_object()
        
        # Get creator info
        creator_name = "Unknown"
        if group.created_by:
            creator_name = f"{group.created_by.first_name} {group.created_by.last_name}".strip() or group.created_by.username
            
        members_data = []
        for member in group.members.all():
            role_name = member.role.name if member.role else 'unknown'
            member_info = {
                'user_id': str(member.user_id),
                'username': member.username,
                'first_name': member.first_name,
                'last_name': member.last_name,
                'full_name': f"{member.first_name} {member.last_name}".strip() or member.username,
                'role': role_name,
                'class_name': None,
                'section': None,
                'grade': None,
                'subject': None,
            }
            
            # Try to get student details
            if role_name == 'student_parent':
                try:
                    from management_admin.models import Student
                    student = Student.objects.filter(user=member).first()
                    if student:
                        if student.class_obj:
                            member_info['class_name'] = student.class_obj.name
                            member_info['section'] = student.class_obj.section
                        member_info['grade'] = student.grade
                except:
                    pass
            
            # Try to get teacher details
            elif role_name == 'teacher':
                try:
                    from management_admin.models import Teacher
                    teacher = Teacher.objects.filter(user=member).first()
                    if teacher:
                        member_info['subject'] = teacher.subject_specialization
                except:
                    pass
            
            members_data.append(member_info)
        
        return Response({
            'group_id': str(group.group_id),
            'group_name': group.name,
            'created_by': creator_name,
            'created_by_id': str(group.created_by.user_id) if group.created_by else None,
            'member_count': len(members_data),
            'members': members_data
        })


class ChatMessageViewSet(SchoolFilterMixin, viewsets.ModelViewSet):
    """ViewSet for ChatMessage model - Real-time chat messages (WhatsApp/Telegram-like)"""
    queryset = ChatMessage.objects.all()
    serializer_class = ChatMessageSerializer
    permission_classes = [IsAuthenticated, IsTeacherOrStudentParent]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['message_type', 'is_read']
    search_fields = ['message_text']
    ordering_fields = ['created_at']
    ordering = ['-created_at']
    
    def _normalize_name(self, name):
        """Helper to normalize usernames/names for room IDs, matching frontend logic"""
        if not name: return ''
        import re
        # Convert to lowercase, strip trailing/leading spaces
        normalized = str(name).lower().strip()
        # Replace spaces with underscores
        normalized = normalized.replace(' ', '_')
        # Remove any character that isn't alphanumeric or underscore
        normalized = re.sub(r'[^a-z0-9_]', '', normalized)
        return normalized

    def _get_user_by_identifier(self, identifier):
        """
        Helper to find user by username, email, or name (First Last).
        Mirrors the logic in TeacherStudentChatConsumer.
        """
        from main_login.models import User
        if not identifier:
            return None
            
        # 0. Try user_id (UUID)
        try:
            import uuid
            # Check if it's a valid UUID
            uuid.UUID(str(identifier))
            user = User.objects.filter(user_id=identifier).first()
            if user: return user
        except (ValueError, TypeError):
            pass
            
        # 1. Try username
        user = User.objects.filter(username=identifier).first()
        if user: return user
        
        # 2. Try email
        user = User.objects.filter(email=identifier).first()
        if user: return user
        
        # 3. Try Name (First Last)
        # Handle normalized names with underscores
        name_parts = identifier.split('_')
        if len(name_parts) >= 2:
            first = name_parts[0]
            last = name_parts[1]
            user = User.objects.filter(first_name__iexact=first, last_name__iexact=last).first()
            if user: return user
            
        # Handle regular names with spaces
        if ' ' in identifier:
            parts = identifier.split(' ', 1)
            if len(parts) == 2:
                 user = User.objects.filter(first_name__iexact=parts[0], last_name__iexact=parts[1]).first()
                 if user: return user
                 
        return None

    def get_queryset(self):
        """Filter chat messages by current user or group context"""
        from main_login.models import User
        from django.db.models import Q

        # For detail views (retrieve, delete, etc.), allow access to any message the user is part of
        if self.action != 'list':
            return ChatMessage.objects.filter(
                Q(sender=self.request.user) | 
                Q(recipient=self.request.user) |
                Q(group__members=self.request.user)
            ).filter(is_deleted=False).distinct()
        
        # LIST ACTION - Strict filtering to separate groups and DMs
        # Check for group_id parameter first
        group_id = self.request.query_params.get('group_id')
        
        if group_id:
            # GROUP CHAT STRATEGY
            # Return all messages for this group
            # Note: In a production app, checking membership here is good practice
            return ChatMessage.objects.filter(
                group__group_id=group_id, 
                is_deleted=False
            ).order_by('created_at')

        # INDIVIDUAL CHAT STRATEGY (1-to-1)
        # Base queryset: messages involving current user, EXCLUDING group messages
        queryset = ChatMessage.objects.filter(
            (Q(recipient=self.request.user) | Q(sender=self.request.user)) &
            Q(group__isnull=True),  # CRITICAL: Exclude group messages to prevent mixing!
            is_deleted=False
        )
        
        # Handle filtering parameters
        sender_param = self.request.query_params.get('sender')
        recipient_param = self.request.query_params.get('recipient')
        other_user_param = self.request.query_params.get('other_user') or self.request.query_params.get('other_user_id')
        
        # Priority 1: other_user (explicit 1-on-1 conversation)
        if other_user_param:
            other_user = self._get_user_by_identifier(other_user_param)
            if other_user:
                queryset = queryset.filter(
                    (Q(sender=self.request.user) & Q(recipient=other_user)) |
                    (Q(sender=other_user) & Q(recipient=self.request.user))
                )
            else:
                queryset = queryset.none()
        
        # Priority 2: both sender and recipient provided (older API style)
        elif sender_param and recipient_param:
            sender_user = self._get_user_by_identifier(sender_param)
            recipient_user = self._get_user_by_identifier(recipient_param)
            
            if sender_user and recipient_user:
                # If one is current user, filter for conversation with the other
                if sender_user == self.request.user:
                     queryset = queryset.filter(
                        (Q(sender=self.request.user) & Q(recipient=recipient_user)) |
                        (Q(sender=recipient_user) & Q(recipient=self.request.user))
                    )
                elif recipient_user == self.request.user:
                     queryset = queryset.filter(
                        (Q(sender=self.request.user) & Q(recipient=sender_user)) |
                        (Q(sender=sender_user) & Q(recipient=self.request.user))
                    )
                else:
                    # Current user not involved in params? 
                    # Base queryset limits to messages involving self, so this might return empty unless we are admin
                    # For now, align with base queryset constraint
                    queryset = queryset.filter(
                        (Q(sender=sender_user) & Q(recipient=recipient_user)) |
                        (Q(sender=recipient_user) & Q(recipient=sender_user))
                    )
            else:
                queryset = queryset.none()
                
        return queryset

    def perform_create(self, serializer):
        """
        Create a new chat message and broadcast it to relevant Channels groups.
        """
        import os
        from channels.layers import get_channel_layer
        from asgiref.sync import async_to_sync
        from main_login.models import User
        from django.conf import settings
        
        # Determine message type if not provided or if it's text but there's an attachment
        message_type = self.request.data.get('message_type', 'text')
        attachment = self.request.FILES.get('attachment')
        
        if attachment and message_type == 'text':
            # Auto-detect type based on extension
            ext = os.path.splitext(attachment.name)[1].lower()
            if ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']:
                message_type = 'image'
            elif ext in ['.mp4', '.avi', '.mov', '.mkv']:
                message_type = 'video'
            else:
                message_type = 'file'
        
        recipient = None
        group = None
        
        # Check if this is a group message
        group_id = self.request.data.get('group_id')
        if group_id:
            try:
                group = ChatGroup.objects.get(group_id=group_id)
                # Check if sender is a member
                if not group.members.filter(user_id=self.request.user.user_id).exists():
                    raise ValueError("You are not a member of this group")
            except ChatGroup.DoesNotExist:
                raise ValueError("Group not found")
        else:
            # Get recipient for 1-to-1 message
            recipient_id = self.request.data.get('recipient_id')
            recipient_username = self.request.data.get('recipient')
            
            if recipient_id:
                recipient = User.objects.filter(user_id=recipient_id).first()
            elif recipient_username:
                recipient = self._get_user_by_identifier(recipient_username)
                
            if not recipient:
                raise ValueError("Recipient not found")

        # Save the message
        instance = serializer.save(
            sender=self.request.user,
            recipient=recipient,
            group=group,
            message_type=message_type
        )
        
        # Get sender name
        sender_name = self.request.user.username
        if self.request.user.first_name or self.request.user.last_name:
            sender_name = f"{self.request.user.first_name or ''} {self.request.user.last_name or ''}".strip() or self.request.user.username

        # Broadcast via Channels
        try:
            channel_layer = get_channel_layer()
            
            # Determine room_id and group_name
            if group:
                # Group message
                group_name = f'group_{group.group_id}'
                broadcast_data = {
                    'type': 'chat.message',
                    'sender': sender_name,
                    'sender_username': self.request.user.username,
                    'sender_id': str(self.request.user.user_id),
                    'group_id': str(group.group_id),
                    'group_name': group.name,
                    'message': instance.message_text or f"[{message_type}] {instance.attachment_name}",
                    'message_type': instance.message_type,
                    'message_id': str(instance.message_id),
                    'timestamp': instance.created_at.isoformat(),
                    'attachment_url': self.request.build_absolute_uri(instance.attachment.url) if instance.attachment else None,
                    'attachment_name': instance.attachment_name,
                    'replied_to_id': str(instance.replied_to.message_id) if instance.replied_to else None,
                }
            else:
                # 1-to-1 message
                # Use normalized usernames to match frontend subscription logic
                s_name = self._normalize_name(self.request.user.username)
                r_name = self._normalize_name(recipient.username)
                usernames = sorted([s_name, r_name])
                room_id = "_".join(usernames)
                
                # Simple check for chat type
                chat_type = 'teacher-student'
                if (self.request.user.role and self.request.user.role.name == 'student_parent' and 
                    recipient.role and recipient.role.name == 'student_parent'):
                    chat_type = 'teacher-student'
                
                group_name = f'{chat_type}_{room_id}'
                
                broadcast_data = {
                    'type': 'chat.message',
                    'sender': sender_name,
                    'sender_username': self.request.user.username,
                    'sender_id': str(self.request.user.user_id),
                    'recipient': recipient.username,
                    'recipient_id': str(recipient.user_id),
                    'message': instance.message_text or f"[{message_type}] {instance.attachment_name}",
                    'message_type': instance.message_type,
                    'message_id': str(instance.message_id),
                    'timestamp': instance.created_at.isoformat(),
                    'attachment_url': self.request.build_absolute_uri(instance.attachment.url) if instance.attachment else None,
                    'attachment_name': instance.attachment_name,
                    'replied_to_id': str(instance.replied_to.message_id) if instance.replied_to else None,
                }
            
            async_to_sync(channel_layer.group_send)(group_name, broadcast_data)
            
        except Exception as e:
            # Don't fail the request if broadcasting fails
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to broadcast chat message: {str(e)}")
    
    @action(detail=True, methods=['post'])
    def mark_read(self, request, pk=None):
        """Mark chat message as read"""
        chat_message = self.get_object()
        if chat_message.recipient == request.user:
            chat_message.mark_as_read()
            return Response({'message': 'Message marked as read'})
        return Response(
            {'error': 'You can only mark your received messages as read'},
            status=status.HTTP_403_FORBIDDEN
        )

    @action(detail=False, methods=['post'], url_path='mark_conversation_read')
    def mark_conversation_read(self, request):
        """
        Mark all messages in a conversation as read.
        Expects 'other_user_id' in request data.
        Sets is_read=True and read_at timestamp for all unread messages.
        """
        import logging
        from django.utils import timezone
        logger = logging.getLogger(__name__)
        
        other_user_id = request.data.get('other_user_id')
        if not other_user_id:
            return Response(
                {'error': 'other_user_id is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            # Get current user
            current_user = request.user
            logger.info(f'Marking conversation as read: {current_user.user_id} with {other_user_id}')
            
            # Mark all unread messages from other_user to current_user as read
            updated_count = ChatMessage.objects.filter(
                sender_id=other_user_id,
                recipient=current_user,
                is_read=False
            ).update(
                is_read=True,
                read_at=timezone.now()
            )
            
            logger.info(f'Successfully marked {updated_count} messages as read in conversation with {other_user_id}')
            
            return Response({
                'status': 'success',
                'messages_marked_read': updated_count
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            logger.error(f'Error marking conversation as read: {str(e)}')
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=False, methods=['get'])
    def conversations(self, request):
        """
        Get list of conversations (unique users) with last message and unread count.
        simulates WhatsApp/Telegram home screen.
        """
        user = request.user
        from django.db.models import Q, Max, Count, F
        from main_login.serializers import UserSerializer
        from main_login.models import User

        # get all messages involving the user
        # We need to find all unique 'other_user' involved in chats
        sent_to = ChatMessage.objects.filter(sender=user).values_list('recipient', flat=True).distinct()
        received_from = ChatMessage.objects.filter(recipient=user).values_list('sender', flat=True).distinct()
        
        # Combine and unique
        contact_ids = set(list(sent_to) + list(received_from))
        
        conversations = []
        
        for contact_id in contact_ids:
            try:
                contact = User.objects.get(pk=contact_id)
            except User.DoesNotExist:
                continue
                
            # Get last message
            last_msg = ChatMessage.objects.filter(
                (Q(sender=user) & Q(recipient=contact)) |
                (Q(sender=contact) & Q(recipient=user))
            ).filter(is_deleted=False).order_by('-created_at').first()
            
            if not last_msg:
                continue
                
            # Get unread count (messages sent BY contact TO user that are unread)
            unread_count = ChatMessage.objects.filter(
                sender=contact,
                recipient=user,
                is_read=False,
                is_deleted=False
            ).count()
            
            # Serialize contact (basic info)
            contact_data = {
                'id': contact.user_id,
                'username': contact.username,
                'first_name': contact.first_name,
                'last_name': contact.last_name,
                'email': contact.email,
                'role': contact.role.name if contact.role else None,
                # Add profile photo logic if needed
            }
            
            conversations.append({
                'contact': contact_data,
                'last_message': ChatMessageSerializer(last_msg).data,
                'unread_count': unread_count,
                'timestamp': last_msg.created_at
            })
            
        # Sort by timestamp desc
        conversations.sort(key=lambda x: x['timestamp'], reverse=True)
        
        return Response(conversations)
    
    @action(detail=True, methods=['post'])
    def delete_message(self, request, pk=None):
        """Soft delete a message"""
        message = self.get_object()
        
        # Only sender can delete their own messages
        if message.sender != request.user:
            return Response(
                {'error': 'You can only delete your own messages'},
                status=status.HTTP_403_FORBIDDEN
            )
        
        # Soft delete
        message.is_deleted = True
        message.deleted_at = timezone.now()
        message.save()
        
        return Response({
            'status': 'success',
            'message': 'Message deleted successfully'
        })


class StudentDashboardViewSet(viewsets.ViewSet):
    """ViewSet for Student Dashboard"""
    permission_classes = [IsAuthenticated, IsStudentParent]
    
    @action(detail=False, methods=['get'])
    def overview(self, request):
        """Get student dashboard overview"""
        user = request.user
        try:
            student = Student.objects.get(user=user)
            
            # Get recent data
            recent_attendances = Attendance.objects.filter(
                student=student
            ).order_by('-date')[:5]
            
            recent_assignments = Assignment.objects.filter(
                class_obj__class_students__student=student
            ).order_by('-created_at')[:5]
            
            recent_grades = Grade.objects.filter(
                student=student
            ).order_by('-created_at')[:5]
            
            unread_notifications = Notification.objects.filter(
                recipient=user,
                is_read=False
            ).count()
            
            return Response({
                'student_id': student.student_id,
                'class_name': student.class_name,
                'section': student.section,
                'recent_attendances_count': recent_attendances.count(),
                'recent_assignments_count': recent_assignments.count(),
                'recent_grades_count': recent_grades.count(),
                'unread_notifications': unread_notifications,
            })
        except Student.DoesNotExist:
            return Response(
                {'error': 'Student profile not found'},
                status=status.HTTP_404_NOT_FOUND
            )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def student_profile(request):
    """Get current logged-in student's profile"""
    # First try to find by user relationship (use first() since ForeignKey allows multiple)
    student = Student.objects.filter(user=request.user).first()
    
    if student:
        serializer = StudentSerializer(student)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    # If not found by user, try to find by email
    if request.user.email:
        try:
            # Email is primary key, so get() is safe here
            student = Student.objects.get(email=request.user.email)
            # Auto-link the user if not already linked
            if not student.user:
                student.user = request.user
                student.save()
            serializer = StudentSerializer(student)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Student.DoesNotExist:
            pass
    
    return Response(
        {'error': 'Student profile not found for this user'},
        status=status.HTTP_404_NOT_FOUND
    )

