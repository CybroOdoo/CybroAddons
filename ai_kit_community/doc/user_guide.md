# AI Assistant for Odoo 20 Community: user guide

AI Assistant for Odoo 20 Community (module `ai_kit_community`, version 20.0.1.0.0) adds an AI assistant to Odoo 20 Community. It works with your own provider keys or with models you run yourself. Inside Odoo its menu is named **AI Kit**. This guide follows the order in which you set things up.

## 1. First setup (administrator)

1. **Give access.** In Settings > Users, set the *AI Kit* access of each user to User, Manager or Administrator.
2. **Connect a provider.** AI Kit > Configuration > Providers lists ten ready-made providers: OpenAI, Anthropic, Google Gemini, Mistral, Groq, xAI, DeepSeek, OpenRouter, Ollama (local) and LM Studio (local). Open the one you use, paste the API key, then press *Fetch Models* and *Test Connection*. A local server needs no key. For any other service press *New*.
3. **Review the models.** When a provider offers more than ten models, only its five newest chat models start active, so the model picker stays short. Activate any others under AI Kit > Configuration > Models.
4. **Choose the default models.** AI Kit > Configuration > Settings: the assistant model, and optionally models for writing, document reading, knowledge search (embeddings), speech and images.
5. **Check where data goes.** AI Kit > Reporting > Data Flow lists, per feature, which provider receives data.

![The ready-made providers](../static/description/assets/screenshots/1.png)

![Fetch Models and Test Connection on a provider](../static/description/assets/screenshots/2.png)

Useful settings on the same page:

| Setting | What it does |
|---|---|
| Turn Off AI Kit | Stops every AI request for everyone at once. |
| Mask Personal Data | Replaces e-mail addresses, phone numbers, bank and card numbers before a request leaves, and restores them in the answer. |
| Data Rules | Models or fields that are never sent to AI, or only to local models. |
| Assistant Tools | Lets the assistant look up and change data with the user's own access rights. |
| Retention | How long conversations, usage rows, traces, document readings and public chats are kept. |

## 2. The dashboard

AI Kit opens on the dashboard. The bar at the top starts a conversation, reads a document or opens Knowledge, and switches the period (7, 30 or 90 days).

- **Your figures:** your conversations, requests and tokens, your recent conversations and your budget.
- **For managers and administrators:** requests, cost, failed requests and active users, a chart of requests over time, the most used features, models and users, changes made by AI, answer quality and public chats.

Every figure follows the access rights of the person looking at it.

![The dashboard](../static/description/assets/screenshots/25.png)

## 3. The assistant panel (every user)

Open it with the **Ai** icon in the top bar, with Alt+Shift+A, or from the command palette (Ctrl+K): type a question and choose *Ask AI Kit*.

- **Ask about the open record.** The record on screen is offered as context; untick it to ask a general question.
- **Let it act.** When the assistant wants to change something it shows a card with the change. Nothing is saved until you press *Approve*. You can adjust values on the card, reject it, or undo it afterwards. Deleting data and sending messages always ask.
- **Ground the answer.** Pick a knowledge collection to get an answer with numbered sources you can open.
- **Ask about a file.** In the attachment viewer, press *Ask AI*.
- **Dictate and listen.** The microphone button writes down what you say; the speaker button on an answer reads it aloud.
- **Create an image.** Switch the composer to image mode, or use the editor command *AI image*.
- **Choose an assistant.** When custom assistants are published, pick one before your first message.

Your own preferences (answer length, language, personal instructions) are under AI Kit > My Settings > Preferences.

![The assistant panel with an approval card](../static/description/assets/screenshots/5.png)

## 4. AI inside records

- **Writing tools.** In any rich-text field, type `/` and choose *Write with AI*: write from a request, or rewrite, shorten, expand, fix grammar, change tone or translate the selected text.
- **Discussion.** The **Ai** button in a record's chatter opens the assistant with the record and its latest messages as context. Suggested prompts summarise the thread or draft a reply, and an answer can be logged as a note or sent as a message.
- **AI search.** In the action menu of a list or kanban view, *Search with AI* turns a sentence into filters you can edit.
- **Quick actions.** The action menu of a form lists ready-made requests for that kind of record. Administrators manage them under Configuration > Quick Actions.
- **Smart fields.** Configuration > Smart Fields fills a field of a model from each record, in the background, and refreshes it when the record changes.
- **Server actions.** A server action of type *AI Kit* can fill fields, write a note, or hand the record to an assistant. Use it in automation rules.

![Writing with AI in a rich-text field](../static/description/assets/screenshots/17.png)

![Search with AI turns a sentence into filters](../static/description/assets/screenshots/11.png)

![Quick actions on a form](../static/description/assets/screenshots/15.png)

![A smart field on the contact form](../static/description/assets/screenshots/13.png)

## 5. Knowledge

AI Kit > Knowledge. A collection holds sources: uploaded files, web pages, pasted text, or records of a model. Press *Index* after adding sources; a scheduled action keeps them up to date.

- Users only get passages they are allowed to read. For record sources this is checked at the moment of the question.
- Fields under a data rule are never indexed.
- With an embedding model, search understands meaning; without one it matches keywords.

![A knowledge collection and an answer with sources](../static/description/assets/screenshots/8.png)

## 6. Reading documents

AI Kit > Documents > Read a Document. Choose the kind of document, upload a file or paste text, and review what was read. Each value shows how sure the model is. The record is created only when you press *Create*.

Templates ship for business cards, and for vendor bills, receipts, resumes and leads when the matching app is installed. Add your own under Configuration > Document Templates.

![Reviewing what was read before the record is created](../static/description/assets/screenshots/10.png)

## 7. Custom assistants (administrator)

AI Kit > Assistants > Assistants > New. No code is needed.

1. **Instructions.** Describe the role in plain words.
2. **Tools and knowledge.** Choose which tools it may use, how changes are handled (follow each tool's setting, always ask, or never change data), its collections, and other assistants it may consult.
3. **Limits.** Steps and tokens per run, and optional budgets.
4. **Triggers.** Besides the panel, an assistant can run on a schedule, when mentioned with @ in a discussion, from a button on records, or from an automation rule. Runs without a user at the screen act as the *Run As* user, and changes wait for that user's approval.
5. **Tests.** Write scenarios: a request, the expected outcome (text in the answer, a tool used or not, a change proposed or not), and optional scripted tool results. A test run never changes data.
6. **Publish.** Each publication is kept as a version you can restore.

AI Kit > Assistants > Runs lists every scheduled, mentioned, automated and test run. *Open Trace* shows each step: what was sent to the model, what it answered, which tools ran, with tokens, cost and time.

Four ready-made drafts are included: Analyst, Data Clean-up, Sales Helper and Accounting Helper. Review and publish the ones you want.

![The assistant builder](../static/description/assets/screenshots/6.png)

![Test scenarios](../static/description/assets/screenshots/7.png)

## 8. Channels

### Public chat bot
AI Kit > Channels > Public Chat Bots. The bot answers visitors of your public pages.

- It answers only from the files, pages and texts of the collections you choose. It has no access to the database and no tools.
- Its AI notice is always shown before the visitor writes.
- A visitor can ask for a person: the operators get a Discuss channel with the transcript, and their answers appear in the visitor's chat. With CRM installed, a lead can be created when the visitor leaves an e-mail address.
- Limits per visitor and per network address protect your budget.

![The public chat bot on a website page](../static/description/assets/screenshots/20.png)

### Telegram and WhatsApp
AI Kit > Channels > Telegram and WhatsApp.

- **Telegram:** create a bot with BotFather, paste its token, press *Connect To Telegram*.
- **WhatsApp:** enter the access token, app secret and phone number ID of your Meta business app, then copy the delivery address and verify token shown on the channel into the Meta dashboard. WhatsApp only allows free-form answers within 24 hours of the person's last message.
- People link their Odoo account from My Settings > Preferences > *Create Link Code*, then send `/link CODE` to the bot. Linked users act with their own access rights; changes wait for their approval in Odoo.
- Everyone else is answered by the public bot you choose, or told how to link.
- Digests can be delivered to linked contacts.

![Telegram and WhatsApp channels](../static/description/assets/screenshots/23.png)

### MCP: outside AI programs
- **MCP Access Keys** let a program such as a desktop AI client work with Odoo at `/ai_kit_community/mcp`. A key acts as one user, with a scope (read, or read and propose changes), an optional list of document types, a rate limit and an expiry date. Proposed changes wait under AI Kit > Actions until that user approves them. The key is shown once.
- **External Tool Servers** give your assistants tools from other MCP servers. Tools start switched off; you allow each one and say how risky it is. A tool whose description changes is switched off again until you review it.

![An MCP access key with its scope](../static/description/assets/screenshots/22.png)

## 9. HR helpers

With Recruitment or Employees installed, quick actions appear on applications, job positions and employees (summaries, interview questions, replies, job descriptions, onboarding checklists), and an *HR Policies* collection is created for staff questions.

**Check the resume against the job** opens a screen where you review the job's requirements, then compares the resume with each one. For every requirement it shows whether the resume states it, with the passage as evidence.

AI Kit never scores, ranks or rejects candidates. The check gives no total, keeps the order of your list, does not send the candidate's name, and does not change the application.

## 10. Governance (manager and administrator)

AI Kit > Reporting:

- **Usage** and **Budgets:** tokens and cost per user, feature, model and assistant; limits per company, user, feature or assistant.
- **Audit Log:** every proposed, approved, rejected, failed and undone action. *Verify* checks that no entry was altered; *Export Audit Log* downloads it with its fingerprints.
- **Compliance Checklist:** the facts of your configuration on one page.
- **Personal Data Erasure:** choose a contact or list identifiers, count what would be erased, then erase. It covers what AI Kit stores; the contact's own record and other apps' documents are not touched.

![Usage and budgets](../static/description/assets/screenshots/24.png)

## 11. Limits to know

- Only a system administrator (Settings access) can make AI Kit act as another user: the *Run As* user of an assistant or smart field, the user of an MCP key, the responsible of a public bot. AI Kit administrators can choose themselves.
- Knowledge sources built from records can only cover models and fields their author may read, and never fields reserved to specific groups.
- AI makes mistakes. Check important facts and every proposed change.
- The MCP endpoint authenticates with a key in the `Authorization` header; it does not offer an OAuth sign-in flow.
- Scanned PDFs need a model that reads PDFs or images.
- Local speech-to-text needs a server that offers an OpenAI-compatible transcription endpoint.
