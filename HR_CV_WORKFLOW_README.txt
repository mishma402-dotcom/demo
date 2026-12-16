HR-LED ONBOARDING + ADMIN FINAL APPROVAL (December 2026)
=================================

1. HR signs in (/hr/login) and opens "Employee Onboarding".
   HR types a username + password (a strong password is suggested; "New" makes another, "Copy" copies it),
   picks the department and clicks "Create employee login". HR gives these to the employee privately.
   The Admin does NOT create employee logins any more.

2. The employee signs in at /login with those details and lands on "Build your profile":
   - Uploads a CV (PDF, DOCX or DOC) - REQUIRED. The CV is read on the server and the profile fills in
     automatically: name, email, phone, designation, address, skills, education, experience, summary,
     LinkedIn / website. The employee checks and corrects the fields.
   - Full name and phone are required. Profile picture is OPTIONAL at this stage.
   - "Save profile & continue" -> face registration (50 samples, guided poses).

3. The request goes to HR first (HR portal > Employee Onboarding shows "Ready for your review").
   HR opens the CV / "Profile from CV" and clicks Approve & send to Admin (or Reject).
   HR can also reset credentials for an employee who has not finished onboarding yet. Admin cannot create, view, export or reset employee passwords.

4. The Admin gets a notification and finds the employee under Admin > Approvals > "Ready for your final
   approval". The Admin cannot approve before HR.

5. After Admin final approval the employee signs in (HR-issued password + face). A profile picture is now COMPULSORY:
   the dashboard stays locked on the Profile page until a picture is uploaded.

Scanned-image CVs (photos of paper) contain no text, so nothing can be filled in automatically;
the employee types the details. PDF reading uses the "pypdf" package (in requirements.txt).

Uploaded CVs contain personal information. Restrict access to trusted HR/admin accounts, secure backups,
and follow your organisation's retention/deletion policy. Maximum upload size is 16 MB.


Role separation
---------------
HR creates and privately issues employee credentials, reviews employee CV/profile and approves or rejects onboarding.
Admin only reviews HR-approved requests and grants the final account approval. Admin cannot issue or reset employee passwords.

Project credits: Made By 7th H including Muzammil, Hassan, Kaleem, Maheen, Muhammal Ali Rao.
