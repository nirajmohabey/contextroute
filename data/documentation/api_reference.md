# ContextRoute API Reference

## Authentication

All API requests require authentication using your API key:

```bash
curl -H "Authorization: Bearer YOUR_API_KEY" \
     -H "Content-Type: application/json" \
     https://api.contextroute.com/v1/transcribe
```

## Core Endpoints

### Transcription
- **POST** `/v1/transcribe` - Convert speech to text
- **GET** `/v1/transcriptions/{id}` - Retrieve transcription
- **DELETE** `/v1/transcriptions/{id}` - Delete transcription

### Integration
- **POST** `/v1/ehr/sync` - Sync with EHR system
- **GET** `/v1/ehr/status` - Check EHR connection status
- **POST** `/v1/ehr/test` - Test EHR integration

### User Management
- **GET** `/v1/users` - List users
- **POST** `/v1/users` - Create user
- **PUT** `/v1/users/{id}` - Update user
- **DELETE** `/v1/users/{id}` - Delete user

## Response Format

All responses follow this format:

```json
{
  "success": true,
  "data": {...},
  "error": null,
  "timestamp": "2024-01-15T10:30:00Z"
}
```

## Rate Limits

- **Free Tier**: 100 requests/hour
- **Professional**: 1,000 requests/hour  
- **Enterprise**: 10,000 requests/hour