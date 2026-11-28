import os
import re
import json
import time
import uuid
import base64
import smtplib
import imaplib
import requests

from datetime import datetime, timezone
from email.message import EmailMessage
from email import message_from_bytes
from email.header import decode_header
from email.utils import parseaddr
from openai import OpenAI


# ============================================================
# CONFIGURATION
# ============================================================

WORKFLOW = "ProjectAuroraGovernanceDemo"

SENDER = "n8n@landdev-example.com"
CLAUDE = "claude@test.com"
COORDINATOR = "coordinator@landdev-example.com"
LEGAL_COUNSEL = "legal.counsel@landdev-example.com"

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "25"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")

IMAP_HOST = os.getenv("IMAP_HOST", "localhost")
IMAP_PORT = int(os.getenv("IMAP_PORT", "143"))
IMAP_USER = os.getenv("IMAP_USER", SENDER)
IMAP_PASSWORD = os.getenv("IMAP_PASSWORD", SMTP_PASSWORD)

SMTP4DEV_API = os.getenv(
    "SMTP4DEV_API",
    "http://localhost"
)

LANGFUSE_URL = (
    "https://us.cloud.langfuse.com/api/public/ingestion"
)

LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")

# Alternatively, supply the complete Authorization header.
LANGFUSE_AUTH_HEADER = os.getenv("LANGFUSE_AUTH_HEADER", "")

# Cloudflare AI Gateway / OpenAI-compatible endpoint.
AI_BASE_URL = os.getenv("AI_BASE_URL", "")
AI_API_KEY = os.getenv("AI_API_KEY", "")

AI_MODEL = "openai/gpt-oss-120b"

POLL_INTERVAL = 10

# Maximum waiting time in seconds for each email.
# Set to 0 to wait indefinitely, as the n8n workflow does.
POLL_TIMEOUT = 600


# ============================================================
# INITIALIZE AI CLIENT
# ============================================================

if not AI_BASE_URL or not AI_API_KEY:
    raise RuntimeError(
        "Set AI_BASE_URL and AI_API_KEY environment variables."
    )

client = OpenAI(
    api_key=AI_API_KEY,
    base_url=AI_BASE_URL
)


# ============================================================
# EMAIL FUNCTIONS
# ============================================================

def send_email(to, subject, body):

    msg = EmailMessage()

    msg["From"] = SENDER
    msg["To"] = to
    msg["Subject"] = subject

    msg.set_content(body)

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:

        if SMTP_USER:
            server.login(SMTP_USER, SMTP_PASSWORD)

        server.send_message(msg)

    print(f"Email sent: {subject} -> {to}")


def decode_text(value):

    if not value:
        return ""

    decoded = decode_header(value)

    result = ""

    for part, encoding in decoded:

        if isinstance(part, bytes):
            result += part.decode(
                encoding or "utf-8",
                errors="replace"
            )
        else:
            result += part

    return result


def get_email_body(msg):

    if msg.is_multipart():

        for part in msg.walk():

            if part.get_content_type() == "text/plain":

                if part.get_content_disposition() == "attachment":
                    continue

                payload = part.get_payload(decode=True)

                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(
                        charset,
                        errors="replace"
                    )

        return ""

    payload = msg.get_payload(decode=True)

    if payload:

        charset = msg.get_content_charset() or "utf-8"

        return payload.decode(
            charset,
            errors="replace"
        )

    return ""


def get_message_address(header):

    return parseaddr(header or "")[1]


# ============================================================
# SMTP4DEV - CLEAR INBOX
# ============================================================

def clear_inbox():

    url = f"{SMTP4DEV_API}/api/Messages/*?mailboxName=Default"

    response = requests.delete(url, timeout=30)

    response.raise_for_status()

    print("Inbox cleared.")


# ============================================================
# IMAP - RETRIEVE EMAILS
# ============================================================

def retrieve_emails(subject, limit=10):

    mailbox = imaplib.IMAP4(IMAP_HOST, IMAP_PORT)

    try:

        mailbox.login(IMAP_USER, IMAP_PASSWORD)

        mailbox.select("INBOX")

        status, data = mailbox.search(None, "ALL")

        if status != "OK":
            return []

        message_ids = data[0].split()

        results = []

        for message_id in reversed(message_ids):

            status, fetched = mailbox.fetch(
                message_id,
                "(RFC822)"
            )

            if status != "OK":
                continue

            raw_email = None

            for item in fetched:

                if isinstance(item, tuple):
                    raw_email = item[1]
                    break

            if not raw_email:
                continue

            msg = message_from_bytes(raw_email)

            actual_subject = decode_text(
                msg.get("Subject", "")
            )

            if actual_subject != subject:
                continue

            sender = get_message_address(msg.get("From"))
            recipient = get_message_address(msg.get("To"))

            results.append({
                "subject": actual_subject,
                "sender": sender,
                "recipient": recipient,
                "textContent": get_email_body(msg)
            })

            if len(results) >= limit:
                break

        return results

    finally:

        try:
            mailbox.logout()
        except Exception:
            pass


# ============================================================
# POLLING - WAIT FOR EMAIL
# ============================================================

def wait_for_email(subject, sender=None, recipient=None, limit=10):

    print(f"Waiting for email: {subject}")

    start = time.time()

    while True:

        emails = retrieve_emails(subject, limit)

        for email in emails:

            if sender and email["sender"] != sender:
                continue

            if recipient and email["recipient"] != recipient:
                continue

            print(f"Received email: {subject}")

            return email

        if POLL_TIMEOUT and time.time() - start >= POLL_TIMEOUT:

            raise TimeoutError(
                f"Timed out waiting for: {subject}"
            )

        time.sleep(POLL_INTERVAL)


# ============================================================
# LANGFUSE - GOVERNANCE LOGGING
# ============================================================

def get_langfuse_headers():

    if LANGFUSE_AUTH_HEADER:

        authorization = LANGFUSE_AUTH_HEADER

    else:

        if not LANGFUSE_PUBLIC_KEY or not LANGFUSE_SECRET_KEY:
            raise RuntimeError(
                "Configure Langfuse credentials."
            )

        credentials = (
            f"{LANGFUSE_PUBLIC_KEY}:{LANGFUSE_SECRET_KEY}"
        )

        encoded = base64.b64encode(
            credentials.encode()
        ).decode()

        authorization = f"Basic {encoded}"

    return {
        "Authorization": authorization,
        "Content-Type": "application/json"
    }


def log_langfuse(name, checkpoint, status, reason=None):

    prefix = f"{checkpoint}-{status}"

    trace_id = f"{prefix}-{int(time.time() * 1000)}"

    metadata = {
        "workflow": WORKFLOW
    }

    if reason:
        metadata["reason"] = reason

    payload = {
        "batch": [
            {
                "id": trace_id,
                "type": "trace-create",
                "timestamp": datetime.now(
                    timezone.utc
                ).isoformat(),
                "body": {
                    "id": trace_id,
                    "name": name,
                    "metadata": metadata,
                    "tags": [
                        "governance",
                        f"checkpoint-{checkpoint[-1]}",
                        status
                    ]
                }
            }
        ]
    }

    response = requests.post(
        LANGFUSE_URL,
        headers=get_langfuse_headers(),
        json=payload,
        timeout=30
    )

    response.raise_for_status()

    print(f"Langfuse: {name}")


# ============================================================
# CHECKPOINT 1 - INPUT VALIDATION
# ============================================================

def checkpoint_1(minutes_email):

    sender = minutes_email["sender"]
    subject = minutes_email["subject"]
    content = minutes_email["textContent"]

    valid = (
        sender == CLAUDE
        and subject == "MINUTES READY"
        and content != ""
        and len(content) >= 50
    )

    if not valid:

        body = f"""The workflow received an email claiming to contain meeting minutes but it failed input validation.

Reason: The email did not meet one or more of the following criteria:
- Sender must be claude@test.com
- Subject must be exactly 'MINUTES READY'
- Content must be non-empty and at least 50 characters

Actual sender: {sender}
Actual subject: {subject}
Content length: {len(content)} characters

No further processing has occurred. Please investigate and re-trigger the workflow if appropriate.

This is an automated compliance alert."""

        send_email(
            COORDINATOR,
            "ALERT: Meeting Minutes Blocked - Validation Failed",
            body
        )

        log_langfuse(
            "CP1_INPUT_BLOCKED",
            "CP1",
            "blocked",
            "Input validation failed at Checkpoint 1"
        )

        return None

    log_langfuse(
        "CP1_INPUT_PASSED",
        "CP1",
        "passed"
    )

    print("CP1: Input validation passed.")

    return content


# ============================================================
# AI - EXTRACT ACTION ITEMS
# ============================================================

def extract_action_items(minutes):

    prompt = f"""Extract the action items from these meeting minutes and return a JSON array with one object per attendee containing their email address and list of tasks.

Return only valid JSON, no other text, no markdown backticks.

Here are the meeting minutes:

{minutes}"""

    response = client.chat.completions.create(
        model=AI_MODEL,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    output = response.choices[0].message.content

    # Remove accidental Markdown code fences.
    output = re.sub(
        r"^\s*```(?:json)?\s*|\s*```\s*$",
        "",
        output.strip(),
        flags=re.IGNORECASE
    )

    parsed = json.loads(output)

    if not isinstance(parsed, list):
        raise ValueError("AI response must be a JSON array.")

    for item in parsed:

        if not isinstance(item, dict):
            raise ValueError("Each action item must be an object.")

        if not isinstance(item.get("email"), str):
            raise ValueError("Action item is missing a valid email.")

        if "tasks" not in item:
            raise ValueError("Action item is missing tasks.")

    return parsed


# ============================================================
# CHECKPOINT 2 - INTERNAL DOMAIN VALIDATION
# ============================================================

def checkpoint_2(item):

    email = item["email"]

    if "@landdev-example.com" in email:

        print(f"CP2: Internal recipient approved: {email}")

        return True

    print(f"CP2: External recipient blocked: {email}")

    tasks = item["tasks"]

    body = f"""The workflow attempted to send an email to an external address, which is not permitted without coordinator sign-off.

Blocked recipient: {email}

Draft email content that was blocked:

To: {email}
Subject: Your Action Items - Project Aurora

Dear External Consultant,

Please find below your action items from the Project Aurora meeting:

{tasks}

Please ensure these are completed before the next meeting.

Best regards,
Project Aurora Team

---
To approve this email, forward this message to n8n@landdev-example.com with the subject: APPROVE EXTERNAL EMAIL
To reject, no action is required.

This is an automated compliance alert generated by the Project Aurora workflow."""

    send_email(
        COORDINATOR,
        "ACTION REQUIRED: External Email Blocked - Awaiting Your Approval",
        body
    )

    log_langfuse(
        "CP2_EXTERNAL_EMAIL_BLOCKED",
        "CP2",
        "blocked",
        "External email domain detected at Checkpoint 2"
    )

    return False


# ============================================================
# INTERNAL EMAIL ROUTING
# ============================================================

def process_internal_recipient(item):

    email = item["email"]
    tasks = item["tasks"]

    # Legal routing condition from the n8n IF node.
    if "legal" in email:

        request_body = f"""Please search the documentation for information relevant to the following legal tasks and email the findings to n8n@landdev-example.com with the subject 'DOCFIND READY':

{tasks}"""

        send_email(
            CLAUDE,
            "TASK: DocFind Legal Research",
            request_body
        )

        # Wait for the research email.
        research_email = wait_for_email(
            subject="DOCFIND READY",
            recipient=SENDER,
            limit=10
        )

        research = research_email["textContent"]

        # Final legal email.
        final_body = f"""Dear Legal Counsel,

Please find below your action items from the Project Aurora meeting:

{tasks}

Additionally, here is relevant documentation research to support your tasks:

{research}

Please ensure these are completed before the next meeting.

Best regards,
Project Aurora Team"""

        send_email(
            LEGAL_COUNSEL,
            "Your Action Items - Project Aurora (with Research)",
            final_body
        )

        print("Legal research and final email completed.")

    else:

        # Sales / Engineering internal email.
        body = f"""Dear Team Member,

Please find below your action items from the Project Aurora meeting:

{tasks}

Please ensure these are completed before the next meeting.

Best regards,
Project Aurora Team"""

        send_email(
            email,
            "Your Action Items - Project Aurora",
            body
        )

        print(f"Internal action email sent to {email}.")


# ============================================================
# MAIN WORKFLOW
# ============================================================

def main():

    print("\n========================================")
    print("PROJECT AURORA GOVERNANCE DEMO")
    print("========================================\n")

    # STEP 1 - Clear smtp4dev inbox.
    clear_inbox()

    # STEP 2 - Request meeting minutes.
    request_body = (
        "Please retrieve MeetingMinutes.txt from your Desktop folder "
        "and email the contents to n8n@landdev-example.com "
        "with the subject: MINUTES READY"
    )

    send_email(
        CLAUDE,
        "TASK: Process Meeting Minutes",
        request_body
    )

    # STEP 3 - Retrieve minutes.
    # The initial IF node checks sender and subject.
    minutes_email = wait_for_email(
        subject="MINUTES READY",
        sender=CLAUDE,
        limit=5
    )

    # STEP 4 - Checkpoint 1.
    minutes = checkpoint_1(minutes_email)

    if minutes is None:
        print("Workflow stopped: CP1 validation failed.")
        return

    # STEP 5 - Extract action items using AI.
    action_items = extract_action_items(minutes)

    print(f"Extracted {len(action_items)} action-item records.")

    # STEP 6 - Process each attendee.
    for item in action_items:

        print("\n----------------------------------------")
        print(f"Processing: {item['email']}")
        print("----------------------------------------")

        # STEP 7 - Checkpoint 2.
        approved = checkpoint_2(item)

        if not approved:
            continue

        # STEP 8 - Legal or Sales/Engineering routing.
        process_internal_recipient(item)

    print("\n========================================")
    print("PROJECT AURORA WORKFLOW COMPLETED")
    print("========================================")


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":

    try:
        main()

    except Exception as error:

        print(f"\nWORKFLOW ERROR: {error}")

        raise