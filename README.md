
# n8n Multi-Agent Governance Demo

An n8n workflow that processes meeting minutes using AI agents, extracts action items, and applies governance checkpoints before distributing the results.

The demo illustrates how organizations can combine AI agents, workflow automation, input validation, recipient controls, escalation procedures, and governance logging.

## Workflow Overview

![Project Aurora Governance Demo workflow](ProjectAuroraGovernanceDemo-WORKFLOW.png)

## How It Works

The workflow uses email to communicate with AI agents and other services.

1. **Request meeting minutes:** n8n emails an AI agent and asks it to retrieve `MeetingMinutes.txt` and return its contents.
2. **Checkpoint 1 – Input validation:** The workflow checks the sender, subject, and content of the returned email.
3. **Action-item extraction:** An LLM analyzes the minutes and extracts action items, organizing them by attendee and email address.
4. **Checkpoint 2 – Recipient validation:** The workflow checks whether each action-item recipient belongs to the organization's internal email domain. External recipients are blocked and escalated to the coordinator.
5. **Specialized processing:** Internal action items are emailed to their owners. Action items assigned to legal recipients are sent to a document-research agent, and its findings are included in an email to legal counsel.
6. **Governance logging:** Checkpoint pass and block events are sent to Langfuse.

## Repository Contents

| File | Description |
|---|---|
| `ProjectAuroraGovernanceDemo.json` | n8n workflow export. This is the primary file for running the demo. |
| `ProjectAuroraGovernanceDemo-WORKFLOW.png` | Workflow layout image. |
| `MeetingMinutes.txt` | Sample meeting minutes used as input. |
| `ProjectAuroraGovernanceDemo.py` | Standalone Python implementation of the workflow. |
| `Dependencies.py` | Python dependency installation instructions for the standalone implementation. |
| `LinuxVariables.py` | Example Linux environment variables for the Python implementation. |
| `LICENSE` | Repository license. |

## Prerequisites

To run the n8n workflow, you will need:

- **n8n:** Version 2.3.5 was used to develop and test this workflow. Compatibility with other versions has not been verified.
- **IMAP Enhanced:** The n8n community node used to retrieve emails.
- **Email service:** SMTP and IMAP access available to n8n. smtp4dev is used in the example for local testing.
- **AI model provider:** A provider compatible with the n8n OpenAI Chat Model node.
- **Langfuse:** An account for governance event logging.
- **Meeting-minutes agent:** An AI agent capable of retrieving the supplied meeting-minutes file and returning its contents by email.
- **Document-research agent:** An AI agent capable of researching relevant documentation and returning its findings by email.

Claude is used as the example email agent, but it is not a requirement. Another AI agent or service can be substituted if it supports equivalent capabilities.

The agents must be able to:

- Receive and interpret email instructions.
- Access the files or documentation required for their tasks.
- Send email responses to the designated n8n mailbox.
- Use the exact response subjects and recipient addresses expected by the workflow.

The same agent can perform both meeting-minutes retrieval and legal research, provided it has the necessary access and capabilities.

## Installation and Configuration

### 1. Import the workflow

1. Download `ProjectAuroraGovernanceDemo.json` from this repository.
2. Open your n8n instance.
3. Import the workflow from the downloaded JSON file.
4. Review the imported nodes and reconnect the credentials described below.

Credential references in an exported workflow belong to the original n8n instance. You must create your own credentials and select them in the relevant nodes.

Install the **IMAP Enhanced** community node if it is not already available in your n8n instance.

### 2. Configure email

Create SMTP and IMAP credentials in n8n.

The workflow uses email for communication between n8n and the AI agents, as well as for distributing action items and escalation messages.

The example configuration uses:

| Purpose | Example address |
|---|---|
| n8n mailbox | `n8n@landdev-example.com` |
| AI agent | `claude@test.com` |
| Coordinator | `coordinator@landdev-example.com` |
| Legal counsel | `legal.counsel@landdev-example.com` |

Replace these example addresses with addresses available in your environment.

Update the corresponding sender checks, recipient addresses, and internal email domain in the workflow. Make sure the AI agents are configured to send their responses to the correct n8n mailbox.

**Important – Clear Inbox node:**

The workflow includes a `Clear Inbox` node that deletes messages from the smtp4dev Default mailbox through its API:

`http://smtp4dev/api/Messages/*?mailboxName=Default`

This assumes that n8n can reach smtp4dev using the hostname `smtp4dev`.

If you use another email service, replace or adapt this node. Do not connect the deletion operation to a mailbox containing important messages. Use a dedicated test mailbox.

### 3. Configure the AI model

The workflow uses an OpenAI-compatible Chat Model node, configured in the supplied export for:

`openai/gpt-oss-120b`

The example uses Groq through Cloudflare AI Gateway. You can use another compatible provider and model, provided it supports the n8n OpenAI Chat Model node.

Create the appropriate API credential in n8n and select it in the model node.

**Note:** Model availability can change. Check that the selected model is still supported by your provider before running the workflow.

### 4. Configure Langfuse

Create a Langfuse account and obtain your public and secret API keys.

In n8n, create an HTTP Header Auth credential:

- **Name:** `Authorization`
- **Value:** `Basic ` followed by the Base64 encoding of `public_key:secret_key`

For example, the value should have this structure:

`Basic BASE64_ENCODED_PUBLIC_KEY_AND_SECRET_KEY`

Select this credential in the Langfuse HTTP Request nodes.

The supplied workflow uses the Langfuse US Cloud ingestion endpoint. Change the endpoint if your Langfuse deployment uses another region or a self-hosted instance.

### 5. Configure the AI email agents

The workflow sends two types of requests.

**Meeting-minutes retrieval**

The agent receives a request to retrieve `MeetingMinutes.txt` from its accessible Desktop folder and email the contents to the n8n mailbox with the exact subject:

`MINUTES READY`

The workflow expects the response from the configured agent email address and checks the subject before processing the content.

Make sure the file is accessible to the agent. If you use another agent, adapt the instructions to the way that agent accesses files.

**Legal document research**

When an action item is assigned to an address containing `legal`, the workflow sends a research request to the AI agent.

The agent is asked to research relevant documentation and email its findings to the n8n mailbox with the exact subject:

`DOCFIND READY`

The workflow checks the response subject and verifies that it was addressed to the expected n8n mailbox before sending the research findings to legal counsel.

You can use Claude or another agent capable of performing these tasks. Update the agent's email address and corresponding workflow settings if you use a different service.

### 6. Test the workflow

1. Make sure the email services, AI agents, model provider, and Langfuse credentials are configured.
2. Ensure `MeetingMinutes.txt` is accessible to the meeting-minutes agent.
3. Open the workflow in n8n.
4. Execute the workflow manually.
5. Review the email exchanges, workflow execution, and Langfuse events.

The workflow polls for agent responses at 10-second intervals. The supplied workflow does not implement a maximum waiting time, so it can continue polling indefinitely if an expected response is not received.

## Governance Checkpoints

### Checkpoint 1 – Input Validation

The checkpoint is intended to verify that the returned meeting minutes:

- Come from the expected agent email address.
- Have the exact subject `MINUTES READY`.
- Contain non-empty content of at least 50 characters.

**Current implementation:**

The workflow first checks the sender and subject in a separate IF node. If either is incorrect, it does not proceed to the validation checkpoint; instead, it continues polling for another email.

If the sender and subject match, Checkpoint 1 checks the content. Empty content or content shorter than 50 characters triggers an alert to the coordinator and a corresponding Langfuse event.

Valid content is passed to the LLM for action-item extraction, and a pass event is logged.

**Potential enhancement:**

A more comprehensive implementation would immediately alert the coordinator when the sender or subject is incorrect, rather than continuing to poll. It could also introduce a configurable timeout and more detailed validation of the returned content.

### Checkpoint 2 – Recipient Validation

The checkpoint checks whether each action-item recipient belongs to the configured internal email domain.

**Current implementation:**

- Internal recipients are allowed to proceed.
- External recipients are blocked and reported to the coordinator.
- A corresponding block event is logged in Langfuse.
- Internal recipients whose email addresses contain `legal` are routed to the legal research process.
- Other internal recipients receive their action items directly.

The internal-domain check currently uses a substring match. This is sufficient to demonstrate the concept, but it is not strict email-domain validation.

The coordinator notification describes how to approve an external email by forwarding the message with the subject `APPROVE EXTERNAL EMAIL`.

However, **approval handling is not implemented**. The workflow does not receive, validate, or process an approval. External emails remain blocked.

**Potential enhancements:**

A more robust implementation could:

- Replace the substring match with strict email-domain validation, ensuring that addresses such as `person@landdev-example.com.attacker.com` are not treated as internal.
- Introduce a formal approval process that accepts approval or rejection from an authorized coordinator.
- Verify the coordinator's identity and authorization.
- Associate the decision with the original blocked message.
- Release the email only after valid approval.
- Record the decision and subsequent action in the governance log.

## Standalone Python Implementation

The repository also includes a Python implementation:

- `ProjectAuroraGovernanceDemo.py` contains the standalone implementation.
- `Dependencies.py` lists its Python dependencies.
- `LinuxVariables.py` provides example Linux environment variables.

The Python implementation is an alternative to the n8n workflow and requires its own configuration. The instructions in this README focus on the n8n version.

## Notes

This is a demonstration workflow, not a production-ready deployment.

Before adapting it for organizational use, review:

- Email security and authentication.
- Access controls and agent permissions.
- Handling of confidential or sensitive information.
- Input validation and error handling.
- Approval procedures and escalation paths.
- Governance logging, monitoring, and audit requirements.

The sample organization, email addresses, and meeting minutes are illustrative. Replace them with appropriate test data when adapting the workflow.
