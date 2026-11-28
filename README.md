# n8n Multi-Agent Governance Demo

An n8n workflow that processes meeting minutes using AI agents, extracts action items, and applies governance checkpoints before distributing the results.

The demo illustrates how an organization can combine multiple AI agents with workflow automation, input validation, domain-based controls, escalation, and governance logging.

## Workflow Overview

![Project Aurora Governance Demo workflow](ProjectAuroraGovernanceDemo-WORKFLOW.png)

## How It Works

The workflow uses email to communicate with external AI agents and services.

1. **Request meeting minutes:** n8n emails an AI agent and asks it to retrieve `MeetingMinutes.txt` and return its contents.
2. **Checkpoint 1 – Input validation:** The workflow checks the sender, email subject, and message content. Invalid input is blocked and reported to the coordinator.
3. **Action-item extraction:** An LLM analyzes the minutes and returns action items organized by attendee and email address.
4. **Checkpoint 2 – Recipient validation:** The workflow checks whether each recipient belongs to the organization's internal email domain. External recipients are blocked and escalated to the coordinator.
5. **Specialized processing:** Internal sales and engineering action items are emailed to their owners. Legal action items are sent to a document-research agent, which returns its findings for inclusion in the email to legal counsel.
6. **Governance logging:** Checkpoint results are sent to Langfuse for monitoring.

## Repository Contents

| File | Description |
|---|---|
| `ProjectAuroraGovernanceDemo.json` | n8n workflow export. This is the primary file for running the demo. |
| `ProjectAuroraGovernanceDemo-WORKFLOW.png` | Workflow layout image. |
| `MeetingMinutes.txt` | Sample meeting minutes used as input. |
| `ProjectAuroraGovernanceDemo.py` | Standalone Python implementation of the workflow. |
| `Dependencies.py` | Python dependency installation command for the standalone implementation. |
| `LinuxVariables.py` | Example environment variables for the Python implementation. |
| `LICENSE` | Repository license. |

## Prerequisites

To run the n8n workflow, you will need:

- An n8n installation.
- The **IMAP Enhanced** community node for retrieving email.
- An SMTP and IMAP email service accessible to n8n. smtp4dev can be used for local testing.
- An AI model provider compatible with the n8n OpenAI Chat Model node.
- A Langfuse account for governance event logging.
- An AI email agent capable of retrieving the meeting-minutes file and returning its contents by email.
- A document-research agent, or an agent with equivalent capabilities, for the legal research branch.

Claude is used as the example email agent, but another agent can be substituted. It must be able to receive email instructions, access the required files or documentation, and return its results using the expected email subjects and recipient addresses.

## Installation and Configuration

### 1. Import the workflow

1. Download `ProjectAuroraGovernanceDemo.json`.
2. Open your n8n instance.
3. Import the workflow from the downloaded JSON file.
4. Review the imported nodes and reconnect the credentials described below.

Credential references in an exported workflow are specific to the original n8n instance. You must create and select your own credentials.

### 2. Configure email

Create SMTP and IMAP credentials in n8n.

The workflow uses email for communication between n8n and the AI agents, as well as for distributing action items and escalation messages.

The example configuration uses:

- n8n sender: `n8n@landdev-example.com`
- AI agent: `claude@test.com`
- Coordinator: `coordinator@landdev-example.com`
- Legal counsel: `legal.counsel@landdev-example.com`

Replace these example addresses with addresses available in your environment.

Also update the corresponding sender checks, recipient addresses, and internal email domain in the workflow.

**Important:** The workflow includes a `Clear Inbox` node that deletes messages from the smtp4dev Default mailbox using its API. If you use another email service, replace or adapt this node. Use a dedicated test mailbox, not a mailbox containing important messages.

### 3. Configure the AI model

The workflow uses an OpenAI-compatible Chat Model node, configured in the supplied export for:

`openai/gpt-oss-120b`

The example uses Groq through Cloudflare AI Gateway. You can use another compatible provider and model, provided it supports the n8n OpenAI Chat Model node.

Create the appropriate API credential in n8n and select it in the model node. NOTE: The Groq platform replaces the models it hosts from time to time. So you should check that the above model has not been deprecated.

### 4. Configure Langfuse

Create a Langfuse account and obtain your public and secret API keys.

In n8n, create an HTTP Header Auth credential:

- Name: `Authorization`
- Value: `Basic ` followed by the Base64 encoding of `public_key:secret_key`

Select this credential in the Langfuse HTTP Request nodes.

The supplied workflow uses the Langfuse US Cloud ingestion endpoint. Change the endpoint if your Langfuse deployment uses another region or a self-hosted instance.

### 5. Configure the AI email agents

The example workflow sends two types of requests:

**Meeting-minutes retrieval**

The agent receives a request to retrieve `MeetingMinutes.txt` from its accessible Desktop folder and email the contents to the n8n mailbox with the subject:

`MINUTES READY`

The workflow checks the sender and subject before processing the returned content.

**Legal document research**

When legal action items are identified, the workflow asks the research agent to find relevant documentation and return its findings to the n8n mailbox with the subject:

`DOCFIND READY`

You can use Claude or another agent capable of performing these tasks. Update the agent's email address and the corresponding workflow checks if you use a different service.

### 6. Test the workflow

1. Make sure the email services, AI agents, model provider, and Langfuse credentials are configured.
2. Ensure the meeting-minutes file is accessible to the minutes-retrieval agent.
3. Open the workflow in n8n.
4. Execute the workflow manually.
5. Review the email exchanges, workflow execution, and Langfuse events.

The workflow polls for agent responses at 10-second intervals. It will continue waiting until the expected response is received.

## Governance Checkpoints

**Checkpoint 1 – Input validation**

Checks that the returned meeting minutes:
- Come from the expected agent email address.
- Have the exact subject `MINUTES READY`.
- Contain non-empty content of at least 50 characters.

Failed validation generates an alert to the coordinator and a corresponding Langfuse event.

**Checkpoint 2 – Recipient validation**

Checks whether action-item recipients belong to the configured internal email domain.

External recipients are blocked and reported to the coordinator. The workflow logs the event in Langfuse.

The notification email describes an approval process, but approval handling is not implemented in this workflow. External emails remain blocked.

## Standalone Python Implementation

The repository also includes a Python implementation:

- `ProjectAuroraGovernanceDemo.py` contains the standalone implementation.
- `Dependencies.py` lists its Python dependencies.
- `LinuxVariables.py` provides example Linux environment variables.

The Python implementation is an alternative to the n8n workflow and requires its own configuration. The instructions above focus on the n8n version.

## Notes

This is a demonstration workflow, not a production-ready deployment. Before adapting it for organizational use, review the email security, access controls, data handling, approval procedures, and governance requirements.

The sample organization, email addresses, and meeting minutes are illustrative. Replace them with appropriate test data when adapting the workflow.
