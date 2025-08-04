# Google OAuth 2.0 Setup Guide

## 🎯 **Overview**
This guide will help you set up Google OAuth 2.0 credentials to enable Gmail API access for your email processing backend.

## 📋 **Prerequisites**
- Google account
- Access to Google Cloud Console
- Backend server running on http://localhost:8000

## 🚀 **Step-by-Step Setup**

### **Step 1: Access Google Cloud Console**
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Sign in with your Google account

### **Step 2: Create or Select a Project**
1. **Option A - Create New Project:**
   - Click the project dropdown at the top
   - Click "New Project"
   - Enter project name: `Email Processing Backend`
   - Click "Create"

2. **Option B - Use Existing Project:**
   - Select an existing project from the dropdown

### **Step 3: Enable Gmail API**
1. In the Google Cloud Console, go to **APIs & Services** → **Library**
2. Search for "Gmail API"
3. Click on "Gmail API"
4. Click **"Enable"**
5. Wait for the API to be enabled (may take a few moments)

### **Step 4: Configure OAuth Consent Screen**
1. Go to **APIs & Services** → **OAuth consent screen**
2. Choose **"External"** (unless you have a Google Workspace account)
3. Click **"Create"**

4. **Fill in OAuth Consent Screen:**
   - **App name:** `Email Processing Backend`
   - **User support email:** Your email address
   - **App logo:** (Optional - skip for testing)
   - **App domain:** (Optional - skip for testing)
   - **Developer contact information:** Your email address
   - Click **"Save and Continue"**

5. **Scopes (Step 2):**
   - Click **"Add or Remove Scopes"**
   - Search and add these scopes:
     - `https://www.googleapis.com/auth/gmail.readonly`
     - `https://www.googleapis.com/auth/gmail.modify`
     - `https://www.googleapis.com/auth/userinfo.email`
     - `https://www.googleapis.com/auth/userinfo.profile`
   - Click **"Update"**
   - Click **"Save and Continue"**

6. **Test Users (Step 3):**
   - Click **"Add Users"**
   - Add your email address (the one you'll test with)
   - Click **"Save and Continue"**

7. **Summary (Step 4):**
   - Review the information
   - Click **"Back to Dashboard"**

### **Step 5: Create OAuth 2.0 Credentials**
1. Go to **APIs & Services** → **Credentials**
2. Click **"+ Create Credentials"** → **"OAuth 2.0 Client IDs"**

3. **Configure OAuth Client:**
   - **Application type:** `Web application`
   - **Name:** `Email Processing Backend Client`
   
4. **Authorized redirect URIs:**
   - Click **"Add URI"**
   - Enter: `http://localhost:8000/auth/google/callback`
   - ⚠️ **Important:** This must match exactly what's in your .env file

5. Click **"Create"**

### **Step 6: Get Your Credentials**
1. A popup will appear with your credentials:
   - **Client ID:** `123456789-abcdefghijklmnop.apps.googleusercontent.com`
   - **Client Secret:** `GOCSPX-abcdefghijklmnopqrstuvwxyz`

2. **Copy these values** - you'll need them for the .env file

3. You can also download the JSON file for backup, but we only need the ID and Secret

### **Step 7: Update Your .env File**
1. Open your `.env` file in the backend directory
2. Replace the placeholder values:

```bash
# Before (placeholders)
GOOGLE_CLIENT_ID=your_google_client_id_here
GOOGLE_CLIENT_SECRET=your_google_client_secret_here

# After (your actual values)
GOOGLE_CLIENT_ID=123456789-abcdefghijklmnop.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-abcdefghijklmnopqrstuvwxyz
```

3. Save the file

### **Step 8: Restart Your Backend Server**
1. Stop the current server (Ctrl+C in the terminal)
2. Restart it: `python main.py`
3. Verify it's running on http://localhost:8000

## 🧪 **Test the OAuth Setup**

### **Test 1: OAuth Login URL**
1. Open your browser
2. Go to: http://localhost:8000/auth/google/login
3. **Expected:** You should be redirected to Google's OAuth consent screen

### **Test 2: Complete OAuth Flow**
1. On the Google consent screen:
   - Review the permissions requested
   - Click **"Continue"** or **"Allow"**
2. **Expected:** You should be redirected back to your callback URL
3. **Expected:** You should see a success message or be redirected to the dashboard

### **Test 3: Verify Authentication**
1. After completing OAuth, test: http://localhost:8000/auth/me
2. **Expected:** You should see your user information in JSON format

## 🔧 **Troubleshooting**

### **Common Issues:**

**1. "Error 400: redirect_uri_mismatch"**
- **Cause:** The redirect URI in Google Console doesn't match your .env file
- **Fix:** Ensure both use exactly: `http://localhost:8000/auth/google/callback`

**2. "Error 403: access_denied"**
- **Cause:** Your email isn't added as a test user
- **Fix:** Add your email in OAuth consent screen → Test users

**3. "This app isn't verified"**
- **Cause:** Normal for development apps
- **Fix:** Click "Advanced" → "Go to Email Processing Backend (unsafe)"

**4. "Gmail API not enabled"**
- **Cause:** Gmail API wasn't enabled for the project
- **Fix:** Go to APIs & Services → Library → Enable Gmail API

### **Verification Checklist:**
- [ ] Project created in Google Cloud Console
- [ ] Gmail API enabled
- [ ] OAuth consent screen configured
- [ ] Test user (your email) added
- [ ] OAuth 2.0 credentials created
- [ ] Redirect URI matches: `http://localhost:8000/auth/google/callback`
- [ ] Client ID and Secret copied to .env file
- [ ] Backend server restarted
- [ ] OAuth flow tested successfully

## 🎉 **Success Indicators**
When everything is working correctly:
1. ✅ http://localhost:8000/auth/google/login redirects to Google
2. ✅ Google OAuth consent screen appears
3. ✅ After granting permissions, you're redirected back
4. ✅ http://localhost:8000/auth/me shows your user info
5. ✅ Ready to test Gmail integration!

## 📝 **Next Steps After OAuth Setup**
1. Test Categories CRUD API
2. Test Gmail email processing
3. Test AI-powered email classification
4. Test background email processing

---

**Need Help?** If you encounter issues, check the troubleshooting section or refer to the [Google OAuth 2.0 documentation](https://developers.google.com/identity/protocols/oauth2).
