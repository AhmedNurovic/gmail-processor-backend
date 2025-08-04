# Manual Testing Plan - Email Processing Backend

## 🎯 **Testing Objectives**
- Verify all API endpoints work correctly
- Test Google OAuth authentication flow
- Validate email processing and AI features
- Confirm database operations
- Test error handling and edge cases

## 📋 **Prerequisites Setup**

### 1. Environment Files Required
You need to create a `.env` file in the `/backend` directory with the following variables:

```bash
# Copy from .env.example and fill in real values
cp .env.example .env
```

### 2. Required Environment Variables

#### **Database Configuration**
```bash
DATABASE_URL=sqlite:///./email_processor.db  # For local testing
# OR for PostgreSQL:
# DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/email_processor
```

#### **Google OAuth 2.0 (REQUIRED)**
```bash
GOOGLE_CLIENT_ID=your_google_client_id_here
GOOGLE_CLIENT_SECRET=your_google_client_secret_here
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/google/callback
```

#### **Security Keys (REQUIRED)**
```bash
JWT_SECRET_KEY=your-super-secret-jwt-key-here-make-it-long-and-random
ENCRYPTION_KEY=your-32-character-encryption-key-here-exactly-32-chars
```

#### **OpenAI API (OPTIONAL - for AI features)**
```bash
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-3.5-turbo
OPENAI_MAX_TOKENS=500
OPENAI_TEMPERATURE=0.3
```

#### **Frontend Integration**
```bash
FRONTEND_DASHBOARD_URL=http://localhost:3000/dashboard
```

## 🚀 **Testing Phases**

### **Phase 1: Server Startup & Health Checks**

#### Test 1.1: Start Backend Server
```bash
cd backend
python main.py
```
**Expected**: Server starts on http://localhost:8000

#### Test 1.2: Health Check Endpoints
```bash
# Basic health check
curl http://localhost:8000/health

# Database health check (may fail if no DB setup)
curl http://localhost:8000/health/db

# API documentation
# Open browser: http://localhost:8000/docs
```

### **Phase 2: Google OAuth Authentication**

#### Test 2.1: OAuth Login Initiation
```bash
# Method 1: Browser
# Open: http://localhost:8000/auth/google/login
# Should redirect to Google OAuth consent screen

# Method 2: cURL (get redirect URL)
curl -v http://localhost:8000/auth/google/login
```

#### Test 2.2: Complete OAuth Flow
1. Follow Google OAuth consent screen
2. Grant permissions for Gmail access
3. Should redirect back to callback URL
4. Should create/update user in database
5. Should set JWT cookie

#### Test 2.3: Check Authentication Status
```bash
# After OAuth, check current user
curl -b cookies.txt http://localhost:8000/auth/me

# Or in browser with dev tools to see cookies
```

### **Phase 3: Categories CRUD API**

#### Test 3.1: Create Category
```bash
# POST /categories
curl -X POST http://localhost:8000/categories/ \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{"name": "Work", "description": "Work-related emails"}'
```

#### Test 3.2: List Categories
```bash
# GET /categories
curl -b cookies.txt http://localhost:8000/categories/
```

#### Test 3.3: Update Category
```bash
# PUT /categories/{category_id}
curl -X PUT http://localhost:8000/categories/{CATEGORY_ID} \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{"name": "Work Updated", "description": "Updated description"}'
```

#### Test 3.4: Delete Category
```bash
# DELETE /categories/{category_id}
curl -X DELETE http://localhost:8000/categories/{CATEGORY_ID} \
  -b cookies.txt
```

### **Phase 4: Gmail Integration**

#### Test 4.1: Process Emails from Gmail
```bash
# POST /gmail/process
curl -X POST http://localhost:8000/gmail/process \
  -b cookies.txt
```

#### Test 4.2: Get Gmail Stats
```bash
# GET /gmail/stats
curl -b cookies.txt http://localhost:8000/gmail/stats
```

#### Test 4.3: List Gmail Emails
```bash
# GET /gmail/emails
curl -b cookies.txt http://localhost:8000/gmail/emails
```

### **Phase 5: Emails API**

#### Test 5.1: List Processed Emails (Paginated)
```bash
# GET /emails (default pagination)
curl -b cookies.txt http://localhost:8000/emails/

# GET /emails with pagination
curl -b cookies.txt "http://localhost:8000/emails/?page=1&page_size=10"

# GET /emails with category filter
curl -b cookies.txt "http://localhost:8000/emails/?category_id={CATEGORY_ID}"
```

#### Test 5.2: Get Full Email Content
```bash
# GET /emails/{email_id}
curl -b cookies.txt http://localhost:8000/emails/{EMAIL_ID}
```

### **Phase 6: Email Processor Background Task**

#### Test 6.1: Manual Email Processing
```bash
# POST /email-processor/process-now
curl -X POST http://localhost:8000/email-processor/process-now \
  -b cookies.txt
```

#### Test 6.2: Check Processor Status
```bash
# GET /email-processor/status
curl -b cookies.txt http://localhost:8000/email-processor/status
```

#### Test 6.3: Start Background Processing
```bash
# POST /email-processor/start-background
curl -X POST http://localhost:8000/email-processor/start-background \
  -b cookies.txt
```

#### Test 6.4: Stop Background Processing
```bash
# POST /email-processor/stop-background
curl -X POST http://localhost:8000/email-processor/stop-background \
  -b cookies.txt
```

#### Test 6.5: Get/Update Configuration
```bash
# GET /email-processor/configuration
curl -b cookies.txt http://localhost:8000/email-processor/configuration

# PUT /email-processor/configuration
curl -X PUT http://localhost:8000/email-processor/configuration \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{"processing_interval": 600, "batch_size": 25}'
```

### **Phase 7: Error Handling & Edge Cases**

#### Test 7.1: Unauthenticated Requests
```bash
# Should return 401 Unauthorized
curl http://localhost:8000/categories/
curl http://localhost:8000/emails/
```

#### Test 7.2: Invalid Data
```bash
# Invalid category creation
curl -X POST http://localhost:8000/categories/ \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{"name": "", "description": "Empty name should fail"}'
```

#### Test 7.3: Non-existent Resources
```bash
# Non-existent email
curl -b cookies.txt http://localhost:8000/emails/00000000-0000-0000-0000-000000000000

# Non-existent category
curl -b cookies.txt http://localhost:8000/categories/00000000-0000-0000-0000-000000000000
```

## 🔧 **Testing Tools**

### **Option 1: cURL (Command Line)**
- Save cookies: `curl -c cookies.txt`
- Use cookies: `curl -b cookies.txt`
- POST JSON: `curl -X POST -H "Content-Type: application/json" -d '{"key":"value"}'`

### **Option 2: Postman**
1. Import endpoints from http://localhost:8000/docs
2. Set up environment variables
3. Configure authentication (cookies/headers)
4. Create test collections

### **Option 3: Browser + Developer Tools**
1. Open http://localhost:8000/docs for Swagger UI
2. Use browser developer tools to inspect requests/responses
3. Test OAuth flow directly in browser

## 📊 **Expected Results**

### **Success Criteria**
- ✅ Server starts without errors
- ✅ Health endpoints respond correctly
- ✅ OAuth flow completes successfully
- ✅ All CRUD operations work for categories
- ✅ Gmail integration processes emails
- ✅ AI classification works (if OpenAI configured)
- ✅ Background processing can be controlled
- ✅ Proper error responses for invalid requests

### **Common Issues & Solutions**
- **Database errors**: Check DATABASE_URL and permissions
- **OAuth failures**: Verify Google OAuth credentials
- **AI errors**: Check OPENAI_API_KEY or test without AI
- **Permission errors**: Ensure proper JWT tokens/cookies

## 🎯 **Testing Checklist**

- [ ] Server startup successful
- [ ] Health endpoints working
- [ ] Google OAuth flow complete
- [ ] Categories CRUD operations
- [ ] Gmail email processing
- [ ] Emails API pagination
- [ ] Background processor control
- [ ] Error handling validation
- [ ] Performance under load
- [ ] Security validation

## 📝 **Test Results Documentation**

For each test, document:
- **Test Name**: What was tested
- **Expected Result**: What should happen
- **Actual Result**: What actually happened
- **Status**: ✅ Pass / ❌ Fail
- **Notes**: Any observations or issues

---

**Ready to start testing!** Follow the phases in order and document results as you go.
