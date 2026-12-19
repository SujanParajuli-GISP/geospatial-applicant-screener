"""Plain-language privacy notice, terms and applicant notice shown in the app.

These are TEMPLATES written to match what the software actually does. Have a lawyer review and complete them
(operator name, contact address, jurisdiction, retention) before you offer the service to the public.
"""
from __future__ import annotations

OPERATOR = "the operator of this service"          # replace with your company name in your deployment
CONTACT = "the contact address shown by the operator"

PRIVACY_NOTICE = f"""
### Privacy Notice (template - version 2026-12)

**Who we are.** This service is run by {OPERATOR}. Questions or requests: {CONTACT}.

**What we collect**
- **Account data:** your name, e-mail address, role (hiring or job seeker), organization (employers), a salted password hash,
  a hashed recovery code, and the date you accepted this notice.
- **Job seekers, only if you choose to save:** the *scores* of a resume check (overall and per skill area, the target role, the date),
  the names of rubric skills you have not yet shown, and which learning items you ticked as done.
- **Security log:** time and type of sign-in events (for example "sign-in failed"), linked to an internal account number.

**What we do NOT store**
- **Resume, cover-letter and other applicant files and their text.** They are read in memory to compute a score and are discarded when
  you close the tab, sign out or the session times out. Employers' applicant lists also live only in the browser session.
- Passwords in readable form, or any payment data.

**Why we use it.** To run your account, to score documents against a job's requirements, and to keep the service secure.
We do not sell personal data, and we do not use resumes to train models.

**Optional AI review.** If the operator has enabled it and you tick the box, extracted text may be sent to an AI provider (Anthropic) to
write an explanation. Names and contact details are removed first and suspected instruction-injection text is flagged.
It is off by default.

**Your rights.** You can view and download your data, correct your profile, and delete your account at any time from *Account → Privacy & data*.
Deletion removes your account, saved scores and progress immediately. Depending on where you live you may also have the right to object
or to complain to a data-protection authority.

**Retention.** Account data is kept until you delete the account. Security-log entries keep no name or e-mail and are cleared of the account link on deletion.

**Security.** Passwords are hashed with scrypt; sign-in is rate-limited; sessions expire after inactivity; traffic is encrypted when the app is
served over HTTPS. No system is perfectly secure; report a vulnerability to the contact above.
"""

TERMS = """
### Terms of Use (template)

1. **Screening aid only.** Scores and recommendations are produced by a rules-based tool from the documents you provide. They are advice, not
   a decision. Employers remain responsible for every hiring decision and must apply their own legal obligations (equal opportunity,
   data protection, accessibility, and any rules on automated decision-making).
2. **Your content.** Upload only documents you have the right to use. Employers must have a lawful basis to process the applicants' data and must
   tell applicants that a screening tool is used (a notice you can copy is in *Account → Privacy & data*).
3. **Acceptable use.** No attempts to break, probe or overload the service; no uploading malware; no use to discriminate on protected characteristics.
4. **No guarantee.** Job-seeker feedback shows how your documents match a role profile. It does not predict any employer's decision or guarantee a job.
   Learning links point to third-party sites that we do not control.
5. **Accounts.** Keep your password and recovery code private. We may suspend accounts that break these terms.
"""

APPLICANT_NOTICE = """
Notice to applicants (copy, adapt and send with your job posting)

We use a software screening aid to help our recruiters read applications consistently. It compares the text of your resume and any other
documents you submit with the requirements published in the job description and produces a score with the evidence behind it.

- A person reviews the results and makes every hiring decision; no application is rejected by the software alone.
- The tool does not use your name, photo, age, gender, nationality or other protected characteristics when scoring, and our reviewers can hide names
  while they screen ("blind mode").
- Your documents are processed in memory and are not stored by the tool. We keep your application only as long as our own recruitment policy says.
- You may ask us for a human re-review, for access to your data, or for deletion, by writing to [your contact address].
"""

SECURITY_TIPS = [
    "Use a long passphrase (several unrelated words) that you do not use anywhere else.",
    "Store the recovery code in a password manager. It is the only way to reset your password, and it is shown only once.",
    "Sign out on shared computers. Sessions also end automatically after 30 minutes of inactivity.",
    "Employers: upload applicants' files only to your own deployment, with HTTPS, and delete the list (Export → Clear) when screening ends.",
    "Never e-mail resumes or exports to personal accounts; exports contain names and scores.",
]
