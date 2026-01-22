import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ApiService {
  static const _base = 'http://localhost:8000/api/management-admin';
  static const teachersEndpoint = '$_base/teachers/';
  static const studentsEndpoint = '$_base/students/';

  /// Get authentication headers with token (private)
  static Future<Map<String, String>> _getAuthHeaders() async {
    final headers = <String, String>{
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };
    
    try {
      final prefs = await SharedPreferences.getInstance();
      final token = prefs.getString('access_token');
      if (token != null) {
        headers['Authorization'] = 'Bearer $token';
      }
    } catch (e) {
      debugPrint('Error getting auth headers: $e');
    }
    
    return headers;
  }

  /// Get authentication headers with token (public)
  static Future<Map<String, String>> getAuthHeaders() async {
    return await _getAuthHeaders();
  }

  static Future<List<dynamic>> fetchStudents() async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .get(Uri.parse(studentsEndpoint), headers: headers)
          .timeout(const Duration(seconds: 30));
      
      debugPrint('Fetch students status: ${resp.statusCode}');
      final bodyPreview = resp.body.length > 200 ? resp.body.substring(0, 200) : resp.body;
      debugPrint('Fetch students response preview: $bodyPreview');
      
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) {
          debugPrint('Fetched ${data.length} students');
          return data;
        }
        if (data is Map && data.containsKey('results')) {
          final results = data['results'] as List;
          debugPrint('Fetched ${results.length} students from paginated response');
          return results;
        }
        debugPrint('No students found in response');
        return [];
      }
      throw Exception('Failed to fetch students: ${resp.statusCode}');
    } catch (e) {
      debugPrint('Error fetching students: $e');
      rethrow;
    }
  }

  static Future<List<dynamic>> fetchTeachers() async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .get(Uri.parse(teachersEndpoint), headers: headers)
          .timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) {
          debugPrint('Fetched ${data.length} teachers');
          return data;
        }
        if (data is Map && data.containsKey('results')) {
          final results = data['results'] as List;
          debugPrint('Fetched ${results.length} teachers from paginated response');
          return results;
        }
        return [];
      }
      throw Exception('Failed to fetch teachers: ${resp.statusCode}');
    } catch (e) {
      debugPrint('Error fetching teachers: $e');
      rethrow;
    }
  }

  /// Fetch current logged-in teacher's profile
  static Future<Map<String, dynamic>?> fetchTeacherProfile() async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .get(Uri.parse('http://localhost:8000/api/teacher/profile/'), headers: headers)
          .timeout(const Duration(seconds: 30));
      if (resp.statusCode == 200) {
        return jsonDecode(resp.body) as Map<String, dynamic>;
      }
      debugPrint('Failed to fetch teacher profile: ${resp.statusCode}');
      return null;
    } catch (e) {
      debugPrint('Failed to fetch teacher profile: $e');
      return null;
    }
  }

  /// Fetch all communications for the teacher
  static Future<List<dynamic>> fetchCommunications() async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .get(Uri.parse('http://localhost:8000/api/teacher/communications/'), headers: headers)
          .timeout(const Duration(seconds: 30));
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) return data;
        return [];
      }
      return [];
    } catch (e) {
      throw Exception('Failed to fetch communications: $e');
    }
  }

  /// Fetch chat messages between two users using ChatMessage API (new WhatsApp/Telegram-like chat)
  /// Uses the new ChatMessage model endpoint for real-time chat history
  static Future<List<Map<String, dynamic>>> fetchChatMessages(String senderUsername, String recipientUsername, {String? otherUserId, String? groupId}) async {
    try {
      final headers = await _getAuthHeaders();
      final queryParams = {
        'sender': senderUsername,
        'recipient': recipientUsername,
      };
      if (otherUserId != null) {
        queryParams['other_user_id'] = otherUserId;
      }
      if (groupId != null) {
        queryParams['group_id'] = groupId;
      }
      
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-messages/').replace(
        queryParameters: queryParams,
      );
      final resp = await http.get(uri, headers: headers).timeout(const Duration(seconds: 30));
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) {
          return List<Map<String, dynamic>>.from(data);
        }
        if (data is Map && data.containsKey('results')) {
          return List<Map<String, dynamic>>.from(data['results'] as List);
        }
        return [];
      }
      debugPrint('Failed to fetch chat messages: ${resp.statusCode}');
      return [];
    } catch (e) {
      debugPrint('Failed to fetch chat messages: $e');
      return [];
    }
  }

  /// Fetch list of active conversations with unread counts
  static Future<List<Map<String, dynamic>>> fetchConversations() async {
    try {
      final headers = await _getAuthHeaders();
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-messages/conversations/');
      final resp = await http.get(uri, headers: headers).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) {
          return List<Map<String, dynamic>>.from(data);
        }
        return [];
      }
      debugPrint('Failed to fetch conversations: ${resp.statusCode}');
      return [];
    } catch (e) {
      debugPrint('Error fetching conversations: $e');
      return [];
    }
  }

  /// Mark all messages in a conversation as read
  static Future<bool> markConversationRead(String senderId) async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http.post(
        Uri.parse('http://localhost:8000/api/student-parent/chat-messages/mark_conversation_read/'),
        headers: headers,
        body: jsonEncode({'other_user_id': senderId}),
      ).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        debugPrint('Successfully marked conversation with $senderId as read');
        return true;
      }
      debugPrint('Failed to mark conversation read: ${resp.statusCode}');
      return false;
    } catch (e) {
      debugPrint('Error marking conversation read: $e');
      return false;
    }
  }

  /// Mark all messages in a group as read
  static Future<bool> markGroupRead(String groupId) async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http.post(
        Uri.parse('http://localhost:8000/api/student-parent/chat-messages/mark_conversation_read/'),
        headers: headers,
        body: jsonEncode({'group_id': groupId}),
      ).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        debugPrint('Successfully marked group $groupId as read');
        return true;
      }
      debugPrint('Failed to mark group read: ${resp.statusCode}');
      return false;
    } catch (e) {
      debugPrint('Error marking group read: $e');
      return false;
    }
  }

  /// Fetch chat history with a specific user
  /// @deprecated Use fetchChatMessages instead for real-time chat. This is kept for backward compatibility.
  static Future<List<dynamic>> fetchChatHistory(String userId) async {
    try {
      final headers = await _getAuthHeaders();
      final uri = Uri.parse('http://localhost:8000/api/teacher/chat-history/').replace(
        queryParameters: {'user_id': userId},
      );
      final resp = await http.get(uri, headers: headers).timeout(const Duration(seconds: 30));
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) return data;
        return [];
      }
      return [];
    } catch (e) {
      debugPrint('Failed to fetch chat history: $e');
      return [];
    }
  }

  /// Fetch students from teacher's assigned classes via class-students endpoint
  static Future<List<dynamic>> fetchStudentsFromClasses() async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .get(Uri.parse('http://localhost:8000/api/teacher/class-students/'), headers: headers)
          .timeout(const Duration(seconds: 30));
      
      debugPrint('Fetch class-students status: ${resp.statusCode}');
      final bodyPreview = resp.body.length > 200 ? resp.body.substring(0, 200) : resp.body;
      debugPrint('Fetch class-students response preview: $bodyPreview');
      
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        List<dynamic> classStudents = [];
        if (data is List) {
          classStudents = data;
        } else if (data is Map && data.containsKey('results')) {
          classStudents = data['results'] as List;
        }
        
        debugPrint('Fetched ${classStudents.length} class-student records');
        
        // Extract unique students from class-student records
        final studentsMap = <String, dynamic>{};
        for (var cs in classStudents) {
          try {
            final student = cs['student'];
            if (student != null && student is Map) {
              // Try multiple possible ID fields
              final studentId = student['id']?.toString() ?? 
                               student['student_id']?.toString() ?? 
                               student['user']?['user_id']?.toString() ?? '';
              
              if (studentId.isNotEmpty && !studentsMap.containsKey(studentId)) {
                // Ensure the student object has all necessary fields
                // If student comes from class-student, it might need user data merged
                final studentData = Map<String, dynamic>.from(student);
                
                // If student doesn't have 'user' field but has user data directly, structure it
                if (!studentData.containsKey('user') && studentData.containsKey('username')) {
                  studentData['user'] = {
                    'user_id': studentData['user_id'] ?? studentData['id'],
                    'username': studentData['username'],
                    'first_name': studentData['first_name'] ?? '',
                    'last_name': studentData['last_name'] ?? '',
                  };
                }
                
                studentsMap[studentId] = studentData;
              }
            }
          } catch (e) {
            debugPrint('Error processing class-student record: $e');
          }
        }
        
        final uniqueStudents = studentsMap.values.toList();
        debugPrint('Extracted ${uniqueStudents.length} unique students from classes');
        return uniqueStudents;
      } else {
        debugPrint('Failed to fetch class-students: ${resp.statusCode} - ${resp.body}');
      }
      return [];
    } catch (e) {
      debugPrint('Error fetching students from classes: $e');
      return [];
    }
  }
  /// Send a message with an optional attachment via REST API
  static Future<Map<String, dynamic>?> sendMessageWithAttachment({
    required String recipient,
    String? messageText,
    String? filePath,
    List<int>? fileBytes,
    String? fileName,
    String messageType = 'text',
    String? otherUserId,
    String? groupId,
    String? repliedTo,
  }) async {
    try {
      final headers = await _getAuthHeaders();
      // Remove Content-Type from headers as MultipartRequest will set its own
      final authHeaders = Map<String, String>.from(headers)..remove('Content-Type');
      
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-messages/');
      final request = http.MultipartRequest('POST', uri);
      request.headers.addAll(authHeaders);
      
      // Add text fields
      if (groupId != null) {
        request.fields['group_id'] = groupId;
      } else {
        request.fields['recipient'] = recipient;
        if (otherUserId != null) {
          request.fields['recipient_id'] = otherUserId;
        }
      }
      
      if (messageText != null) request.fields['message_text'] = messageText;
      request.fields['message_type'] = messageType;
      
      if (repliedTo != null) {
        request.fields['replied_to'] = repliedTo;
      }
      
      // Platform-specific file handling
      if (fileBytes != null && fileName != null) {
        // Web platform: use bytes
        request.files.add(http.MultipartFile.fromBytes(
          'attachment',
          fileBytes,
          filename: fileName,
        ));
      } else if (filePath != null) {
        // Mobile/Desktop platform: use file path
        request.files.add(await http.MultipartFile.fromPath('attachment', filePath));
      }
      
      final streamedResponse = await request.send().timeout(const Duration(seconds: 60));
      final resp = await http.Response.fromStream(streamedResponse);
      
      if (resp.statusCode == 201 || resp.statusCode == 200) {
        return jsonDecode(resp.body) as Map<String, dynamic>;
      }
      debugPrint('Failed to send message with attachment: ${resp.statusCode} - ${resp.body}');
      return null;
    } catch (e) {
      debugPrint('Error sending message with attachment: $e');
      return null;
    }
  }

  /// Fetch chat groups for current user
  static Future<List<dynamic>> fetchGroups() async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .get(Uri.parse('http://localhost:8000/api/student-parent/chat-groups/'), headers: headers)
          .timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        final data = jsonDecode(resp.body);
        if (data is List) {
          debugPrint('Fetched ${data.length} groups');
          return data;
        }
        if (data is Map && data.containsKey('results')) {
          final results = data['results'] as List;
          debugPrint('Fetched ${results.length} groups from paginated response');
          return results;
        }
        return [];
      }
      throw Exception('Failed to fetch groups: ${resp.statusCode}');
    } catch (e) {
      debugPrint('Error fetching groups: $e');
      rethrow;
    }
  }

  /// Create a new chat group
  static Future<Map<String, dynamic>> createGroup(Map<String, dynamic> groupData) async {
    try {
      final headers = await _getAuthHeaders();
      final resp = await http
          .post(
            Uri.parse('http://localhost:8000/api/student-parent/chat-groups/'),
            headers: headers,
            body: jsonEncode(groupData),
          )
          .timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200 || resp.statusCode == 201) {
        final data = jsonDecode(resp.body);
        debugPrint('Created group: ${data['name']}');
        return data;
      }
      throw Exception('Failed to create group: ${resp.statusCode} - ${resp.body}');
    } catch (e) {
      debugPrint('Error creating group: $e');
      rethrow;
    }
  }

  /// Delete a message (soft delete)
  static Future<bool> deleteMessage(String messageId) async {
    try {
      final headers = await _getAuthHeaders();
      // Use the delete_message action on the message detail endpoint
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-messages/$messageId/delete_message/');
      
      final resp = await http.post(uri, headers: headers).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        debugPrint('Message deleted successfully: $messageId');
        return true;
      }
      debugPrint('Failed to delete message: ${resp.statusCode} - ${resp.body}');
      return false;
    } catch (e) {
      debugPrint('Error deleting message: $e');
      return false;
    }
  }

  /// Get detailed group members with class/grade info
  static Future<Map<String, dynamic>> getGroupMembers(String groupId) async {
    try {
      final headers = await _getAuthHeaders();
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-groups/$groupId/get_members/');
      
      final resp = await http.get(uri, headers: headers).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        return jsonDecode(resp.body) as Map<String, dynamic>;
      }
      debugPrint('Failed to fetch group members: ${resp.statusCode}');
      return {};
    } catch (e) {
      debugPrint('Error fetching group members: $e');
      return {};
    }
  }

  /// Update group name
  static Future<bool> updateGroupName(String groupId, String newName) async {
    try {
      final headers = await _getAuthHeaders();
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-groups/$groupId/');
      
      final resp = await http.patch(
        uri, 
        headers: headers,
        body: jsonEncode({'name': newName}),
      ).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        debugPrint('Group name updated successfully');
        return true;
      }
      debugPrint('Failed to update group name: ${resp.statusCode} - ${resp.body}');
      return false;
    } catch (e) {
      debugPrint('Error updating group name: $e');
      return false;
    }
  }

  /// Remove members from group
  static Future<bool> removeGroupMember(String groupId, String userId) async {
    try {
      final headers = await _getAuthHeaders();
      final uri = Uri.parse('http://localhost:8000/api/student-parent/chat-groups/$groupId/remove_members/');
      
      final resp = await http.post(
        uri, 
        headers: headers,
        body: jsonEncode({'member_ids': [userId]}),
      ).timeout(const Duration(seconds: 30));
      
      if (resp.statusCode == 200) {
        debugPrint('Member removed successfully');
        return true;
      }
      debugPrint('Failed to remove member: ${resp.statusCode} - ${resp.body}');
      return false;
    } catch (e) {
      debugPrint('Error removing member: $e');
      return false;
    }
  }
}


